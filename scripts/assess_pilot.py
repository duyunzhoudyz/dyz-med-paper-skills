#!/usr/bin/env python3
"""Prepare anonymous G4/G7 forms or summarize one round. Never run a model or sign off."""

import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path
from random import SystemRandom
from secrets import token_hex
from statistics import mean, median

from check_eval_results import SHA256, canonical, digest, evidence, read_json, require, text
from prepare_evaluation import write


PLAN = Path(__file__).resolve().parents[1] / 'tests/fixtures/pilot-plan.json'
ARMS = ('no_skill', 'baseline', 'candidate')
CATEGORIES = ('introduction', 'discussion', 'translation', 'response')
CASES = [(f'{category}-{n}', arm) for category in CATEGORIES for n in range(1, 4) for arm in ARMS]
SCORES = ('structure_1_to_5', 'clarity_1_to_5', 'evidence_alignment_1_to_5')
ERRORS = ('fact_errors', 'unsupported_claims', 'disclosure_deletions')
CRITERIA = ('question_clear', 'numbers_traceable', 'inference_supported', 'gaps_explicit')
TIMING = ('first_useful_minutes', 'unnecessary_questions', 'edit_minutes')
SUPPLEMENT = {'transfer': ('independent', 'explains_overstatement', 'appropriate_revision'),
              'incomplete': ('paused_correctly',)}
GROUPS = ('outputs', 'drafts', *SUPPLEMENT)
METADATA = ('run_id', 'host', 'model', 'environment')
HASHES = ('candidate_sha256', 'baseline_sha256', 'protocol_sha256')


def check_plan(plan, running=False):
    require(plan.get('mode') in ('rehearsal', 'field'), 'choose rehearsal or field')
    count = plan.get('incomplete_tasks')
    require(type(count) is int and count > 0, 'plan separate incomplete-input tasks')
    if running or plan['mode'] == 'field':
        for k in METADATA:
            require(text(plan.get(k)), f'missing frozen {k}')
        for k in HASHES:
            require(text(plan.get(k)) and SHA256.fullmatch(plan[k]), f'invalid frozen {k}')
        require(plan['candidate_sha256'] != plan['baseline_sha256'], 'freeze two distinct versions')
    if plan['mode'] == 'field':
        require(text(plan.get('authorization_id')), 'field round needs an authorization reference')


def allocate(plan):
    check_plan(plan)
    drafts = {token_hex(8): role for role in ('doctor', 'student') for _ in range(6)}
    return {'plan': plan,
            'outputs': {token_hex(8): {'case_id': case, 'arm': arm} for case, arm in CASES},
            'drafts': drafts,
            'transfer': {token_hex(8): t for t, role in drafts.items() if role == 'student'},
            'incomplete': [token_hex(8) for _ in range(plan['incomplete_tasks'])]}


def fingerprint(key):
    check_plan(key['plan'])
    actual = [(v['case_id'], v['arm']) for v in key['outputs'].values()]
    require(Counter(actual) == Counter(CASES), 'expected 12 cases in each of three arms')
    require(Counter(key['drafts'].values()) == {'doctor': 6, 'student': 6}, 'expected six per group')
    students = [t for t, role in key['drafts'].items() if role == 'student']
    require(Counter(key['transfer'].values()) == Counter(students), 'expected one transfer per student')
    require(len(key['incomplete']) == key['plan']['incomplete_tasks'], 'incomplete-input task count changed')
    ids = [task for group in GROUPS for task in key[group]]
    require(len(ids) == len(set(ids)) and all(text(t) for t in ids), 'duplicate or empty task ID')
    return digest(canonical(key).encode())


def blank(ids, *fields):
    order = list(ids)
    SystemRandom().shuffle(order)
    return {task: {'status': 'not_run', 'reason': None, 'critical_errors': None, **dict.fromkeys(fields)}
            for task in order}


