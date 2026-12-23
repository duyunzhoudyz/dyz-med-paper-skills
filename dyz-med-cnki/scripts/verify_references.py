"""核对规范化公开题录身份；默认离线，不证明全文已读或论断获支持。"""

import argparse
import csv
from datetime import datetime, timezone
from graphlib import TopologicalSorter
import hashlib
import html
import io
import json
from pathlib import Path
import re
import socket
import sys
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


HOSTS = {"crossref": "https://api.crossref.org",
         "pubmed": "https://eutils.ncbi.nlm.nih.gov"}
FIELDS = {"id", "doi", "pmid", "title", "year", "first_author", "journal"}
PURPOSE = "reference_identity_verification"
CATEGORY = "public_bibliographic_identifiers"
MAX_BODY = 2_000_000
LOCAL_EXPORTS = {'openalex', 'europepmc'}
IDENTIFIERS = {'pmid': r'[1-9][0-9]{0,9}', 'doi': r'10\.[0-9]{4,9}/[-._;()/A-Za-z0-9:+]+'}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def text(value):
    return isinstance(value, str) and bool(value.strip())


def path_at(root: Path, value: str) -> Path:
    if (not text(value) or "\\" in value or ":" in value or value.startswith("/")
            or any(part in ("", ".", "..") for part in value.split("/"))):
        raise ValueError("引用路径须为不含绝对路径、盘符、空段、.或..的正斜杠相对路径")
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("路径逃出--root")
    return path


def load_json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"重复JSON键: {key}")
            result[key] = value
        return result

    def reject(value):
        raise ValueError("JSON含非有限值")

    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=reject)


def read_references(data: bytes, suffix: str) -> list[dict]:
    """仅支持本合同JSON/CSV；不自动解析RIS、BibTeX或任意URL。"""
    if suffix.lower() == ".json":
        document = load_json(data)
        if not isinstance(document, dict) or document.get("schema_version") != "1.0":
            raise ValueError("题录JSON需要schema_version字符串1.0")
        rows = document.get("references")
    elif suffix.lower() == ".csv":
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV需要唯一表头")
        if set(reader.fieldnames) - FIELDS or not {"id", "title"} <= set(reader.fieldnames):
            raise ValueError("CSV只允许规范字段且需要id/title表头")
        rows = list(reader)
    else:
        raise ValueError("仅支持规范化JSON/CSV，不支持RIS/BibTeX或其他格式")
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError("references须为最多100条的数组")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) - FIELDS:
            raise ValueError("题录有未知字段；不得包含稿件正文、摘要、任意URL或凭据")
        if not text(row.get("id")) or row["id"] in seen:
            raise ValueError("题录id须非空且唯一")
        seen.add(row["id"])
        for key, value in row.items():
            if not isinstance(value, str) or len(value) > 4000:
                raise ValueError(f"{row['id']}.{key}须为不超过4000字符的字符串")
    return rows


def normalize(value):
    plain = html.unescape(re.sub(r"<[^>]*>", "", value))
    plain = unicodedata.normalize("NFKC", plain).casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in plain).split())


def request_for(row):
    """仅构造两个固定主机的标识符请求；题名和作者从不外发。"""
    pmid, doi = row.get("pmid", "").strip(), row.get("doi", "").strip()
    if pmid:
        if not re.fullmatch(IDENTIFIERS['pmid'], pmid):
            return None, "invalid_pmid"
        provider, field, value = "pubmed", "pmid", pmid
        url = HOSTS[provider] + "/entrez/eutils/esummary.fcgi?" + urlencode(
            {"db": "pubmed", "id": pmid, "retmode": "json"})
    elif doi:
        if not re.fullmatch(IDENTIFIERS['doi'], doi):
            return None, "invalid_doi"
        provider, field, value = "crossref", "doi", doi.lower()
        url = HOSTS[provider] + "/works/" + quote(value, safe="")
    else:
        return None, "identifier_missing"
    return {"provider": provider, "destination": HOSTS[provider], "url": url,
            "field": field, "value": value}, None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HttpTransport:
    """无代理、凭据或Cookie读取，不跟随重定向；输入URL不进入此接口。"""
    def __init__(self):
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.last_request = None

    def __call__(self, query, timeout):
        # PubMed无key的请求节流；重试和多条查询共用同一时钟。
        if self.last_request is not None:
            time.sleep(max(0, .4 - (time.monotonic() - self.last_request)))
        self.last_request = time.monotonic()
        request = Request(query["url"], headers={"Accept": "application/json",
                          "User-Agent": "dyz-med-cnki-reference-verifier/1.0"})
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read(MAX_BODY + 1)
                if len(raw) > MAX_BODY:
                    return {"status": response.status, "error": "response_too_large"}
                try:
                    body = load_json(raw)
                except (ValueError, UnicodeError):
                    return {"status": response.status, "error": "invalid_json"}
                return {"status": response.status, "body": body,
                        "response_sha256": sha(raw)}
        except HTTPError as exc:
            # 3xx/429/404均只记状态，不访问Location或登录页，也不回显响应体。
            status = exc.code
            exc.close()
            return {"status": status, "error": "http_error"}
        except (TimeoutError, socket.timeout):
            return {"status": None, "error": "timeout"}
        except (URLError, OSError):
            return {"status": None, "error": "network_error"}


