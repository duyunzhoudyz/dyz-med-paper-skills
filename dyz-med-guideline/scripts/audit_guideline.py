#!/usr/bin/env python3
"""Deterministic reporting-guideline audit calculator and contract verifier.

Validates an authored item-by-item audit JSON against structured-checklists.json (full official subitems):
  - Enforces valid statuses: COVERED, PARTIAL, MISSING, NOT_APPLICABLE
  - Rejects omitted, duplicated, or unknown item IDs
  - Requires non-empty evidence locator for COVERED items
  - Requires non-empty gap explanation (comment) for PARTIAL items
  - Requires non-empty rationale (comment) for NOT_APPLICABLE items
  - Keeps raw form counts distinct from scope, unique text locations and human review
  - Binds manuscript and optional attachment SHA-256 values; refuses silent overwrites without --force
  - Exports dated comparisons of the local paraphrases with the specified source checklists

Does NOT auto-certify compliance; human/expert review of evidence adequacy remains required.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from runpy import run_path
import re
import stat
import sys

VALID_STATUSES = {"COVERED", "PARTIAL", "MISSING", "NOT_APPLICABLE"}
DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "structured-checklists.json"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_plain_path(path: Path) -> Path:
    abs_p = Path(os.path.abspath(path.expanduser()))
    for part in (abs_p, *abs_p.parents):
        try:
            attrs = getattr(part.lstat(), "st_file_attributes", 0)
        except FileNotFoundError:
            attrs = 0
        if part.is_symlink() or (attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            raise ValueError(f"拒绝符号链接或重定向路径: {part}")
    return abs_p.resolve()


def write_safe_json(path: Path, payload: dict, force: bool, protected: tuple[Path, ...] = ()) -> None:
    target = ensure_plain_path(path)
    if target in protected:
        raise ValueError(f"输出路径不能与输入路径相同: {target}")
    if target.exists() and not force:
        raise ValueError(f"拒绝静默覆盖已有文件（如需覆盖请显式传 --force）: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_checklists(data_path: Path = DEFAULT_DATA) -> dict:
    return json.loads(data_path.read_text(encoding="utf-8-sig"))


def resolve_guideline(db: dict, guideline_id: str) -> tuple[str, dict, str | None]:
    aliases = db.get("aliases") or {}
    warning = None
    resolved_id = guideline_id
    if guideline_id in aliases:
        resolved_id = aliases[guideline_id]
        warning = (
            f"别名 {guideline_id!r} 已解析为 {resolved_id!r}；"
            "请按研究设计显式选择 STROBE-Cohort / STROBE-CaseControl / STROBE-CrossSectional。"
        )
    spec = db["guidelines"].get(resolved_id)
    if not spec:
        raise ValueError(f"未知规范: {guideline_id}；可用: {sorted(db['guidelines'])}")
    return resolved_id, spec, warning


def review_records(guideline_id: str | None = None, data_path: Path = DEFAULT_DATA) -> list[dict]:
    """Flatten source comparisons without treating an AI paraphrase as independent review."""
    db = load_checklists(data_path)
    ids = [resolve_guideline(db, guideline_id)[0]] if guideline_id is not None else db["guidelines"]
    records = []
    for gid in ids:
        spec = db["guidelines"][gid]
        for item in spec["items"]:
            records.append({
                **db["review"],
                "guideline_id": gid,
                "version": spec["version"],
                "previous_version": spec.get("previous_version"),
                "design": spec["design"],
                "official_url": spec["official_url"],
                "checklist_url": spec["checklist_url"],
                "checklist_sha256": spec["checklist_sha256"],
                "source_url": item.get("source_url", spec["checklist_url"]),
                "source_id": item.get("source_id", item["id"]),
                "item_id": item["id"],
                "section": item["section"],
                "applicability": item.get("applicability", spec["design"]),
                "requirement": item["topic"],
                "difference": item["difference"],
            })
    return records


def init_skeleton(guideline_id: str, manuscript_path: Path, data_path: Path = DEFAULT_DATA,
                  *, attachment_paths: Sequence[Path] = ()) -> dict:
    db = load_checklists(data_path)
    resolved_id, spec, warning = resolve_guideline(db, guideline_id)
    ms_p = ensure_plain_path(manuscript_path)
    ms_bytes = ms_p.read_bytes()
    doc = {
        "schema_version": "2.1",
        "guideline_id": resolved_id,
        "guideline_version": spec["version"],
        "official_main_items": spec.get("official_main_items"),
        "official_subitems": spec.get("official_subitems", len(spec["items"])),
        "granularity": spec.get("granularity", "full_subitems"),
        "official_url": spec["official_url"],
        "manuscript": {"path": ms_p.name, "sha256": sha_bytes(ms_bytes)},
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "items": [
            {
                "id": it["id"],
                "section": it["section"],
                "topic": it["topic"],
                **({"source_id": it["source_id"]} if "source_id" in it else {}),
                **({"applicability": it["applicability"]} if "applicability" in it else {}),
                "status": "MISSING",
                "evidence": "",
                "comment": "",
                "suggested_fix": "",
            }
            for it in spec["items"]
        ],
    }
    if attachment_paths:
        names = {ms_p.name.casefold()}
        doc["attachments"] = []
        for path in attachment_paths:
            path = ensure_plain_path(path)
            if path.name.casefold() in names:
                raise ValueError(f"附件与其他输入文件重名: {path.name}")
            names.add(path.name.casefold())
            doc["attachments"].append({"path": path.name, "sha256": sha_bytes(path.read_bytes())})
    if warning:
        doc["alias_warning"] = warning
    return doc


quotes = run_path(str(Path(__file__).with_name('quote_locator.py')))

# Only labelled headings and captions are anchors; incidental mentions of tables do not count.
HEADINGS = {"abstract", "introduction", "background", "methods", "materials and methods", "results",
            "discussion", "conclusion", "conclusions", "references", "摘要", "引言", "背景", "方法",
            "资料与方法", "材料与方法", "结果", "讨论", "结论", "参考文献"}
TABLE = re.compile(
    r"(?:table\s+|表\s*)([a-z]?\d+)(?:$|[：:]|[.。](?!\d)|\s+[-–—]|\s+(?-i:[A-Z\u3400-\u9fff])[^。！？.!?]*$)",
    re.I,
)


def locate(text: str, evidence: str) -> dict:
    kind, sep, value = evidence.partition(":")
    kind, value = kind.strip().lower(), value.strip()
    if not sep or not value or kind not in {"section", "paragraph", "table", "quote"}:
        return {"status": "unsupported"}
    lines = []
    text = quotes['visible_text'](text)
    if kind == "quote":
        start = quotes['position'](text, value)
        if start == -2:
            return {"status": "ambiguous"}
        if start >= 0:
            lines.append(text.count("\n", 0, start) + 1)
    else:
        paragraph, in_body = 0, False
        for line_no, line in enumerate(text.splitlines(), 1):
            title = line.strip()
            heading = re.match(r"^#{1,6}\s+(.+?)(?:\s+#+)?$", title)
            if heading:
                title = heading[1]
            caption = TABLE.match(title)
            if caption:
                if kind == "table" and caption[1].casefold() == value.casefold():
                    lines.append(line_no)
            elif heading or title.casefold() in HEADINGS:
                if kind == "section" and title.casefold() == value.casefold():
                    lines.append(line_no)
            elif title and not title.startswith("|"):
                if not in_body:
                    paragraph += 1
                    if kind == "paragraph" and str(paragraph) == value:
                        lines.append(line_no)
                in_body = True
                continue
            in_body = False
    if len(lines) == 1:
        return {"status": "located", "line": lines[0], "kind": kind}
    return {"status": "ambiguous" if lines else "not_found"}


def text_source(path: Path, expected_sha: str | None) -> tuple[dict, str]:
    source = {"source": path.name}
    if not path.is_file():
        return {**source, "status": "missing"}, ""
    raw = path.read_bytes()
    source["sha256"] = sha_bytes(raw)
    if source["sha256"] != expected_sha:
        return {**source, "status": "stale"}, ""
    if path.suffix.lower() in {".md", ".markdown", ".txt"} and b"\0" not in raw:
        try:
            return source, raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            pass
    return {**source, "status": "unreadable"}, ""


def attachment_sources(records: list, paths: Sequence[Path], manuscript: Path | None) -> dict:
    # An audit may name a source, but only caller-supplied paths authorise filesystem reads.
    if not isinstance(records, list) or any(not isinstance(r, dict) or not isinstance(r.get("path"), str) for r in records):
        raise ValueError("附件记录必须是含文件名和 SHA-256 的对象列表")
    sources = {}
    for record in records:
        name = record["path"].casefold()
        matches = [p for p in paths if p.name.casefold() == name]
        if name in sources or len(matches) > 1 or (manuscript and name == manuscript.name.casefold()):
            sources[name] = ({"status": "ambiguous"}, "")
        elif matches:
            try:
                sources[name] = text_source(ensure_plain_path(matches[0]), record.get("sha256"))
            except OSError:
                sources[name] = ({"status": "unreadable"}, "")
        else:
            sources[name] = ({"status": "missing"}, "")
    return sources


def coverage(counts: dict) -> tuple[int, float | None, str]:
    total = counts["COVERED"] + counts["PARTIAL"] + counts["MISSING"]
    if not total:
        return 0, None, "无适用项"
    pct = round(100.0 * counts["COVERED"] / total, 1)
    return total, pct, f"{counts['COVERED']}/{total} ({pct:.1f}%)"


def evaluate_audit(audit_doc: dict, manuscript_path: Path | None = None, data_path: Path = DEFAULT_DATA,
                   *, attachment_paths: Sequence[Path] = ()) -> dict:
    db = load_checklists(data_path)
    if not isinstance(audit_doc, dict) or not isinstance(audit_doc.get("items", []), list):
        raise ValueError("核查表须为对象，items 须为列表")
    gid_raw = str(audit_doc.get("guideline_id") or "")
    gid, spec, alias_warning = resolve_guideline(db, gid_raw)

    expected_ids = [it["id"] for it in spec["items"]]
    expected_set = set(expected_ids)
    provided_items = audit_doc.get("items") or []
    by_id = {}
    duplicates = set()
    issues: list[dict] = []
    version_current = audit_doc.get("guideline_version") == spec["version"]
    if not version_current:
        issues.append({"code": "GUIDELINE_VERSION_MISMATCH", "item_id": "*", "detail": "规范版本缺失或不一致，需按所用版本复核"})

    declared = "scope_item_ids" in audit_doc
    scope_ids = audit_doc.get("scope_item_ids", [])
    if (not isinstance(scope_ids, list) or any(not isinstance(i, str) or i not in expected_set for i in scope_ids)
            or len(set(scope_ids)) != len(scope_ids)):
        issues.append({"code": "INVALID_SCOPE", "item_id": "*", "detail": "核查范围必须是不重复的有效条目编号列表"})
        scope_ids = []
    scope = set(scope_ids)
    for row in provided_items:
        if not isinstance(row, dict):
            issues.append({"code": "INVALID_ROW", "item_id": "*", "detail": "条目必须是对象"})
            continue
        iid = str(row.get("id", "")).strip()
        if iid not in expected_set:
            issues.append({"code": "UNKNOWN_ITEM_ID", "item_id": iid or "(empty)", "detail": f"不属于 {gid} 官方条目编号"})
            continue
        if iid in by_id:
            duplicates.add(iid)
            issues.append({"code": "DUPLICATE_ITEM", "item_id": iid, "detail": "重复条目 ID"})
        by_id[iid] = row

    counts = {s: 0 for s in sorted(VALID_STATUSES)}
    scope_counts = counts.copy()
    for iid in expected_ids:
        row = by_id.get(iid)
        if not row:
            issues.append({"code": "ITEM_OMITTED", "item_id": iid, "detail": "清单条目缺失"})
            continue
        status = row.get("status")
        if not isinstance(status, str) or status not in VALID_STATUSES:
            issues.append({"code": "INVALID_STATUS", "item_id": iid, "detail": f"非法状态: {status}"})
            continue
        counts[status] += 1
        if iid in scope:
            scope_counts[status] += 1
        if status == "COVERED" and (not isinstance(row.get("evidence"), str) or not row["evidence"].strip()):
            issues.append({"code": "COVERED_WITHOUT_EVIDENCE", "item_id": iid, "detail": "COVERED 条目必须提供可定位的稿件位置"})
        has_comment = isinstance(row.get("comment"), str) and row["comment"].strip()
        if status == "PARTIAL" and not has_comment:
            issues.append({"code": "PARTIAL_WITHOUT_GAP_COMMENT", "item_id": iid, "detail": "PARTIAL 条目必须写明缺失的具体组成"})
        if status == "NOT_APPLICABLE" and not has_comment:
            issues.append({"code": "NA_WITHOUT_REASON", "item_id": iid, "detail": "NOT_APPLICABLE 条目必须写明不适用理由"})

    ms_freshness = "unverified"
    warnings: list[str] = []
    if alias_warning:
        warnings.append(alias_warning)
    if not declared:
        warnings.append("未声明 scope_item_ids，仅核对已填位置；整张表的填写率不代表全文覆盖率。")
    source, text = {"status": "unverified"}, ""
    if manuscript_path is not None:
        ms_p = ensure_plain_path(manuscript_path)
        binding = audit_doc.get("manuscript")
        source, text = text_source(ms_p, binding.get("sha256") if isinstance(binding, dict) else None)
        if source.get("status") == "missing":
            issues.append({"code": "MANUSCRIPT_MISSING", "item_id": "*", "detail": f"指定稿件不存在: {ms_p}"})
        elif source.get("status") == "stale":
            ms_freshness = "stale"
            issues.append({"code": "MANUSCRIPT_CHANGED", "item_id": "*", "detail": "稿件内容哈希已变化，需重新核对清单"})
        else:
            ms_freshness = "current"
    else:
        warnings.append("未传入 --manuscript，未能核验当前稿件哈希新鲜度（manuscript_freshness=unverified）。")

    attachments = attachment_sources(audit_doc.get("attachments", []), attachment_paths, manuscript_path)
    locations = {}
    for item in spec["items"]:
        iid = item["id"]
        row = by_id.get(iid, {})
        if row.get("status") != "COVERED" or (declared and iid not in scope):
            continue
        info, content = source, text
        if iid in duplicates:
            info = {"status": "ambiguous"}
        elif not version_current or ("topic" in row and row["topic"] != item["topic"]):
            info = {"status": "stale_checklist"}
        elif "attachment" in row and ms_freshness == "current":
            name = row["attachment"]
            info, content = attachments.get(name.casefold() if isinstance(name, str) else "", ({"status": "unbound"}, ""))
        evidence = row.get("evidence")
        if "status" not in info:
            info = {**info, **locate(content, evidence if isinstance(evidence, str) else "")}
        locations[iid] = info

    applicable_total, applicable_coverage, label = coverage(counts)
    scope_total, scope_pct, scope_label = coverage(scope_counts)

    return {
        "tool": "audit_guideline/2.1",
        "guideline_id": gid,
        "guideline_version": spec["version"],
        "official_main_items": spec.get("official_main_items"),
        "official_subitems": len(expected_ids),
        "granularity": spec.get("granularity", "full_subitems"),
        "official_url": spec["official_url"],
        "manuscript_freshness": ms_freshness,
        "total_items": len(expected_ids),
        "applicable_items": applicable_total,
        "counts": counts,
        "applicable_coverage_pct": applicable_coverage,
        "coverage_label": label,
        "scope_kind": ("all_items" if scope == expected_set else "partial") if declared else "undeclared",
        "scope_item_ids": scope_ids if declared else None,
        "scope_counts": scope_counts,
        "scope_applicable_items": scope_total,
        "scope_applicable_coverage_pct": scope_pct,
        "scope_coverage_label": scope_label if declared else "未声明核查范围",
        "out_of_scope_items": len(expected_set - scope) if declared else 0,
        "located_items": sum(loc["status"] == "located" for loc in locations.values()),
        "locations": locations,
        "human_review": "not_run",
        "contract_status": "valid" if not issues else "invalid",
        "issues": issues,
        "warnings": warnings,
        "certification": "not_certified_requires_human_review",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize or validate a full-subitem reporting-guideline audit.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_review = sub.add_parser("review", help="Print the dated per-item source comparisons as JSON.")
    p_review.add_argument("--guideline", help="Limit output to one checklist; defaults to all.")
    p_init = sub.add_parser("init", help="Create an item-by-item audit skeleton bound to a manuscript.")
    p_init.add_argument(
        "--guideline",
        required=True,
        help="Guideline ID (STROBE-Cohort, STROBE-CaseControl, STROBE-CrossSectional, PRISMA-2020, CONSORT-2025, STARD-2015, CARE, TRIPOD+AI).",
    )
    p_init.add_argument("--manuscript", required=True, help="Path to manuscript file (read-only).")
    p_init.add_argument("--output", required=True, help="Output skeleton JSON path.")
    p_init.add_argument("--force", action="store_true", help="Allow overwriting an existing --output file.")

    p_check = sub.add_parser("check", help="Validate audit JSON and compute coverage.")
    p_check.add_argument("--audit", required=True, help="Populated audit JSON file (read-only).")
    p_check.add_argument("--manuscript", help="Manuscript file to verify SHA-256 freshness.")
    p_check.add_argument("--report", help="Optional output summary JSON path.")
    p_check.add_argument("--force", action="store_true", help="Allow overwriting an existing --report file.")

    for cmd in (p_init, p_check):
        cmd.add_argument("--attachment", type=Path, action="append", default=[], help="Explicit read-only attachment; repeat for multiple files.")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "review":
            print(json.dumps(review_records(args.guideline), ensure_ascii=False, indent=2))
            return 0
        attachments = [ensure_plain_path(path) for path in args.attachment]
        if args.cmd == "init":
            ms_p = ensure_plain_path(Path(args.manuscript))
            if not ms_p.is_file():
                raise ValueError(f"稿件不存在: {ms_p}")
            doc = init_skeleton(args.guideline, ms_p, attachment_paths=attachments)
            out = Path(args.output)
            write_safe_json(out, doc, force=args.force, protected=(ms_p, *attachments))
            print(json.dumps({"status": "initialized", "guideline": doc["guideline_id"], "items": len(doc["items"]), "output": out.name}, ensure_ascii=False))
            return 0

        audit_p = ensure_plain_path(Path(args.audit))
        if not audit_p.is_file():
            raise ValueError(f"审计文件不存在: {audit_p}")
        audit_doc = json.loads(audit_p.read_text(encoding="utf-8-sig"))
        ms_p = ensure_plain_path(Path(args.manuscript)) if args.manuscript else None
        summary = evaluate_audit(audit_doc, ms_p, attachment_paths=attachments)
        if args.report:
            protected = tuple(p for p in (audit_p, ms_p, *attachments) if p is not None)
            write_safe_json(Path(args.report), summary, force=args.force, protected=protected)
        print(json.dumps(summary, ensure_ascii=False))
        return 0 if summary["contract_status"] == "valid" else 1
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