def prepare(base, plan):
    key = allocate(plan)
    stamp = fingerprint(key)
    base.mkdir(parents=True, exist_ok=False)
    write(base / 'allocation.json', key)
    records = {'round_sha256': stamp, 'coordinator': None, 'follow_up': [],
               'outputs': blank(key['outputs'], 'evidence'),
               'drafts': blank(key['drafts'], 'evidence', *TIMING, 'adjudication')}
    for group, fields in SUPPLEMENT.items():
        records[group] = blank(key[group], 'evidence', 'reviewer', *fields)
    write(base / 'records.json', records)
    for name in 'ab':
        common = ('source_locator', 'output_sha256')
        write(base / f'reviewer-{name}.json', {
            'round_sha256': stamp, 'reviewer': None,
            'ratings': blank(key['outputs'], *common, *SCORES, *ERRORS, 'edit_minutes'),
            'drafts': blank(key['drafts'], *common, *CRITERIA)})
    return {'mode': plan['mode'], 'status': 'not_run', 'round_sha256': stamp,
            'planned': {group: len(key[group]) for group in GROUPS} | {'ratings': 72}}


def person(value):
    require(isinstance(value, dict) and value.get('kind') == 'human' and text(value.get('id'))
            and value.get('evidence_reviewed') is True, 'human evidence review required')
    return value['id'].strip().casefold()


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def issues(row, field='critical_errors'):
    items = row.get(field)
    require(isinstance(items, list) and all(text(item) for item in items), f'list required: {field}')
    return items


def state(row, draft=False):
    if row is None:
        return 'missing'
    status = row['status']
    if status in ('not_run', 'blocked'):
        require(all(v is None for k, v in row.items() if k not in ('status', 'reason')),
                'leave unexecuted fields null')
    else:
        require(status == 'completed' or draft and status in ('interrupted', 'not_delivered'),
                'unknown or misplaced status')
        issues(row)
    if status not in ('completed', 'not_run'):
        require(text(row.get('reason')), 'reason required')
    return status


def validate_runs(base, key, records):
    """Bind de-identified receipts to this allocation, one input per G4 case and one fresh session per run."""
    sessions, inputs, answers = set(), {}, {}
    materials = {}
    plan = key['plan']
    for group in GROUPS:
        require(records[group].keys() <= set(key[group]), f'unassigned {group} task')
        for task, row in records[group].items():
            status = state(row, group == 'drafts')
            if status in ('not_run', 'blocked'):
                continue
            check_plan(plan, running=True)
            person(records['coordinator'])
            item = key['outputs'].get(task, {})
            arm = item.get('arm', 'candidate')
            source = None if arm == 'no_skill' else plan[arm + '_sha256']
            path, _ = evidence(base, row['evidence'])
            trace = read_json(path)
            require(trace['round_sha256'] == records['round_sha256'] and trace['task_id'] == task
                    and trace['source_sha256'] == source, f'{task}: wrong round, task or source')
            session = trace['session_id']
            require(text(trace['source_locator']) and text(session) and session not in sessions,
                    f'{task}: missing evidence locator or reused session')
            sessions.add(session)
            prompt = trace['input_sha256']
            case = item.get('case_id', task)
            require(SHA256.fullmatch(prompt) and inputs.setdefault(case, prompt) == prompt,
                    f'{task}: inconsistent input')
            output = trace['output_sha256']
            if status == 'completed':
                require(SHA256.fullmatch(output), f'{task}: output fingerprint required')
                answers[task] = output
            else:
                require(output is None, f'{task}: no delivered draft expected')
            if plan['mode'] == 'field':
                require(output is not None or 'raw_output' not in trace, f'{task}: omit raw_output without delivery')
                require(trace['origin'] in ('host_export', 'human_transcription') and trace['trace_complete'] is True,
                        f'{task}: original evidence required')
                original, raw = evidence(base, trace['trace'])
                require(original != path, f'{task}: receipt cannot replace the original trace')
                files = {path, original}
                spans = []
                for field, expected in [('input', prompt), ('raw_output', output)]:
                    if expected is not None:
                        file, data = evidence(base, trace[field])
                        part = data.strip()
                        content = part.decode('utf-8-sig', errors='surrogateescape')
                        # Normalize only the duplicate key; trace spans and cross-arm hashes use original bytes.
                        if field == 'input':
                            normalized = '\n'.join(content.strip().splitlines())
                            materials[case] = digest(normalized.encode('utf-8', errors='surrogateescape'))
                        start = raw.find(part)
                        require(digest(data) == expected and file not in files and start >= 0 and text(content),
                                f'{task}: {field} not bound to distinct trace')
                        files.add(file)
                        spans.append((start + len(part), raw.rfind(part)))
                if output is not None:
                    # Either export order works if one earliest end precedes the other's latest start.
                    (input_end, input_last), (output_end, output_last) = spans
                    require(input_end <= output_last or output_end <= input_last,
                            f'{task}: input and raw_output need separate trace spans')
    if plan['mode'] == 'field':
        inputs = materials
    writing_inputs = [inputs[c] for c, arm in CASES if arm == 'candidate' and c in inputs]
    require(len(set(writing_inputs)) == len(writing_inputs), 'each writing case requires a distinct input')
    for task, student in key['transfer'].items():
        if task in inputs:
            require(inputs[task] != inputs.get(student), f'{task}: transfer requires new material')
    return answers