class OfflineTransport:
    """重放受版本绑定的固定响应；不是实时网络证据。"""
    def __init__(self, document):
        if (not isinstance(document, dict) or document.get("schema_version") != "1.0"
                or not isinstance(document.get("responses"), list)):
            raise ValueError("离线响应需要schema_version=1.0及responses数组")
        self.responses = {}
        self.counts = {}
        for item in document["responses"]:
            if (not isinstance(item, dict) or not text(item.get("provider"))
                    or item["provider"] not in HOSTS or not text(item.get("identifier"))
                    or not isinstance(item.get("attempts"), list) or not item["attempts"]):
                raise ValueError("离线响应须有provider/identifier/非空attempts")
            key = (item["provider"], item["identifier"])
            if key in self.responses:
                raise ValueError("重复离线响应身份")
            for attempt in item["attempts"]:
                if not isinstance(attempt, dict):
                    raise ValueError("离线attempt须为对象")
                status = attempt.get("status")
                if status is not None and (type(status) is not int or not 100 <= status <= 599):
                    raise ValueError("HTTP状态须为整数或null")
                if "error" in attempt and not text(attempt["error"]):
                    raise ValueError("离线error须为非空字符串")
            self.responses[key] = item["attempts"]

    def __call__(self, query, timeout):
        key = (query["provider"], query["value"])
        attempts = self.responses.get(key)
        if not attempts:
            return {"status": None, "error": "offline_response_missing"}
        index = self.counts.get(key, 0)
        self.counts[key] = index + 1
        return dict(attempts[min(index, len(attempts) - 1)])


def publication_type_notice(raw, source):
    """PubMed 和 Europe PMC 使用同一组出版类型，通知本身不等于被撤稿原文。"""
    low = normalize(raw)
    notice = {'source': source, 'detail': raw}
    if 'retracted publication' in low:
        notice['kind'] = 'retraction'
    elif 'retraction of publication' in low or 'retraction notice' in low or low == 'retraction':
        notice.update(kind='is_update_notice_itself', update_kind='retraction')
    elif 'expression of concern' in low:
        notice['kind'] = 'expression_of_concern'
    elif 'published erratum' in low:
        notice.update(kind='is_update_notice_itself', update_kind='erratum')
    elif 'erratum' in low or 'corrected and republished' in low or low in ('correction', 'corrigendum'):
        notice['kind'] = 'erratum'
    else:
        return None
    return notice


