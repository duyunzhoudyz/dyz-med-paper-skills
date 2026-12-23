#!/usr/bin/env python3
"""Read Word comments; optionally apply a version-bound plan to two new internal review copies."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib


# Resolve only neighboring skill scripts, including under isolated Python and importlib callers.
def _sibling(name):
    spec = spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


word = _sibling('word_comments')
exporter = _sibling('export_tracked_docx')
ACTIONS = {'replace': '替换', 'decline': '不采纳', 'needs_analysis': '分析未完成',
           'needs_confirmation': '待作者确认', 'respond_only': '仅回应', 'pending': '待处理'}
STATUS = {'proposed': '拟改，未写入', 'read_only': '只读', 'applied': '已写入副本，待复核', 'blocked': '拒绝写入'}


def _local(path):
    if str(path).startswith(('//', '\\\\')) or ':' in str(path)[len(path.drive):]:
        raise ValueError('只支持本地普通文件路径')
    try:
        return exporter.ensure_plain_path(path)
    except ValueError as exc:
        raise ValueError('拒绝链接或重定向路径') from exc


def _read(path, maximum):
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('文件不存在或超过大小限制')
    with path.open('rb') as handle:
        raw = handle.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError('文件超过大小限制')
    return raw


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('计划含重复字段')
    return dict(pairs)


def _valid(value):
    return (isinstance(value, str) and value.strip() and len(value) <= 32767
            and not re.search(r'[\x00-\x1f\ud800-\udfff\ufffe\uffff]', value))


def _plan(raw, report):
    blockers = report['blockers']
    try:
        plan = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        blockers.append('计划不是有效的 UTF-8 JSON 或含重复字段')
        return
    if (not isinstance(plan, dict) or set(plan) != {'source_sha256', 'actions'}
            or not isinstance(plan['actions'], list) or not plan['actions']):
        blockers.append('计划必须且只能包含 source_sha256 和非空 actions 列表')
        return
    if plan['source_sha256'] != report['source_sha256']:
        blockers.append('原稿 SHA-256 与计划不符，需重新定位并确认本版授权')
        return
    rows = report['comments']
    counts = Counter(row['comment_id'] for row in rows)
    by_id = {row['comment_id']: row for row in rows}
    for index, item in enumerate(plan['actions'], 1):
        cid = item.get('comment_id') if isinstance(item, dict) else None
        if not isinstance(cid, str) or counts[cid] != 1:
            blockers.append(f'第 {index} 条指令无唯一对应批注')
            continue
        row = by_id[cid]
        action = item.get('action')
        keys = {'comment_id', 'action', 'reason'}
        if action == 'replace':
            keys.update(('before', 'after'))
        if (row['action'] != 'pending' or set(item) != keys or not all(map(_valid, item.values()))
                or action not in ACTIONS or action == 'pending'):
            blockers.append(f'第 {index} 条指令重复、字段不符或内容无效')
            row['status'] = 'blocked'
            continue
        row.update(action=action, reason=item['reason'])
        if action != 'replace':
            continue
        row.update(before=item['before'], after=item['after'], status='proposed')
        if item['before'] != row['anchor']:
            row['restrictions'].append('原文与完整批注选区不一致')
        if item['before'] == item['after']:
            row['restrictions'].append('替换前后没有变化')
        if row['restrictions']:
            blockers.append(f'第 {index} 条指令超出安全修改范围，详见对应批注')
            row['status'] = 'blocked'


def _document_pair(xml, rows, targets, next_id, timestamp):
    clean, tracked = [], []
    offset = 0
    for row in sorted(rows, key=lambda r: targets[r['comment_id']].start):
        t = targets[row['comment_id']]
        if t.start < offset:
            raise ValueError('授权选区重叠')
        insert_tag = t.text_tag
        if row['after'] != row['after'].strip() and b'xml:space' not in insert_tag:
            insert_tag = b'<w:t xml:space="preserve">'
        added = t.prefix + insert_tag + escape(row['after']).encode() + b'</w:t>' + t.suffix
        removed = t.prefix + t.text_tag.replace(b'<w:t', b'<w:delText', 1) + t.text + b'</w:delText>' + t.suffix
        attrs = f'w:author="DYZ MedPaper" w:date="{timestamp}"'
        clean.extend([xml[offset:t.start], added])
        tracked.extend([xml[offset:t.start], f'<w:del w:id="{next_id}" {attrs}>'.encode(), removed, b'</w:del>',
                        f'<w:ins w:id="{next_id + 1}" {attrs}>'.encode(), added, b'</w:ins>'])
        row['revision_ids'] = [str(next_id), str(next_id + 1)]
        offset, next_id = t.end, next_id + 2
    pair = [b''.join(chunks) + xml[offset:] for chunks in (clean, tracked)]
    for document in pair:
        word.parse_xml(document)
    return pair


def _pack(parts, document):
    data = BytesIO()
    with ZipFile(data, 'w', ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, document if name == word.DOC else content)
    return data.getvalue()


def _cell(value):
    # Quote document text as data, never render its Markdown links, images or HTML.
    text = escape(str(value) if value is not None else '')
    return re.sub(r'([\\|`*_[\]~])', r'\\\1', text).replace('\r', '').replace('\n', '<br>')


def _table(report):
    lines = ['# Word 批注与修改对照表（内部审阅）', '', '原稿 SHA-256：' + report['source_sha256'], '',
             '只核对正文结构。段号从 1 开始，包含表格内段落。所有意见均待复核，未在 Word 中验收。', '']
    for reason in dict.fromkeys(report['document_restrictions'] + report['blockers']):
        lines.append('- ' + _cell(reason))
    lines.extend(['', '| 批注 ID | 作者 | 批注 | 段号 | 对应段落 | 原选区 | 立场 | 拟改文字 | 原因 | 处理 | 限制 | 新修订 ID |',
                  '|---|---|---|---|---|---|---|---|---|---|---|---|'])
    for row in report['comments']:
        values = [row['comment_id'], row['author'], row['comment'], row['paragraph'], row['paragraph_text'],
                  row['anchor'], ACTIONS[row['action']], row['after'], row['reason'], STATUS[row['status']],
                  '；'.join(row['restrictions']), ', '.join(row.get('revision_ids', []))]
        lines.append('| ' + ' | '.join(map(_cell, values)) + ' |')
    return '\n'.join(lines) + '\n'


def collaborate(source, output, plan=None, apply_copy=False):
    source, output = _local(source), _local(output)
    if source.suffix.lower() != '.docx' or output.exists():
        raise ValueError('需要 DOCX 原稿和尚不存在的输出目录')
    original = _read(source, 32 * 1024**2)
    parts, rows, targets, limits, first_id = word.inspect_docx(original)
    timestamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    report = {'schema_version': '1.0', 'source_sha256': exporter.sha_bytes(original), 'created_at': timestamp,
              'status': 'read_only', 'comments': rows, 'document_restrictions': limits, 'blockers': [], 'outputs': [],
              'word_review': 'not_run', 'visual_review': 'not_run', 'scientific_acceptance': 'not_assessed',
              'submission_ready': False}
    blockers = report['blockers']
    if plan is not None:
        try:
            raw = _read(_local(plan), 1024**2)
        except (OSError, ValueError):
            blockers.append('无法读取指定的本地计划或计划过大')
        else:
            report['plan_sha256'] = exporter.sha_bytes(raw)
            _plan(raw, report)
    replacements = [row for row in rows if row['status'] == 'proposed']
    if apply_copy and not replacements and not blockers:
        blockers.append('写入副本需要明确指定本版原稿的替换计划')
    if replacements:
        blockers.extend(limits)
    copies = {}
    if apply_copy and not blockers:
        try:
            pair = _document_pair(parts[word.DOC], replacements, targets, first_id, timestamp)
        except (ET.ParseError, ValueError):
            blockers.append('修改后的 XML 无法安全保留原结构')
        else:
            for name, document in zip(('review-local-clean.docx', 'review-tracked.docx'), pair):
                copies[name] = _pack(parts, document)
                report['outputs'].append({'path': name, 'sha256': exporter.sha_bytes(copies[name]), 'bytes': len(copies[name])})
            report['status'] = 'copies_generated'
            for row in replacements:
                row['status'] = 'applied'
    if blockers:
        report['status'] = 'blocked'
        for row in replacements:
            row['status'] = 'blocked'
            row.pop('revision_ids', None)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stage the entire delivery so an I/O failure cannot expose an incomplete pair of copies.
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        directory = Path(stage)
        for name, content in copies.items():
            (directory / name).write_bytes(content)
        (directory / 'collaboration.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                                       encoding='utf-8', newline='\n')
        (directory / 'changes.md').write_text(_table(report), encoding='utf-8', newline='\n')
        if output.exists() or _read(source, len(original)) != original:
            raise ValueError('输出目录已存在或处理期间原稿已变化')
        directory.rename(output)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--source', required=True, type=Path, help='Local DOCX original (read only).')
    parser.add_argument('--output-dir', required=True, type=Path, help='New directory for comparison and copies.')
    parser.add_argument('--plan', type=Path, help='JSON plan, preview only unless --apply-copy is supplied.')
    parser.add_argument('--apply-copy', action='store_true', help='Experimental: write local clean and tracked copies.')
    args = parser.parse_args(argv)
    try:
        report = collaborate(args.source, args.output_dir, args.plan, args.apply_copy)
    except (BadZipFile, ET.ParseError, zlib.error, UnicodeError, OSError, NotImplementedError):
        print(json.dumps({'status': 'blocked', 'reason': '文件读写失败或 DOCX 包、XML 无法解析'}))
        return 2
    except ValueError as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc)}))
        return 2
    print(json.dumps({'status': report['status'], 'comments': len(report['comments']),
                      'copies': len(report['outputs']), 'word_review': 'not_run', 'submission_ready': False}))
    return 2 if report['blockers'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