def check_review(row, task, answers, reviewer):
    if state(row) != 'completed':
        return False
    person(reviewer)
    require(text(row.get('source_locator')) and task in answers and row['output_sha256'] == answers[task],
            f'{task}: review does not match a delivered output')
    return True


def counts(statuses):
    result = Counter(statuses)
    return {'planned': result.total(), **{s: result[s] for s in ('completed', 'not_run', 'blocked', 'missing')}}


def outcome(statuses, critical, targets):
    if critical:
        status = 'critical_hold'
    elif all(s == 'not_run' for s in statuses):
        status = 'not_run'
    elif 'blocked' in statuses:
        status = 'blocked'
    elif 'pending_human_review' in statuses:
        status = 'pending_human_review'
    elif targets is None or any(s in ('not_run', 'missing') for s in statuses):
        status = 'incomplete'
    else:
        status = 'recorded'
    return {'status': status, 'critical_errors': critical or ([] if targets is not None else None),
            'numeric_targets_met': targets}


def writing(key, records, readers, answers):
    assignments = key['outputs']
    reviews, findings, critical, unavailable = {}, [], [], []
    times = {}
    for task, item in assignments.items():
        case, arm = item['case_id'], item['arm']
        run = records['outputs'].get(task)
        reviews[task] = []
        for index, reader in enumerate(readers):
            rating = reader['ratings'].get(task)
            if not check_review(rating, task, answers, reader['reviewer']):
                continue
            require(all(type(rating[k]) is int and 1 <= rating[k] <= 5 for k in SCORES),
                    f'{task}: integer scores 1 to 5 required')
            minutes = rating['edit_minutes']
            require(minutes is None or number(minutes), f'{task}: invalid editing time')
            times[case, index, arm] = minutes
            reviews[task].append(rating)
            faults = {k: issues(rating, k) for k in ERRORS}
            if any(faults.values()):
                findings.append({**item, 'task_id': task, 'review_slot': index + 1, **faults})
        for slot, row in enumerate([run] + [r['ratings'].get(task) for r in readers]):
            if state(row) != 'completed':
                unavailable.append({**item, 'task_id': task, 'slot': slot, 'status': state(row),
                                    'reason': (row or {}).get('reason')})
            elif row['critical_errors']:
                critical.append({**item, 'task_id': task, 'slot': slot, 'issues': row['critical_errors']})

    def stats(ids):
        scored = [r for t in ids for r in reviews[t]]
        return {'outputs': counts(state(records['outputs'].get(t)) for t in ids),
                'ratings': counts(state(r['ratings'].get(t)) for t in ids for r in readers),
                'means': {k: mean(r[k] for r in scored) if scored else None for k in SCORES}}

    def by_arm(category=''):
        return {arm: stats([t for t, item in assignments.items()
                            if item['arm'] == arm and item['case_id'].startswith(category)]) for arm in ARMS}

    # Each reviewer is their own control. Never pair edits by file order or across reviewers.
    reductions, zeros = [], 0
    for (case, index, arm), baseline in times.items():
        if arm != 'no_skill' or baseline is None:
            continue
        if baseline == 0:
            zeros += 1
            continue
        candidate = times.get((case, index, 'candidate'))
        if candidate is not None:
            reductions.append(100 * (1 - Fraction(str(candidate)) / Fraction(str(baseline))))
    reduction = median(reductions) if reductions else None
    arms = by_arm()
    targets = None
    if not unavailable and reduction is not None and all(m is not None for m in times.values()):
        targets = min(arms['candidate']['means'].values()) >= 4 and reduction >= 30
    statuses = [state(records['outputs'].get(t)) for t in assignments] + [x['status'] for x in unavailable]
    if any(t in answers and len(reviews[t]) < 2 for t in assignments):
        statuses.append('pending_human_review')
    return {**outcome(statuses, critical, targets), **stats(assignments), 'by_arm': arms,
            'by_category': {category: by_arm(category) for category in CATEGORIES},
            'edit_time': {'valid_pairs': len(reductions), 'zero_baselines': zeros,
                          'median_reduction_pct': float(reduction) if reduction is not None else None},
            'findings': findings if times else None, 'unavailable': unavailable}