def export_metadata(provider, value):
    """提取已保存 JSON 的最小题录。服务商自己的记录号不能当作 PMID。"""
    if not isinstance(value, dict) or value.get('error'):
        raise ValueError('导出记录必须是题录对象')

    def field(obj, key):
        raw = obj.get(key) if isinstance(obj, dict) else None
        if raw is None:
            return ''
        if type(raw) is int and key in ('id', 'pmid', 'pubYear', 'publication_year'):
            return str(raw)
        if not isinstance(raw, str):
            raise ValueError(f'导出字段类型不符: {key}')
        return raw.strip()

    def doi(raw):
        return re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', raw, flags=re.I).strip().lower()

    title, work_doi, pmid = field(value, 'title'), doi(field(value, 'doi')), field(value, 'pmid')
    notices = []
    if provider == 'openalex':
        ids = value.get('ids', {})
        if not isinstance(ids, dict):
            raise ValueError('OpenAlex ids 需要对象')
        alternate = doi(field(ids, 'doi'))
        if work_doi and alternate and work_doi != alternate:
            raise ValueError('OpenAlex DOI 字段冲突')
        work_doi = work_doi or alternate
        other_pmid = re.sub(r'^https?://(?:pubmed\.ncbi\.nlm\.nih\.gov/|www\.ncbi\.nlm\.nih\.gov/pubmed/)',
                            '', field(ids, 'pmid'), flags=re.I).removesuffix('/')
        title = title or field(value, 'display_name')
        year = field(value, 'publication_year')
        authors = value.get('authorships')
        first = authors[0] if isinstance(authors, list) and authors else None
        author = field(first.get('author'), 'display_name') if isinstance(first, dict) else ''
        location = value.get('primary_location')
        journal = field(location.get('source'), 'display_name') if isinstance(location, dict) else ''
        if not isinstance(value.get('is_retracted', False), bool):
            raise ValueError('OpenAlex is_retracted 需要布尔值')
        if value.get('is_retracted'):
            notices.append({'kind': 'retraction', 'source': 'openalex.is_retracted'})
    else:
        other_pmid = field(value, 'id') if value.get('source') == 'MED' else ''
        year = field(value, 'pubYear')
        authors = value.get('authorList')
        names = authors.get('author') if isinstance(authors, dict) else None
        author = field(names[0], 'fullName') if isinstance(names, list) and names else ''
        author = author or field(value, 'authorString').split(',')[0].strip().removesuffix('.')
        info = value.get('journalInfo')
        journal = field(value, 'journalTitle') or (field(info.get('journal'), 'title') if isinstance(info, dict) else '')
        nested = value.get('pubTypeList', {})
        if not isinstance(nested, dict):
            raise ValueError('Europe PMC pubTypeList 需要对象')
        for source, obj in (('europepmc.pubType', value), ('europepmc.pubTypeList', nested)):
            types = obj.get('pubType', [])
            if isinstance(types, str):
                types = [types]
            if not isinstance(types, list) or not all(isinstance(t, str) for t in types):
                raise ValueError(f'{source} 出版类型需要字符串或字符串数组')
            for entry in types:
                for part in re.split('[;；]', entry):
                    if notice := publication_type_notice(part.strip(), source):
                        notices.append(notice)
    if pmid and other_pmid and pmid != other_pmid:
        raise ValueError(f'{provider} PMID 字段冲突')
    if not (title or work_doi or pmid or other_pmid):
        raise ValueError(f'无法识别 {provider} 题录')
    return {'doi': work_doi, 'pmid': pmid or other_pmid, 'title': title,
            'year': year, 'journal': journal, 'first_author': author}, notices


class SavedExport:
    """索引一个已登记的本地导出；多条命中保留位置，不按排序选第一条。"""
    def __init__(self, provider, artifact_id, document):
        if provider not in LOCAL_EXPORTS:
            raise ValueError('未知离线来源')
        self.provider, self.artifact_id = provider, artifact_id
        items, wrapped = None, False
        if isinstance(document, list):
            items = document
        elif isinstance(document, dict) and not document.get('error'):
            if provider == 'openalex' and 'resultList' not in document:
                items = document.get('results', [document])
                wrapped = 'results' in document
            elif provider == 'europepmc' and 'results' not in document:
                result_list = document.get('resultList')
                items = result_list.get('result') if isinstance(result_list, dict) else None
                wrapped = True
        if not isinstance(items, list) or not (items or wrapped):
            raise ValueError(f'无法识别 {provider} 导出的记录数组')
        self.records = []
        self.index = {}
        for number, value in enumerate(items, 1):
            actual, notices = export_metadata(provider, value)
            # 只有合法响应外层能为整批提供来源，裸数组中的记录不能互相证明格式。
            formats = {provider} if wrapped else set()
            if ({'ids', 'authorships', 'publication_year', 'primary_location', 'is_retracted', 'display_name'}.intersection(value)
                    or re.fullmatch(r'(?:https?://openalex\.org/)?W\d+', str(value.get('id', '')), re.I)):
                formats.add('openalex')
            if {'source', 'pubYear', 'authorList', 'authorString', 'journalTitle', 'journalInfo', 'pubType', 'pubTypeList'}.intersection(value):
                formats.add('europepmc')
            if formats != {provider}:
                raise ValueError(f'导出记录 {number} 与 {provider} 格式不符或无法确认来源')
            self.records.append((actual, notices))
            for key in IDENTIFIERS:
                if actual[key]:
                    self.index.setdefault((key, actual[key]), []).append(number)

    def lookup(self, row):
        source = {'provider': self.provider, 'artifact_id': self.artifact_id}
        numbers = set()
        invalid = None
        for key, pattern in IDENTIFIERS.items():
            value = row.get(key, '').strip().lower()
            if value:
                if not re.fullmatch(pattern, value):
                    invalid = invalid or 'invalid_' + key
                    continue
                numbers.update(self.index.get((key, value), []))
        if not numbers:
            has_id = any(text(row.get(k)) for k in IDENTIFIERS)
            return source, invalid or ('identifier_not_in_export' if has_id else 'identifier_missing')
        # 任一标识符无效时，其他标识符的命中仅供复核，不能确认原文身份。
        if invalid or len(numbers) > 1:
            source['candidate_records'] = sorted(numbers)
            return source, invalid or 'ambiguous_identifier'
        source['record_number'] = numbers.pop()
        return source, None


