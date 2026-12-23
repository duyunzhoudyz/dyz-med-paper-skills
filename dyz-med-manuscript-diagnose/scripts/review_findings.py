"""Merge explicit findings against local text and review evidence; never edit or approve a manuscript."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from runpy import run_path

locator = run_path(str(Path(__file__).with_name('quote_locator.py')))
STATES = ('open', 'in_progress', 'awaiting_verification', 'verified_closed')
LEVELS = ('critical', 'major', 'minor', 'suggestion')
FIELDS = ('id', 'quote', 'location', 'source_locator', 'impact', 'action', 'owner_role', 'recheck')


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def text(value):
    return isinstance(value, str) and bool(value.strip())


def bound(root, ref, kind, flags):
    if not isinstance(ref, dict):
        flags.append(kind + '_UNAVAILABLE')
        return None
    name = ref.get('path')
    if (not text(name) or ':' in name or '\\' in name or any(p in ('', '.', '..') for p in name.split('/'))):
        raise ValueError('Use a project-relative file path')
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Path outside project')
    try:
        data = path.read_bytes()
        if not data:
            raise ValueError('Empty input')
        if hashlib.sha256(data).hexdigest() != ref.get('sha256'):
            flags.append(kind + '_STALE')
            return None
        return data.decode('utf-8-sig')
    except (OSError, ValueError):
        flags.append(kind + '_UNAVAILABLE')
        return None


def locate(body, quote, kind, flags):
    if body is None:
        return None
    body = locator['visible_text'](body)
    index = locator['position'](body, quote)
    if index == -1:
        flags.append(kind + '_MISSING')
    elif index == -2:
        flags.append(kind + '_AMBIGUOUS')
    else:
        return body.count('\n', 0, index) + 1
    return None


def supports(check, row, manuscript):
    # A completed numerical or structural check alone says nothing about this decision.
    return (isinstance(check, dict) and text(row.get('verification_check_id'))
            and check.get('id') == row['verification_check_id'] and check.get('issue_id') == row['id']
            and check.get('execution_status') == 'completed' and check.get('applicability') == 'applicable'
            and check.get('domain_result') == {'namespace': 'issue_review', 'value': 'supports_closure'}
            and check.get('manuscript') == manuscript and text(check.get('reviewer_role'))
            and all(check.get(key) == row.get(key) for key in ('source', 'source_locator', 'quote')))


def summarize(root, document):
    """Validate short, unique quotations and report only current, documented closures."""
    root = Path(root).resolve()
    if not isinstance(document, dict) or not isinstance(document.get('findings'), list):
        raise ValueError('Expected a findings array')
    skipped = document.get('not_run')
    if not isinstance(skipped, list) or not all(text(s) for s in skipped):
        raise ValueError('List unperformed checks explicitly in not_run')
    version = document.get('manuscript')
    limits, problems = [], {}
    manuscript = bound(root, version, 'MANUSCRIPT', limits)
    for row in document['findings']:
        if (not isinstance(row, dict) or row.get('severity') not in LEVELS or not all(text(row.get(k)) for k in FIELDS)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]*', row['id'])):
            raise ValueError('Expected an issue ID, severity, text, locations, impact, action, owner and recheck')
        flags = limits.copy()
        line = locate(manuscript, row['quote'], 'QUOTE', flags)
        source = bound(root, row.get('source'), 'SOURCE', flags)
        evidence_line = locate(source, row['source_locator'], 'SOURCE_LOCATOR', flags)
        requested = row.get('status', 'open')
        if requested not in STATES:
            raise ValueError('Unknown finding status')
        if requested == 'verified_closed':
            raw = bound(root, row.get('evidence'), 'EVIDENCE', flags)
            try:
                check = json.loads(raw, object_pairs_hook=unique) if raw else None
            except ValueError:
                check = None
            if flags or not supports(check, row, version):
                flags.append('CLOSURE_UNSUPPORTED')
        item = problems.setdefault(row['id'], {'id': row['id'], 'severity': row['severity'], 'occurrences': [],
                                              'flags': [], 'status': 'verified_closed'})
        item['severity'] = min(item['severity'], row['severity'], key=LEVELS.index)
        item['occurrences'].append({**row, 'line': line, 'source_line': evidence_line})
        item['flags'].extend(flag for flag in flags if flag not in item['flags'])
        if flags and requested == 'verified_closed':
            requested = 'awaiting_verification'
        item['status'] = min(item['status'], requested, key=STATES.index)
    all_items = sorted(problems.values(), key=lambda item: LEVELS.index(item['severity']))
    pending = [item for item in all_items if item['status'] != 'verified_closed']
    return {'manuscript': version, 'limitations': limits, 'not_run': skipped, 'priority': pending[:3],
            'remaining': len(pending[3:]), 'remaining_critical': sum(r['severity'] == 'critical' for r in pending[3:]),
            'verified_closed': len(all_items) - len(pending), 'findings': all_items,
            'scientific_acceptance': 'not_assessed', 'reviewer_identity': 'not_authenticated'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = summarize(args.root, json.loads(args.record.read_text(encoding='utf-8-sig'), object_pairs_hook=unique))
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report['priority'] or report['limitations']))


if __name__ == '__main__':
    raise SystemExit(main())
