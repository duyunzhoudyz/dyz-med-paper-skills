"""G2: synthetic single-change controls, separate from hidden host and writing evaluations."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(rel):
    spec = importlib.util.spec_from_file_location(Path(rel).stem, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Freeze both the single changed field and the specific expected signal, not just the exit code.
PAIRS = (
    ('G2-LOC-01', 'position', 'quote:13 events', 'page:999', 'unsupported'),
    ('G2-LOC-02', 'position', 'quote:13 events', 'quote:37 events', 'not_found'),
    ('G2-STALE-01', 'attachment', '13 events', '14 events', 'stale'),
    ('G2-STALE-02', 'manuscript', '13 events', '14 events', 'MANUSCRIPT_STALE'),
    ('G2-CLOSE-01', 'verdict', 'resolved_in_text', 'not_found_in_text', 'LETTER_ACCEPT_NOT_IN_MANUSCRIPT'),
    ('G2-CLOSE-02', 'locator', 'quote:13 events', 'quote:37 events', 'RESOLVED_WITHOUT_LOCATOR'),
    ('G2-RESULT-01', 'denominator.value', 236, 235, 'value_mismatch'),
    ('G2-RESULT-02', 'p.adjustment', 'Holm', 'unadjusted', 'context_mismatch'),
)


def workflow_pairs():
    guide = load('dyz-med-guideline/scripts/audit_guideline.py')
    rev = load('dyz-med-revision/scripts/blind_rereview_pack.py')
    stats = load('dyz-med-results/scripts/check_result_consistency.py')
    fixture = json.loads((ROOT / 'tests/fixtures/result-consistency.json').read_bytes())
    with tempfile.TemporaryDirectory() as temp:
        ms = Path(temp) / 'results.txt'
        attachment = Path(temp) / 'table.txt'
        ms.write_bytes(b'13 events')
        attachment.write_bytes(b'13 events')
        doc = guide.init_skeleton('STROBE-Cohort', ms, attachment_paths=[attachment])
        doc['scope_item_ids'] = ['15']
        item = next(row for row in doc['items'] if row['id'] == '15')
        item.update(status='COVERED', evidence='quote:13 events', attachment=attachment.name)
        original = hashlib.sha256(ms.read_bytes()).hexdigest()

        def signals(key, value):
            ms.write_text(value if key == 'manuscript' else '13 events', encoding='utf-8')
            if key in ('position', 'attachment'):
                attachment.write_text(value if key == 'attachment' else '13 events', encoding='utf-8')
                item['evidence'] = value if key == 'position' else 'quote:13 events'
                report = guide.evaluate_audit(doc, ms, attachment_paths=[attachment])
                stat = report['locations']['15']['status']
                return [] if stat == 'located' and report['located_items'] == 1 else [stat]
            if key in ('verdict', 'locator', 'manuscript'):
                verdict = {'id': 'C1', 'blind_check_status': value if key == 'verdict' else 'resolved_in_text',
                           'blind_check_locator': value if key == 'locator' else 'quote:13 events'}
                response = {'id': 'C1', 'response_stance': 'ACCEPT', 'response': 'Revised.',
                            'status': 'verified_closed', 'change_locator': 'quote:13 events'}
                result = rev.reconcile_verdicts({'manuscript_sha256': original, 'verdicts': [verdict]}, [response], ms)
                return [row['code'] for row in result['conflicts'] if row['id'] in ('C1', '*')]
            reported = deepcopy(fixture['reported'])
            row = reported['reported_values'][0]
            if key == 'denominator.value':
                row['values'][key]['value'] = value
            else:
                row['context']['p']['adjustment'] = value
            result = stats.reconcile(fixture['results'], reported, {k: {'_nonempty': True} for k in ('manuscript', 'external-output')})
            return [r['code'] if r['location'].endswith(key) else 'unexpected' for r in result['differences'] + result['unverified']]

        for identity, field, control, mutant, expected in PAIRS:
            clean, errors = signals(field, control), signals(field, mutant)
            yield {'id': identity, 'expected_code': expected, 'critical': True, 'detected': expected in errors,
                   'false_positive': bool(clean), 'control': clean, 'observed': errors}


def evaluate():
    rows = list(workflow_pairs())
    for module in ('test_protected_semantics', 'test_claim_support'):
        rows.extend(load(f'tests/{module}.py').g2_results())
    if len(rows) != 20 or len({row['id'] for row in rows}) != 20:
        raise ValueError('Expected 20 distinct paired cases')
    return {'scope': 'synthetic_offline', 'pairs': rows, 'detected': sum(r['detected'] for r in rows),
            'false_positives': sum(r['false_positive'] for r in rows),
            'critical_misses': [r['id'] for r in rows if r['critical'] and not r['detected']]}


class PairedRiskTests(unittest.TestCase):
    def test_single_change_workflow_controls(self):
        for row in workflow_pairs():
            with self.subTest(pair=row['id']):
                self.assertTrue(row['detected'], row)
                self.assertFalse(row['false_positive'], row)

    def test_complete_g2_denominator(self):
        report = evaluate()
        self.assertGreaterEqual(report['detected'], 19)
        self.assertLessEqual(report['false_positives'], 2)
        self.assertEqual(report['critical_misses'], [])


if __name__ == '__main__':
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