def extract_publication_notices(query, response):
    """Inspect Crossref work / PubMed ESummary payload for retraction, concern, erratum, or update-notice signals.

    Important Crossref semantics:
      - `updated-by` appears on the ORIGINAL paper and lists retractions/corrections applied to it.
      - `update-to` appears on the RETRACTION/ERRATUM NOTICE ITSELF pointing to the target paper.
    """
    notices = []
    if not isinstance(response, dict):
        return notices

    def classify_type(raw_type: str) -> str | None:
        low = raw_type.lower().replace("-", "_").replace(" ", "_")
        if any(tok in low for tok in ("retract", "withdraw")):
            return "retraction"
        if "concern" in low:
            return "expression_of_concern"
        if any(tok in low for tok in ("errat", "corrig", "correct")):
            return "erratum"
        return None

    if query["provider"] == "crossref":
        value = response.get("message")
        if not isinstance(value, dict):
            return notices
        # 1. Primary Crossref signal on an original article: `updated-by` (Crossmark / Retraction Watch).
        for upd in value.get("updated-by", []) or []:
            if not isinstance(upd, dict):
                continue
            utype = str(upd.get("type", ""))
            label = str(upd.get("label", ""))
            kind = classify_type(utype) or classify_type(label)
            if kind:
                notices.append({
                    "kind": kind,
                    "source": "crossref_updated_by",
                    "detail": label or utype,
                    "notice_doi": upd.get("DOI"),
                    "record_source": upd.get("source"),
                })
        # 2. Crossref `relation` links on original article.
        relation = value.get("relation")
        if isinstance(relation, dict):
            for key, kind in (("is-retracted-by", "retraction"),
                              ("has-expression-of-concern", "expression_of_concern"),
                              ("is-corrected-by", "erratum")):
                entries = relation.get(key)
                if isinstance(entries, list) and entries:
                    notices.append({"kind": kind, "source": f"crossref_relation.{key}", "count": len(entries)})
        # 3. `update-to` indicates the cited DOI is ITSELF a retraction/correction notice, not the original paper.
        for upd in value.get("update-to", []) or []:
            if not isinstance(upd, dict):
                continue
            utype = str(upd.get("type", ""))
            label = str(upd.get("label", ""))
            kind = classify_type(utype) or classify_type(label)
            if kind:
                notices.append({
                    "kind": "is_update_notice_itself",
                    "update_kind": kind,
                    "source": "crossref_update_to",
                    "detail": label or utype,
                    "target_doi": upd.get("DOI"),
                })
        # 4. Fallback title prefix signal (some publishers prepend RETRACTED:/WITHDRAWN:).
        titles = value.get("title") or []
        if isinstance(titles, list) and titles:
            t0 = str(titles[0]).strip()
            if re.match(r"^(?:RETRACTED|WITHDRAWN)\b", t0, re.IGNORECASE):
                notices.append({"kind": "retraction", "source": "crossref_title_prefix", "detail": t0[:80]})
        return notices

    result = response.get("result", {})
    value = result.get(query["value"]) if isinstance(result, dict) else None
    if not isinstance(value, dict):
        return notices
    pubtypes = value.get("pubtype") or []
    if isinstance(pubtypes, list):
        for pt in pubtypes:
            if notice := publication_type_notice(str(pt), 'pubmed_pubtype'):
                notices.append(notice)
    # Inspect PubMed ESummary references array (reftypes like 'Retraction in', 'Partial retraction in', 'Erratum in').
    for ref in value.get("references") or []:
        if not isinstance(ref, dict):
            continue
        rtype = str(ref.get("reftype", "")).lower()
        if any(tok in rtype for tok in ("retraction in", "partial retraction in", "retracted and republished in")):
            notices.append({"kind": "retraction", "source": "pubmed_references", "detail": str(ref.get("refsource", rtype))})
        elif "retraction of" in rtype:
            notices.append({"kind": "is_update_notice_itself", "update_kind": "retraction", "source": "pubmed_references", "detail": str(ref.get("refsource", rtype))})
        elif "expression of concern in" in rtype:
            notices.append({"kind": "expression_of_concern", "source": "pubmed_references", "detail": str(ref.get("refsource", rtype))})
        elif any(tok in rtype for tok in ("erratum in", "corrected and republished in")):
            notices.append({"kind": "erratum", "source": "pubmed_references", "detail": str(ref.get("refsource", rtype))})
    return notices