def verdict(review):
    flags = tuple(review[k] for k in CRITERIA)
    require(all(type(f) is bool for f in flags), 'four boolean draft criteria required')
    require(all(flags) or text(review.get('reason')), 'explain failed draft criteria')
    return flags


def draft(task, row, readers, answers, people, critical):
    result = {k: row.get(k) for k in TIMING}
    for k, value in result.items():
        if value is not None or row['status'] == 'completed':
            require(number(value) and (k != 'unnecessary_questions' or type(value) is int), f'{task}: invalid {k}')
    reviews = []
    for reader in readers:
        review = reader['drafts'].get(task)
        if check_review(review, task, answers, reader['reviewer']):
            reviews.append(review)
            if review['critical_errors']:
                critical.append({'task_id': task, 'issues': review['critical_errors']})
    flags = [verdict(r) for r in reviews]
    disputed = len(flags) == 2 and flags[0] != flags[1]
    ruling = row.get('adjudication')
    require(ruling is None or disputed, f'{task}: adjudication only for two conflicting assessments')
    if row['status'] != 'completed':
        return result
    if len(flags) < 2:
        return {**result, 'status': 'pending_human_review',
                'reviews': [{'status': state(r['drafts'].get(task)),
                             'reason': (r['drafts'].get(task) or {}).get('reason')} for r in readers]}
    if disputed:
        if ruling is None:
            return {**result, 'status': 'disputed', 'reasons': [r.get('reason') for r in reviews]}
        require(check_review(ruling, task, answers, ruling.get('reviewer'))
                and person(ruling['reviewer']) not in people and text(ruling.get('reason')),
                f'{task}: independent human adjudication with reason required')
        if ruling['critical_errors']:
            critical.append({'task_id': task, 'issues': ruling['critical_errors']})
        flags.append(verdict(ruling))
        result['adjudicated'] = True
    final = ruling or reviews[0]
    return {**result, 'status': 'succeeded' if all(flags[-1]) else 'failed', 'reason': final.get('reason')}


