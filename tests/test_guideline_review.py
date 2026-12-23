"""Offline counterexamples for checklist mapping, scope and evidence location."""

from contextlib import redirect_stdout
import hashlib
import importlib.util
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('audit_guideline', ROOT / 'dyz-med-guideline/scripts/audit_guideline.py')
guide = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guide)


class GuidelineReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ms = Path(temp.name) / 'results.md'
        self.ms.write_text('# Results\n\n纳入 40 人。详见 Table 9。\n\nTable 10. Events\n\n'
                           '## Outcomes\n\nFollow-up: 30 days.\n\n## Outcomes\n\nFollow-up: 60 days.\n', encoding='utf-8')
        self.doc = guide.init_skeleton('STROBE-Cohort', self.ms)
        self.rows = {row['id']: row for row in self.doc['items']}

    def test_consort_19_checks_access_not_just_roles(self):
        items = guide.init_skeleton('CONSORT-2025', self.ms)['items']
        topic = next(row['topic'] for row in items if row['id'] == '19').lower()
        for term in ('access', 'random allocation sequence', 'enrol', 'assign'):
            self.assertIn(term, topic)

    def test_review_export_carries_source_and_scope_without_human_approval(self):
        self.assertEqual(len(guide.review_records('STROBE-Cohort')), 34)
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(guide.main(['review']), 0)
        records = json.loads(output.getvalue())
        rows = {(r['guideline_id'], r['item_id']): r for r in records}
        self.assertEqual((len(records), len(rows)), (299, 299))
        self.assertEqual(sum(key[0] == 'STROBE-Cohort' for key in rows), 34)
        for row in records:
            for key in ('version', 'source_id', 'source_url', 'design', 'applicability', 'requirement',
                        'review_date', 'reviewer', 'review_status', 'difference'):
                self.assertTrue(row.get(key), (row['guideline_id'], row['item_id'], key))
            self.assertEqual(row['human_review'], 'not_run')
        self.assertIn('access', rows['CONSORT-2025', '19']['requirement'].lower())
        self.assertIn('19', rows['CONSORT-2025', '19']['source_url'])
        self.assertEqual(rows['STROBE-CrossSectional', '6']['source_id'], '6a')
        self.assertIn('unexposed', rows['STROBE-Cohort', '14c']['requirement'].lower())
        self.assertIn('controls', rows['STROBE-CaseControl', '14b']['requirement'].lower())
        self.assertIn('qualification', rows['TRIPOD+AI', '8b']['requirement'].lower())
        self.assertEqual(rows['TRIPOD+AI', '9a']['applicability'], 'D')
        self.assertIn('case report', rows['CARE', '2']['requirement'].lower())
        self.assertIsNone(rows['STARD-2015', '1']['checklist_sha256'])
        self.assertEqual({key for (gid, key), row in rows.items() if gid == 'TRIPOD+AI' and row['applicability'] == 'D'},
                         {'9a', '12a', '12b', '12c', '15', '22', '27a', '27b'})
        self.assertEqual({key for (gid, key), row in rows.items() if gid == 'TRIPOD+AI' and row['applicability'] == 'E'},
                         {'12f', '12g', '20c', '24'})
        self.assertIn('exploratory', rows['STARD-2015', '12b']['requirement'].lower())
        self.assertIn('selection', rows['PRISMA-2020', '10a']['requirement'].lower())

    def test_structural_coverage_is_neither_location_nor_certification(self):
        self.rows['15'].update(status='COVERED', evidence='page:999')
        self.doc['scope_item_ids'] = ['15', '16a']
        self.doc['human_review'] = 'approved'
        report = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(report['contract_status'], 'valid')
        self.assertEqual(report['applicable_coverage_pct'], 2.9)
        self.assertEqual(report.get('located_items'), 0)
        self.assertEqual(report['out_of_scope_items'], 32)
        self.assertEqual(report['scope_counts']['MISSING'], 1)
        self.assertEqual(report['scope_applicable_coverage_pct'], 50.0)
        self.assertEqual(report['human_review'], 'not_run')
        self.assertEqual(report['certification'], 'not_certified_requires_human_review')
        self.rows['15']['evidence'] = 'quote:纳入 40 人。'
        report = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(report['located_items'], 1)
        self.assertEqual(report['locations']['15']['line'], 3)

    def test_only_unambiguous_in_scope_locators_count(self):
        cases = {'13a': 'section:Results', '13b': 'paragraph:2', '13c': 'table:10', '14a': 'quote:60 days.',
                 '14b': 'section:Outcomes', '14c': 'quote:Follow-up:', '15': 'table:1', '16a': 'paragraph:99',
                 '16b': 'table:9', '16c': '第 999 页', '17': 'quote:40 人。'}
        for iid, evidence in cases.items():
            self.rows[iid].update(status='COVERED', evidence=evidence)
        self.doc['scope_item_ids'] = list(cases)[:-1]
        report = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(report.get('located_items'), 4)
        self.assertEqual(report['out_of_scope_items'], 24)
        self.assertNotIn('17', report['locations'])
        matches = {iid: row['line'] for iid, row in report['locations'].items() if row['status'] == 'located'}
        self.assertEqual(matches, {'13a': 1, '13b': 9, '13c': 5, '14a': 13})
        for iid in ('14b', '14c'):
            self.assertEqual(report['locations'][iid]['status'], 'ambiguous')

    def test_table_titles_with_spaces_count_as_possible_duplicates_but_prose_does_not(self):
        for text, expected in [('Table 1. Baseline\nTable 1 Results', 'ambiguous'),
                               ('表 1 基线特征', 'located'), ('Table 1 shows the events.', 'not_found'),
                               ('Table 1.1 Outcomes', 'not_found')]:
            with self.subTest(text=text):
                self.ms.write_text(text, encoding='utf-8')
                doc = guide.init_skeleton('STROBE-Cohort', self.ms)
                doc['items'][0].update(status='COVERED', evidence='table:1')
                report = guide.evaluate_audit(doc, self.ms)
                self.assertEqual(report['locations']['1a']['status'], expected)

    def test_missing_stale_or_unreadable_input_cannot_confirm_text(self):
        self.rows['15'].update(status='COVERED', evidence='quote:40 人。')
        self.assertEqual(guide.evaluate_audit(self.doc, self.ms).get('located_items'), 1)
        self.assertEqual(guide.evaluate_audit(self.doc)['located_items'], 0)
        self.ms.write_text('纳入 40 人。', encoding='utf-8')
        changed = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(changed['manuscript_freshness'], 'stale')
        self.assertEqual(changed['located_items'], 0)
        self.ms.write_bytes(b'\xff\x00ab')
        binary = guide.init_skeleton('STROBE-Cohort', self.ms)
        binary['items'][0].update(status='COVERED', evidence='quote:ab')
        self.assertEqual(guide.evaluate_audit(binary, self.ms)['located_items'], 0)

    def test_stale_checklist_and_duplicate_rows_do_not_confirm_evidence(self):
        self.rows['15'].update(status='COVERED', evidence='quote:40 人。')
        self.doc['items'].append(self.rows['15'].copy())
        duplicate = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(duplicate['contract_status'], 'invalid')
        self.assertEqual(duplicate.get('located_items'), 0)
        self.doc['items'].pop()
        self.doc['guideline_version'] = 'outdated'
        stale = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual(stale['contract_status'], 'invalid')
        self.assertEqual(stale['located_items'], 0)

    def test_zero_denominator_and_invalid_scope_do_not_become_full_audits(self):
        for row in self.rows.values():
            row.update(status='NOT_APPLICABLE', comment='Synthetic control')
        report = guide.evaluate_audit(self.doc, self.ms)
        self.assertIsNone(report['applicable_coverage_pct'])
        self.assertEqual(report['coverage_label'], '无适用项')
        self.rows['15'].update(status='COVERED', evidence='quote:40 人。')
        self.doc['scope_item_ids'] = []
        empty = guide.evaluate_audit(self.doc, self.ms)
        self.assertEqual((empty['located_items'], empty['out_of_scope_items']), (0, 34))
        self.assertIsNone(empty['scope_applicable_coverage_pct'])
        for scope in ('15', ['15', '15'], ['999'], None):
            self.doc['scope_item_ids'] = scope
            invalid = guide.evaluate_audit(self.doc, self.ms)
            self.assertEqual(invalid['contract_status'], 'invalid')
            self.assertEqual(invalid['located_items'], 0)

    def test_hidden_examples_and_partial_numbers_are_not_evidence(self):
        draft = '<!--\n## Results\nTable 9. Events\n-->\n~~~text\n## Results\nTable 9. Events\n~~~\n113 events\n\n实际 13 例。'
        for location in ('section:Results', 'quote:13 events', 'table:9', 'quote:13 例。'):
            with self.subTest(location=location):
                result = guide.locate(draft, location)
                if location == 'quote:13 例。':
                    self.assertEqual(result['line'], 11)
                else:
                    self.assertEqual(result['status'], 'not_found')

    def test_excluded_content_preserves_visible_line_numbers_and_numeric_boundaries(self):
        draft = ('> > ```text\n> > 5 mg\n> > ```\n<div hidden="until-found">\n'
                 '<div>5 mg</div>\n5 mg\n</div>\nDose: 5 mg')
        self.assertEqual(guide.locate(draft, 'quote:5 mg').get('line'), 8)
        for source in ('-.5 mg', '.5 mg', '1<!--hidden-->5 mg', '1<span hidden>missing</span>5 mg',
                       '<span hidden>5 mg</span>', '<span style="display: none">5 mg</span>',
                       '<span title="5 mg">other</span>', '<script>5 mg</script>', '<div hidden>\n5 mg'):
            with self.subTest(source=source):
                self.assertEqual(guide.locate(source, 'quote:5 mg')['status'], 'not_found')
        self.assertEqual(guide.locate('1<!--hidden-->5 mg', 'quote:15 mg')['status'], 'located')
        self.assertEqual(guide.locate('Dose: .5 mg', 'quote:.5 mg')['status'], 'located')
        self.assertEqual(guide.locate('Dose: 1.5 mg', 'quote:.5 mg')['status'], 'not_found')

    def test_undeclared_scope_and_same_line_duplicates(self):
        self.ms.write_text('结果\n\n重复 重复\n\n表 1：基线\n表 1：随访\n', encoding='utf-8')
        doc = guide.init_skeleton('STROBE', self.ms)
        for row, evidence in zip(doc['items'], ('section:结果', 'quote:重复', 'table:1')):
            row.update(status='COVERED', evidence=evidence)
        report = guide.evaluate_audit(doc, self.ms)
        self.assertEqual(report.get('scope_kind'), 'undeclared')
        self.assertEqual(report['scope_counts']['MISSING'], 0)
        self.assertEqual(report['located_items'], 1)
        self.assertEqual(report['locations']['1b']['status'], 'ambiguous')
        self.assertEqual(report['locations']['2']['status'], 'ambiguous')

    def test_attachment_basename_collision_does_not_choose_a_file(self):
        first = self.ms.with_name('report.txt')
        second = self.ms.parent / 'variant' / 'report.txt'
        second.parent.mkdir()
        first.write_text('文内唯一位置', encoding='utf-8')
        second.write_text('另一个版本', encoding='utf-8')
        self.rows['15'].update(status='COVERED', evidence='quote:文内唯一位置', attachment=first.name)
        self.doc['attachments'] = [{'path': first.name, 'sha256': hashlib.sha256(first.read_bytes()).hexdigest()}]
        report = guide.evaluate_audit(self.doc, self.ms, attachment_paths=[first, second])
        self.assertEqual(report['locations']['15']['status'], 'ambiguous')
        self.assertEqual(report['located_items'], 0)

    def test_attachment_requires_explicit_input_and_matching_content(self):
        attachment = self.ms.with_name('supplement.md')
        attachment.write_text('表 S1：随访\n', encoding='utf-8')
        self.rows['15'].update(status='COVERED', evidence='table:S1', attachment=attachment.name)
        self.rows['13a'].update(status='COVERED', evidence='quote:40 人。')
        self.doc['attachments'] = [{'path': attachment.name, 'sha256': hashlib.sha256(attachment.read_bytes()).hexdigest()}]
        self.assertEqual(guide.evaluate_audit(self.doc, self.ms).get('located_items'), 1)
        bound = guide.init_skeleton('STROBE-Cohort', self.ms, attachment_paths=[attachment])
        self.assertEqual(bound['attachments'], self.doc['attachments'])
        report = guide.evaluate_audit(self.doc, self.ms, attachment_paths=[attachment])
        self.assertEqual(report['located_items'], 2)
        self.assertEqual(report['locations']['15']['source'], attachment.name)
        attachment.write_text('表 S1：修订随访\n', encoding='utf-8')
        report = guide.evaluate_audit(self.doc, self.ms, attachment_paths=[attachment])
        self.assertEqual(report['located_items'], 1)
        self.assertEqual(report['locations']['15']['status'], 'stale')


if __name__ == '__main__':
    unittest.main()