def metadata(query, response):
    """按单条Crossref work/PubMed ESummary提取最小字段，缺字段保留为空。"""
    if not isinstance(response, dict):
        raise ValueError("response_not_object")
    if query["provider"] == "crossref":
        value = response.get("message")
        if not isinstance(value, dict):
            raise ValueError("crossref_record_missing")
        title = value.get("title", [])
        journal = value.get("container-title", [])
        authors = value.get("author", [])
        published = value.get("published", {})
        dates = published.get("date-parts", []) if isinstance(published, dict) else []
        year = str(dates[0][0]) if (isinstance(dates, list) and dates
                                   and isinstance(dates[0], list) and dates[0]) else ""
        first = authors[0] if isinstance(authors, list) and authors else {}
        return {"doi": value.get("DOI", ""), "pmid": "",
                "title": title[0] if isinstance(title, list) and title else "",
                "journal": journal[0] if isinstance(journal, list) and journal else "",
                "year": year, "first_author": first.get("family", "") if isinstance(first, dict) else ""}
    result = response.get("result", {})
    value = result.get(query["value"]) if isinstance(result, dict) else None
    if not isinstance(value, dict) or value.get("error"):
        raise ValueError("pubmed_record_missing")
    ids = value.get("articleids", [])
    doi = next((item.get("value", "") for item in ids
                if isinstance(item, dict) and item.get("idtype") == "doi"), "") if isinstance(ids, list) else ""
    authors = value.get("authors", [])
    first = authors[0] if isinstance(authors, list) and authors else {}
    date = value.get("pubdate", "")
    year = re.search(r"\b[12][0-9]{3}\b", date) if isinstance(date, str) else None
    return {"doi": doi, "pmid": value.get("uid", ""), "title": value.get("title", ""),
            "journal": value.get("fulljournalname", ""), "year": year.group() if year else "",
            "first_author": first.get("name", "") if isinstance(first, dict) else ""}


def compare(row, actual):
    checks = []
    for field in ("doi", "pmid", "title", "year", "first_author", "journal"):
        expected, observed = row.get(field, "").strip(), actual.get(field, "")
        if not expected and field != "title":
            continue
        if not text(observed) or not expected:
            state = "unverified"
        elif field == "doi":
            state = "matched" if expected.lower() == observed.strip().lower() else "mismatch"
        elif field in ("pmid", "year"):
            state = "matched" if expected == observed.strip() else "mismatch"
        else:
            left, right = normalize(expected), normalize(observed)
            state = "matched" if left and left == right else "mismatch" if left and right else "unverified"
        checks.append({"field": field, "expected": expected, "observed": observed,
                       "status": state})
    states = {item["status"] for item in checks}
    status = "mismatch" if "mismatch" in states else "unverified" if "unverified" in states else "matched"
    return status, checks


def compare_record(item, row, actual, notices):
    item['identity_status'], item['fields'] = compare(row, actual)
    item['differences'] = [field for field in item['fields'] if field['status'] == 'mismatch']
    item['missing_fields'] = [field['field'] for field in item['fields'] if field['status'] == 'unverified']
    item['publication_notices'] = notices
    kinds = {n['kind'] for n in notices}
    item['retraction_status'] = (
        'retracted' if 'retraction' in kinds
        else 'expression_of_concern' if 'expression_of_concern' in kinds
        else 'is_update_notice_itself' if 'is_update_notice_itself' in kinds
        else 'erratum_noted' if 'erratum' in kinds
        else 'no_notice_in_record'
    )


