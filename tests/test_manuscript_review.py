"""Synthetic case pairs for the read-only review and response-to-text boundary."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(skill, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f'dyz-med-{skill}/scripts/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


revision = load('revision', 'blind_rereview_pack')


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ms = self.root / 'paper.md'
        self.ms.write_text('摘要：事件为 13 例。\n\n结果：暴露组发生 13 例。\n', encoding='utf-8')
        self.table = self.root / 'table.txt'
        self.table.write_text('Exposed events: 13', encoding='utf-8')
        self.loc = '暴露组发生 13 例'
        self.item = {'id': 'NUM-1', 'severity': 'critical', 'quote': self.loc, 'location': '结果',
                     'source': self.ref(self.table), 'source_locator': 'Exposed events: 13',
                     'impact': '分子可能错误', 'action': '以核实的原表为准', 'owner_role': 'author',
                     'recheck': '用两处原文核实人数'}
        self.doc = {'manuscript': self.ref(self.ms), 'findings': [self.item], 'not_run': ['registration']}
        self.verdict = {'manuscript_sha256': self.ref(self.ms)['sha256'], 'verdicts': [
            {'id': 'NUM-1', 'blind_check_status': 'resolved_in_text', 'blind_check_locator': 'quote:' + self.loc}]}
        self.responses = {'responses': [{'id': 'NUM-1', 'response_stance': 'ACCEPT', 'status': 'verified_closed',
                                       'response': '已修订', 'change_locator': 'quote:' + self.loc}]}

    def ref(self, path):
        return {'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_one_identity_keeps_locations_and_prioritizes_without_writes(self):
        review = load('manuscript-diagnose', 'review_findings')
        self.doc['findings'].append(dict(self.item, quote='事件为 13 例', location='摘要'))
        self.doc['findings'].extend(dict(self.item, id=f'X-{n}', severity=s) for n, s in
                                    enumerate(('suggestion', 'minor', 'critical', 'critical', 'critical')))
        snapshot = {p: p.read_bytes() for p in self.root.iterdir()}
        saved = copy.deepcopy(self.doc)
        result = review.summarize(self.root, self.doc)
        self.assertEqual([x['id'] for x in result['priority']], ['NUM-1', 'X-2', 'X-3'])
        self.assertEqual((result['remaining'], result['remaining_critical']), (3, 1))
        self.assertEqual(len(result['findings']), 6)
        self.assertEqual({x['line'] for x in result['priority'][0]['occurrences']}, {1, 3})
        self.assertEqual(result['not_run'], ['registration'])
        self.assertEqual(self.doc, saved)
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.root.iterdir()})

    def close(self):
        evidence = self.root / 'review.json'
        self.check = {'id': 'review-1', 'issue_id': 'NUM-1', 'execution_status': 'completed',
                      'applicability': 'applicable', 'domain_result': {'namespace': 'issue_review', 'value': 'supports_closure'},
                      'manuscript': self.doc['manuscript'], 'source': self.item['source'], 'quote': self.loc,
                      'source_locator': self.item['source_locator'], 'reviewer_role': 'synthetic_control'}
        evidence.write_text(json.dumps(self.check), encoding='utf-8')
        self.item.update(status='verified_closed', verification_check_id='review-1', evidence=self.ref(evidence))
        return evidence

    def test_current_and_applicable_alone_cannot_close(self):
        review = load('manuscript-diagnose', 'review_findings')
        evidence = self.close()
        self.assertEqual(review.summarize(self.root, self.doc)['verified_closed'], 1)
        for field, value in [('domain_result', {'namespace': 'issue_review', 'value': 'REJECT'}),
                             ('applicability', 'not_applicable'), ('execution_status', 'blocked'),
                             ('issue_id', 'OTHER-1'), ('quote', '不存在'), ('reviewer_role', ''),
                             ('source_locator', 'wrong row'), ('id', 'review-2')]:
            with self.subTest(field=field):
                evidence.write_text(json.dumps({**self.check, field: value}), encoding='utf-8')
                self.item['evidence'] = self.ref(evidence)
                result = review.summarize(self.root, self.doc)
                self.assertEqual(result['verified_closed'], 0)
                self.assertIn('CLOSURE_UNSUPPORTED', result['priority'][0]['flags'])

    def test_stale_ambiguous_or_absent_evidence_and_path_escape(self):
        review = load('manuscript-diagnose', 'review_findings')
        evidence = self.close()
        evidence.write_text('{}', encoding='utf-8')
        self.assertEqual(review.summarize(self.root, self.doc)['verified_closed'], 0)
        self.close()
        self.table.write_text('Exposed events: 37', encoding='utf-8')
        result = review.summarize(self.root, self.doc)
        self.assertEqual(result['verified_closed'], 0)
        self.assertIn('SOURCE_STALE', result['priority'][0]['flags'])
        self.table.unlink()
        self.item['quote'] = '13 例'
        row = review.summarize(self.root, self.doc)['priority'][0]
        self.assertTrue({'SOURCE_UNAVAILABLE', 'QUOTE_AMBIGUOUS'} <= set(row['flags']))
        self.item['source']['path'] = '../unrelated.txt'
        with self.assertRaises(ValueError):
            review.summarize(self.root, self.doc)

    def test_valid_response_must_resolve_against_current_text(self):
        report = revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
        self.assertEqual(report['blind_resolved_count'], 1)
        self.assertEqual(report['responded_count'], 1)
        self.assertEqual(report['implemented_count'], 1)
        self.assertEqual(report['status'], 'reconciled')
        for loc in ('', 'quote:13 例', 'page:999', 'quote:37 例'):
            with self.subTest(loc=loc):
                v = copy.deepcopy(self.verdict)
                v['verdicts'][0]['blind_check_locator'] = loc
                report = revision.reconcile_verdicts(v, self.responses, self.ms)
                self.assertEqual(report['blind_resolved_count'], 0)
                self.assertEqual(report['status'], 'conflicts_found')
        self.assertEqual(revision.reconcile_verdicts(self.verdict, self.responses)['blind_resolved_count'], 0)

    def test_only_visible_numeric_evidence_can_close(self):
        review = load('manuscript-diagnose', 'review_findings')
        self.item['quote'] = self.loc = '13 events'
        for content in ('113 events', '0.13 events', '-13 events', '<!-- 13 events -->', '~~~text\n13 events\n~~~'):
            with self.subTest(content=content):
                self.ms.write_text(content, encoding='utf-8')
                self.doc['manuscript'] = self.ref(self.ms)
                self.close()
                self.assertEqual(review.summarize(self.root, self.doc)['verified_closed'], 0)
                self.verdict['manuscript_sha256'] = self.ref(self.ms)['sha256']
                self.verdict['verdicts'][0]['blind_check_locator'] = 'quote:13 events'
                self.responses['responses'][0]['change_locator'] = 'quote:13 events'
                self.assertEqual(revision.reconcile_verdicts(self.verdict, self.responses, self.ms)['blind_resolved_count'], 0)
        self.ms.write_text('13 events', encoding='utf-8')
        self.doc['manuscript'] = self.ref(self.ms)
        for content in ('Exposed events: 130', 'Exposed events: 13.7'):
            self.table.write_text(content, encoding='utf-8')
            self.item['source'] = self.ref(self.table)
            self.close()
            self.assertEqual(review.summarize(self.root, self.doc)['verified_closed'], 0)

    def test_partial_dose_and_hidden_dose_cannot_close_or_resolve(self):
        review = load('manuscript-diagnose', 'review_findings')
        self.item['quote'] = self.loc = '5 mg'
        self.verdict['verdicts'][0]['blind_check_locator'] = 'quote:5 mg'
        self.responses['responses'][0]['change_locator'] = 'quote:5 mg'
        for text, expected in [('Dose: 5 mg', 1), ('.5 mg', 0), ('-.5 mg', 0), ('0.5 mg', 0),
                               ('1<!--hidden-->5 mg', 0), ('> ~~~text\n> 5 mg\n> ~~~', 0),
                               ('<span hidden>5 mg</span>', 0), ('<span>5 mg</span>', 1)]:
            with self.subTest(text=text):
                self.ms.write_text(text, encoding='utf-8')
                self.doc['manuscript'] = self.ref(self.ms)
                self.close()
                self.verdict['manuscript_sha256'] = self.ref(self.ms)['sha256']
                report = revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
                self.assertEqual((review.summarize(self.root, self.doc)['verified_closed'],
                                  report['blind_resolved_count']), (expected, expected))

    def test_quote_boundaries_cannot_establish_a_false_unique_resolution(self):
        review = load('manuscript-diagnose', 'review_findings')
        for text, quote, count in [
                ('HR was 1.85.', 'HR was 1.', 0), ('HR was 1.', 'HR was 1.', 1),
                ('HR=1，95% CI\n95% CI', '95% CI', 0), ('Dose: 5 mg\nGroup 1\n5 mg', '5 mg', 0),
                ('Dose: 5 mg\r\nGroup 1\r\n5 mg', '5 mg', 0),
                ('- ```text\n  5 mg\n  ```\nDose: 0.5 mg', '5 mg', 0),
                ('1. ~~~\n   5 mg\n   ~~~\nDose: 0.5 mg', 'Dose: 0.5 mg', 1),
                ('Study 1<br>5 mg', '15 mg', 0), ('Study 1<br/>5 mg', '5 mg', 1),
                ('<p>Study 1</p><p>5 mg</p>', '15 mg', 0)]:
            with self.subTest(text=text, quote=quote):
                self.ms.write_bytes(text.encode())
                self.doc['manuscript'] = self.ref(self.ms)
                self.item['quote'] = self.loc = quote
                self.close()
                self.verdict['manuscript_sha256'] = self.ref(self.ms)['sha256']
                self.verdict['verdicts'][0]['blind_check_locator'] = 'quote:' + quote
                self.responses['responses'][0]['change_locator'] = 'quote:' + quote
                resolved = revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
                self.assertEqual((review.summarize(self.root, self.doc)['verified_closed'],
                                  resolved['blind_resolved_count']), (count, count))

    def test_nonmatching_or_absent_response_locator_is_not_resolved(self):
        for loc in (None, 'quote:37 events', 'quote:摘要：事件为 13 例。'):
            with self.subTest(locator=loc):
                self.responses['responses'][0].update(status='awaiting_verification', change_locator=loc)
                result = revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
                self.assertEqual(result['status'], 'conflicts_found')
                self.assertEqual(result['blind_resolved_count'], 0)

    def test_pending_status_not_dependent_on_input_order(self):
        review = load('manuscript-diagnose', 'review_findings')
        self.doc['findings'].append(dict(self.item, quote='事件为 13 例', location='摘要', status='awaiting_verification'))
        for rows in (self.doc['findings'], self.doc['findings'][::-1]):
            result = review.summarize(self.root, {**self.doc, 'findings': rows})
            self.assertEqual(result['priority'][0]['status'], 'open')

    def test_missing_duplicate_or_only_replied_cannot_be_closed(self):
        for key, rows in [('responses', self.responses), ('verdicts', self.verdict)]:
            with self.subTest(key=key):
                rows[key].append(dict(rows[key][0]))
                with self.assertRaises(ValueError):
                    revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
                rows[key].pop()
        self.verdict['verdicts'].append({'id': 'MISSING', 'blind_check_status': 'not_found_in_text'})
        del self.responses['responses'][0]['change_locator']
        report = revision.reconcile_verdicts(self.verdict, self.responses, self.ms)
        self.assertEqual((report['total_items'], report['responded_count'], report['implemented_count']), (2, 1, 0))
        self.assertTrue({'MISSING_RESPONSE', 'CLOSURE_WITHOUT_CHANGE'} <= {c['code'] for c in report['conflicts']})