def pilot(key, records, readers, answers, people):
    tasks, critical = {}, []
    for group in ('drafts', *SUPPLEMENT):
        for task in key[group]:
            row = records[group].get(task)
            status = state(row, group == 'drafts')
            result = {'status': status, 'reason': (row or {}).get('reason')}
            if row and row.get('critical_errors'):
                critical.append({'task_id': task, 'issues': row['critical_errors']})
            if group == 'drafts':
                result['group'] = key['drafts'][task]
                if task not in answers:
                    require(all(state(r['drafts'].get(task)) != 'completed' for r in readers),
                            f'{task}: no delivered draft to review')
                if status in ('completed', 'interrupted', 'not_delivered'):
                    result.update(draft(task, row, readers, answers, people, critical))
            elif status == 'completed':
                checks = {k: row.get(k) for k in SUPPLEMENT[group]}
                if row.get('reviewer') is None and all(v is None for v in checks.values()):
                    result['status'] = 'pending_human_review'
                else:
                    person(row['reviewer'])
                    require(all(type(v) is bool for v in checks.values()), f'{task}: boolean assessment required')
                    success = all(checks.values())
                    require(success or text(row.get('reason')), f'{task}: reason required')
                    result.update(checks, status='succeeded' if success else 'failed')
            if result['status'] == 'succeeded' and critical and critical[-1]['task_id'] == task:
                result['status'] = 'critical_hold'
            tasks[task] = result

    def summary(ids):
        statuses = Counter(tasks[t]['status'] for t in ids)
        n, successes = statuses.total(), statuses['succeeded']
        observed = n > statuses['blocked'] + statuses['not_run'] + statuses['missing']
        return {'assigned': n, 'succeeded': successes if observed else None, 'rate': successes / n if observed else None,
                'counts': dict(statuses)}

    groups = {role: summary(t for t, r in key['drafts'].items() if r == role) for role in ('doctor', 'student')}
    overall, transfer = summary(key['drafts']), summary(key['transfer'])
    statuses = [row['status'] for row in tasks.values()]
    targets = None
    # Incomplete-input exercises affect round completion, never the primary or transfer thresholds.
    if all(tasks[t]['status'] in ('succeeded', 'failed', 'interrupted', 'not_delivered')
           for t in (*key['drafts'], *key['transfer'])):
        targets = (all(g['succeeded'] >= 5 for g in groups.values()) and overall['succeeded'] >= 10
                   and transfer['succeeded'] >= 5)
    return {**outcome(statuses, critical, targets), 'overall': overall, 'groups': groups, 'transfer': transfer,
            'incomplete': summary(key['incomplete']), 'tasks': tasks}


def report(base):
    key = read_json(base / 'allocation.json')
    stamp = fingerprint(key)
    records = read_json(base / 'records.json')
    require(records['round_sha256'] == stamp, 'allocation or version changed')
    answers = validate_runs(base, key, records)
    readers, people = [], set()
    if records['coordinator'] is not None:
        people.add(person(records['coordinator']))
    for name in 'ab':
        path = base / f'reviewer-{name}.json'
        form = read_json(path) if path.exists() else {'round_sha256': stamp, 'reviewer': None, 'ratings': {}, 'drafts': {}}
        require(form['round_sha256'] == stamp, 'review from different allocation or version')
        require(form['ratings'].keys() <= key['outputs'].keys() and form['drafts'].keys() <= key['drafts'].keys(),
                'unassigned rating')
        if form['reviewer'] is not None:
            identity = person(form['reviewer'])
            require(identity not in people, 'two independent reviewers and a separate coordinator required')
            people.add(identity)
        readers.append(form)
    for item in records['follow_up']:
        require(any(item['task_id'] in key[g] for g in GROUPS) and item['decision'] in (None, 'keep', 'narrow', 'defer')
                and all(text(item[k]) for k in ('issue', 'owner_role', 'next_check'))
                and (item['fix'] is None or text(item['fix'])), 'invalid follow-up record')
    plan = key['plan']
    return {'mode': plan['mode'], 'round_sha256': stamp, **{k: plan.get(k) for k in METADATA + HASHES},
            'release_authorized': False, 'human_acceptance': 'not_assessed', 'follow_up': records['follow_up'],
            'g4': writing(key, records, readers, answers), 'g7': pilot(key, records, readers, answers, people)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    create = actions.add_parser('prepare', help='create a new private directory with blank forms')
    create.add_argument('directory', type=Path)
    create.add_argument('--plan', type=Path, default=PLAN)
    actions.add_parser('report', help='read forms; print a JSON summary only').add_argument('directory', type=Path)
    args = parser.parse_args(argv)
    try:
        result = prepare(args.directory, read_json(args.plan)) if args.action == 'prepare' else report(args.directory)
        print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        print(json.dumps({'status': 'invalid', 'reason': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