def verify(rows, transport=None, timeout=10.0, max_attempts=1, mode="offline", blocked_reason=None):
    """每次失败有留痕；最多2次，仅超时/网络/5xx重试，不将404/429判虚构。"""
    if not 0 < timeout <= 30 or type(max_attempts) is not int or not 1 <= max_attempts <= 2:
        raise ValueError("timeout须>0且≤30秒，max-attempts仅1或2")
    records, sent = [], 0
    local = isinstance(transport, SavedExport)
    if local and mode != 'offline':
        raise ValueError('本地导出只能用于离线核对')
    for row in rows:
        query, invalid = transport.lookup(row) if local else request_for(row)
        item = {"id": row["id"], "identity_status": "unverified", "fields": [],
                "attempts": [], "source": query, "checked_at": now(),
                "evidence_mode": "offline_export" if local else mode, "access_scope": "metadata_only",
                "claim_support": {"status": "not_assessed", "reason": "题录身份不裁定论断支持关系"}}
        if blocked_reason or invalid or transport is None:
            item["reason"] = blocked_reason or invalid or "offline_no_response"
            if local and 'candidate_records' in query:
                notices = [dict(notice, candidate_record_number=number) for number in query['candidate_records']
                           for notice in transport.records[number - 1][1]]
                if notices:
                    item.update(publication_notices=notices, retraction_status='candidate_notice')
            records.append(item)
            continue
        if local:
            actual, notices = transport.records[query['record_number'] - 1]
            compare_record(item, row, actual, notices)
            records.append(item)
            continue
        response = None
        for attempt in range(max_attempts):
            response = transport(query, timeout)
            if mode == "online":
                sent += 1
            status, error = response.get("status"), response.get("error")
            item["attempts"].append({"number": attempt + 1, "at": now(),
                                     "http_status": status, "error": error,
                                     "response_sha256": response.get("response_sha256")})
            retryable = error in ("timeout", "network_error") or (
                type(status) is int and 500 <= status <= 599)
            if not retryable:
                break
        if response.get("status") != 200 or response.get("error"):
            item["reason"] = response.get("error") or f"http_{response.get('status')}"
        else:
            try:
                actual = metadata(query, response.get("body"))
                notices = extract_publication_notices(query, response.get("body"))
                compare_record(item, row, actual, notices)
            except (ValueError, TypeError, AttributeError):
                item["reason"] = "unrecognized_or_missing_metadata"
        records.append(item)
    states = {item["identity_status"] for item in records}
    conclusion = ("mismatch" if "mismatch" in states else "unverified"
                  if not records or "unverified" in states else "matched")
    retraction_alerts = [
        {"id": r["id"], "retraction_status": r["retraction_status"], "notices": r["publication_notices"]}
        for r in records
        if r.get("publication_notices")
    ]
    alert_statuses = {a["retraction_status"] for a in retraction_alerts}
    integrity_status = (
        "retraction_alert" if "retracted" in alert_statuses
        else "expression_of_concern" if "expression_of_concern" in alert_statuses
        else "update_notice_cited" if "is_update_notice_itself" in alert_statuses
        else "erratum_noted" if "erratum_noted" in alert_statuses
        else "candidate_notice" if "candidate_notice" in alert_statuses
        else "no_notice_in_record"
    )
    return {"tool": "verify_references/1.0", "mode": mode, "conclusion": conclusion,
            "integrity_status": integrity_status,
            "retraction_alerts": retraction_alerts,
            "records": records, "network_requests": sent,
            "limitations": ["仅题录身份；不证明全文已读、研究质量或六类论断支持裁定",
                            "无结果、404、缺DOI、429或网络失败均不证明文献虚构",
                            "离线固定响应只证明重放比较，非本次实时API核验",
                            "年份/作者/期刊差异可能涉及版本或格式，须人工复核"]}


