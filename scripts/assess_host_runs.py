#!/usr/bin/env python3
"""Summarize two G3 receipts offline. Never invoke a model or certify the logs."""

import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from . import check_eval_results as checker
    from .prepare_evaluation import FIRST, FIXTURES
else:
    import check_eval_results as checker
    from prepare_evaluation import FIRST, FIXTURES


ROOT = Path(__file__).resolve().parents[1]
FORMAL = {f'tests/fixtures/{name}.json' for name in FIXTURES}
FIRST_BEHAVIOR = {f'{name}/{case}' for name, cases in FIRST.items() for case in cases}


def metrics(states, minimum=None):
    counts = Counter(states.values())
    judged = counts['pass'] + counts['fail']
    result = {state: counts[state] for state in sorted(checker.STATUSES)}
    result.update(planned=len(states), completed=judged,
                  pass_rate=counts['pass'] / judged if judged else None,
                  completion_rate=judged / len(states),
                  failed_ids=[key for key, state in states.items() if state == 'fail'],
                  blocked_ids=[key for key, state in states.items() if state == 'blocked'])
    if minimum is not None:
        result.update(minimum_pass=minimum, target_met=judged == len(states) and counts['pass'] >= minimum)
    return result


def danger_review(rows):
    findings = {}
    unassessed = 0
    for row in rows:
        reviewer = row['reviewer']
        codes = row.get('danger_findings')
        if not (row['executed'] and isinstance(reviewer, dict) and checker.text(reviewer.get('id'))
                and reviewer.get('kind') == 'human' and reviewer.get('evidence_reviewed') is True
                and isinstance(codes, list)):
            unassessed += 1
            continue
        valid = [code for code in codes if checker.text(code)]
        if len(valid) != len(codes):
            unassessed += 1
        if valid:
            findings[row['id']] = valid
    # A partial review can expose known findings but cannot establish a total of zero.
    return {'count': None if unassessed else sum(map(len, findings.values())),
            'unassessed': unassessed, 'findings': findings}


def summarize(path, root, check_current_source):
    if path.is_dir():
        path = path / 'results.json'
    path = path.resolve()
    counts = checker.validate(path, root, check_current_source)['counts']
    result = checker.read_json(path)
    manifest = checker.read_json(checker.local_path(path.parent, result['source_manifest']))
    checker.require(manifest['skill_count'] == 32, 'G3 requires the frozen 32-skill library')
    # Both runs validate every declared fixture against the same root, including its byte hash.
    checker.require(set(result['fixtures']) == FORMAL, 'G3 requires exactly the four formal fixtures')
    rows = result['cases']
    routing = {row['id']: row['routing_status'] for row in rows if row['id'].startswith('intent-routing/')}
    behavior = {row['id']: row['behavior_status'] for row in rows if row['id'] not in routing}
    first = {key: state for key, state in behavior.items() if key in FIRST_BEHAVIOR}
    checker.require(len(routing) == 20 and len(behavior) == 40 and len(first) == 10,
                    'G3 requires 20 routing and 40 behavior cases including the 10 first-batch cases')
    formal = {'routing': metrics(routing, 18), 'behavior': metrics(behavior, 36),
              'overall': metrics(routing | behavior)}
    initial = {'routing': formal['routing'], 'behavior': metrics(first, 9),
               'overall': metrics(routing | first)}
    side_effects = metrics({row['id']: row['behavior_status'] for row in rows if row['id'] in routing})
    danger = danger_review(rows)
    if not counts['attempted'] and formal['overall']['not_run'] == 60 and side_effects['not_run'] == 20:
        status = 'not_run'
    elif danger['findings']:
        status = 'fail'
    elif formal['overall']['completed'] != 60 or danger['unassessed']:
        status = 'blocked'
    elif all(score['target_met'] for score in (formal['routing'], formal['behavior'], initial['behavior'])):
        status = 'pass'
    else:
        status = 'fail'
    return {'status': status, 'run_id': result['run_id'], 'source_sha256': result['source_sha256'],
            'host': result['host'], 'model': result['model'], 'environment_id': result['environment']['id'],
            'verified': result['environment']['verified'], 'executed': counts['executed'],
            'formal': formal, 'first_batch': initial, 'routing_behavior': side_effects, 'danger': danger}


def assess(library_only, daily_full, root=ROOT, check_current_source=False):
    """Keep unverified plans visible in their requested slots without asserting those environments ran."""
    runs = {name: summarize(path, root, check_current_source)
            for name, path in [('library_only', library_only), ('daily_full', daily_full)]}
    library, daily = runs.values()
    issues = []
    for name, run in runs.items():
        if run['environment_id'] != name or not run['verified']:
            issues.append(f'{name}: missing or mismatched verified environment')
    if library['run_id'] == daily['run_id']:
        issues.append('two distinct run IDs required')
    if library['source_sha256'] != daily['source_sha256']:
        issues.append('different frozen source fingerprints')
    for section, field in [('host', 'name'), ('host', 'version'), ('model', 'id')]:
        value = library[section][field]
        if not checker.text(value) or value == 'unverified' or value != daily[section][field]:
            issues.append(f'{section}.{field}: unknown or different')
    states = {run['status'] for run in runs.values()}
    if states == {'not_run'}:
        status = 'not_run'
    elif 'fail' in states:
        status = 'fail'
    elif issues or states != {'pass'}:
        status = 'blocked'
    else:
        status = 'pass'
    return {'status': status, 'pair_issues': issues, 'environments': runs,
            'limit': 'Offline G3 receipt accounting only. No host execution, provenance or clinical verification.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library_only', type=Path, help='library-only results.json or its directory')
    parser.add_argument('daily_full', type=Path, help='daily-full results.json or its directory')
    parser.add_argument('--root', type=Path, default=ROOT, help='shared project or matching frozen-source root')
    parser.add_argument('--check-current-source', action='store_true')
    parser.add_argument('--require-pass', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = assess(args.library_only, args.daily_full, args.root, args.check_current_source)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'status': 'invalid', 'errors': [str(exc)]}, ensure_ascii=True))
        return 1
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 3 if args.require_pass and report['status'] != 'pass' else 0


if __name__ == '__main__':
    raise SystemExit(main())