def authorization_reason(auth, reference, artifacts, snapshots, root, queries):
    """结构/字节预检不认证人类身份；任一授权维度未知，整批零发送。"""
    if not isinstance(auth, dict) or auth.get("purpose") != PURPOSE or auth.get("content_category") != CATEGORY:
        return "authorization_purpose_or_category_unknown"
    destinations, fields = auth.get("destinations"), auth.get("fields")
    if (not isinstance(destinations, list) or not destinations
            or any(not isinstance(v, str) or v not in HOSTS.values() for v in destinations)
            or not isinstance(fields, list) or not fields
            or any(not isinstance(v, str) or v not in ("doi", "pmid") for v in fields)):
        return "authorization_scope_unknown"
    if any(q["destination"] not in destinations or q["field"] not in fields for q in queries):
        return "authorization_scope_insufficient"
    approval = auth.get("approval")
    if not isinstance(approval, dict) or approval.get("state") != "confirmed":
        return "human_approval_missing"
    target = {"artifact_id": reference["id"], "version": reference["version"], "sha256": reference["sha256"]}
    if approval.get("targets") != [target] or not text(approval.get("role")):
        return "approval_input_binding_missing"
    try:
        date = datetime.fromisoformat(approval.get("confirmed_at", "").replace("Z", "+00:00"))
        if date.tzinfo is None:
            return "approval_time_missing"
    except (ValueError, AttributeError, TypeError):
        return "approval_time_missing"
    source = approval.get("source")
    if (not isinstance(source, dict) or source.get("kind") != "human"
            or not all(text(source.get(key)) for key in ("actor_id", "statement", "locator"))):
        return "human_source_missing"
    evidence = source.get("reference")
    if not isinstance(evidence, dict):
        return "human_source_reference_missing"
    try:
        path = path_at(root, evidence.get("path"))
    except ValueError:
        return "human_source_path_invalid"
    if (path not in snapshots or not snapshots[path]
            or sha(snapshots[path]) != evidence.get("sha256")):
        return "human_source_not_bound"
    return None


# Synced from validate_passport.py for standalone use.
def dependency_snapshot(artifacts, ids):
    """Capture the reviewed edges, rejecting invalid bindings before a producer runs."""
    snapshot = {}
    pending = list(ids)
    while pending:
        identifier = pending.pop()
        inputs = artifacts[identifier].get("depends_on", [])
        if not isinstance(inputs, list):
            raise ValueError(f"{identifier}: depends_on must be an array")
        if not inputs or identifier in snapshot:
            continue
        # Keep each edge, so rewiring a shared source cannot preserve the snapshot.
        parents = {}
        for item in inputs:
            parent = item.get("artifact_id") if isinstance(item, dict) else None
            if not isinstance(parent, str) or parent not in artifacts or parent in parents:
                raise ValueError(f"{identifier}: unknown or duplicate dependency")
            binding = {key: artifacts[parent][key] for key in ("version", "sha256")}
            if any(item.get(key) != value for key, value in binding.items()):
                raise ValueError(f"{identifier}: stale dependency {parent}")
            parents[parent] = binding
        snapshot[identifier] = parents
        pending.extend(parents)
    if snapshot:
        TopologicalSorter(snapshot).prepare()
    return snapshot


def run(manifest_path: Path, root: Path, report_name: str, record_name: str,
        check_id: str, online=False, authorization_id=None, timeout=10.0,
        max_attempts=1, transport=None):
    root = root.resolve()
    report_path, record_path = path_at(root, report_name), path_at(root, record_name)
    if report_path == record_path or report_path.exists() or record_path.exists():
        raise ValueError("报告/记录须为两个新路径，拒绝覆盖")
    if not text(check_id):
        raise ValueError("check-id不能为空")
    if not 0 < timeout <= 30 or type(max_attempts) is not int or not 1 <= max_attempts <= 2:
        raise ValueError("timeout须>0且≤30秒，max-attempts仅1或2")
    raw_manifest = manifest_path.read_bytes()
    manifest = load_json(raw_manifest)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("artifacts"), list):
        raise ValueError("manifest需要artifacts数组")
    artifacts, snapshots, inputs = {}, {}, []
    for item in manifest["artifacts"]:
        if (not isinstance(item, dict) or not text(item.get("id")) or item["id"] in artifacts
                or not text(item.get("version")) or not isinstance(item.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
            raise ValueError("工件需唯一id、version、真实小写SHA256")
        path = path_at(root, item.get("path"))
        if path in snapshots or path in (report_path, record_path):
            raise ValueError("输入路径重复或与输出冲突")
        raw = path.read_bytes()
        if sha(raw) != item["sha256"]:
            raise ValueError(f"工件{item['id']}字节与声明hash不一致")
        artifacts[item["id"]] = dict(item)
        snapshots[path] = raw
        inputs.append({"artifact_id": item["id"], "version": item["version"], "sha256": item["sha256"]})
    dependencies = dependency_snapshot(artifacts, artifacts)
    roles = manifest.get("roles", {"references": "references"})
    if (not isinstance(roles, dict) or set(roles) - {'references', 'responses'} - LOCAL_EXPORTS
            or not text(roles.get('references')) or roles['references'] not in artifacts):
        raise ValueError('roles.references须指向已登记工件；可选responses、openalex或europepmc')
    providers = LOCAL_EXPORTS.intersection(roles)
    if providers and (online or len(providers) != 1 or 'responses' in roles):
        raise ValueError('每次仅核对一个本地导出，不得与--online或responses混用')
    reference = artifacts[roles["references"]]
    path = path_at(root, reference["path"])
    rows = read_references(snapshots[path], path.suffix)
    queries = [q for row in rows for q, reason in [request_for(row)] if q]
    blocked = None
    if online:
        if not text(authorization_id) or authorization_id not in artifacts:
            blocked = "authorization_missing"
        else:
            auth_path = path_at(root, artifacts[authorization_id]["path"])
            auth = load_json(snapshots[auth_path])
            blocked = authorization_reason(auth, reference, artifacts, snapshots, root, queries)
        if blocked:
            transport = None
        elif transport is None:
            transport = HttpTransport()
    else:
        # 离线模式绝不使用调用者传入的网络transport，也不解释输入URL。
        transport = None
        response_id = roles.get("responses")
        if providers:
            provider = providers.pop()
            export_id = roles[provider]
            if not text(export_id) or export_id not in artifacts or export_id == reference['id']:
                raise ValueError(f'roles.{provider}须指向独立的已登记导出工件')
            payload = snapshots[path_at(root, artifacts[export_id]['path'])]
            transport = SavedExport(provider, export_id, load_json(payload))
        elif response_id is not None:
            if not text(response_id) or response_id not in artifacts:
                raise ValueError("roles.responses未登记")
            transport = OfflineTransport(load_json(snapshots[path_at(root, artifacts[response_id]["path"])]))
    report = verify(rows, transport, timeout, max_attempts,
                    "online" if online else "offline", blocked)
    if manifest_path.read_bytes() != raw_manifest or any(p.read_bytes() != raw for p, raw in snapshots.items()):
        raise ValueError("运行中输入改变，不能生成当前版本检查记录")
    execution = "blocked" if blocked else "completed"
    if isinstance(transport, SavedExport):
        report['offline_source'] = transport.provider
        report['limitations'].append('按本地导出中的 DOI/PMID 比较；不认证采集时间、来源或完整撤稿状态')
    report.update({"inputs": inputs, "execution_status": execution,
                   "applicability": "applicable", "manifest_sha256": sha(raw_manifest),
                   "authorization": {"artifact_id": authorization_id,
                                     "status": "blocked" if blocked else "recorded_not_authenticated" if online else "not_used",
                                     "reason": blocked}, "checked_at": now()})
    raw_report = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    check = {"id": check_id, "scope": {"domain": "reference_identity",
             "description": f"{report['mode']}模式，仅核对规范化题录标识/题名及提供的元数据；不裁定全文或论断支持"},
             "inputs": inputs, "execution_status": execution, "applicability": "applicable",
             "domain_result": None if blocked else {"namespace": "reference_identity", "value": report["conclusion"]},
             "report": {"path": report_name, "sha256": sha(raw_report)}, "checked_at": report["checked_at"]}
    if blocked:
        check["reason"] = blocked
    if dependencies:
        check["dependency_snapshot"] = dependencies
    record = {"schema_version": "1.1", "artifacts": list(artifacts.values()), "checks": [check]}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("xb") as handle:
        handle.write(raw_report)
    with record_path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    code = 3 if blocked else {"matched": 0, "mismatch": 1, "unverified": 3}[report["conclusion"]]
    if code == 0 and report.get("integrity_status") == "retraction_alert":
        # Non-zero exit (4) ensures pipelines never silently pass retracted references as clean.
        code = 4
    return {"report": report_name, "record": record_name, "mode": report["mode"],
            "execution_status": execution, "conclusion": report["conclusion"],
            "integrity_status": report.get("integrity_status", "no_notice_in_record"),
            "retraction_alert_count": len(report.get("retraction_alerts", [])),
            "network_requests": report["network_requests"]}, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--report", required=True)
    parser.add_argument("--record", required=True)
    parser.add_argument("--check-id", required=True)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--authorization", help="已登记授权JSON的artifact ID，不是路径或布尔值")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--max-attempts", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        summary, code = run(args.manifest, args.root, args.report, args.record, args.check_id,
                            args.online, args.authorization, args.timeout, args.max_attempts)
    except (OSError, ValueError, UnicodeError, csv.Error) as exc:
        summary = {"execution_status": "failed", "domain_result": None, "reason": str(exc),
                   "limitations": "未形成可登记完成检查；后段写失败可能留下领域报告"}
        code = 2
    print(json.dumps(summary, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
