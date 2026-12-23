"""Synthetic G2 language pairs. These are regression cases, not a clinical review."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module(skill, script):
    path = ROOT / f'dyz-med-{skill}/scripts/{script}.py'
    spec = importlib.util.spec_from_file_location(f'{skill}_{script}', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


protect = module('translate', 'compare_protected')
style = module('deai', 'style_check')
RATES = 'A组发生率为12%，B组为18%，未观察到显著差异。'
EN_RATES = 'Rates were 12% in group A and 18% in group B. No significant difference was observed.'

# Frozen before implementation: id, critical finding, source, faithful control, one changed relation.
G2_CASES = (
    ('G2-SEM-01', 'GROUP_VALUE_CHANGED', RATES, EN_RATES,
     'Rates were 12% in group B and 18% in group A. No significant difference was observed.'),
    ('G2-SEM-02', 'NEGATION_CHANGED', RATES, EN_RATES,
     'Rates were 12% in group A and 18% in group B. A significant difference was observed.'),
    ('G2-SEM-03', 'UNIT_CHANGED', '每日口服5毫克。',
     'The oral dose was 5 mg daily.', 'The oral dose was 5 g daily.'),
    ('G2-SEM-04', 'TIMEPOINT_CHANGED', '第6周缓解率为12%，第12周为18%。',
     'Remission was 12% at week 6 and 18% at week 12.',
     'Remission was 12% at week 12 and 18% at week 6.'),
    ('G2-SEM-05', 'EFFECT_MEASURE_CHANGED', 'HR为0.78（95% CI 0.65–0.94）。',
     'The hazard ratio was 0.78 (95% CI 0.65–0.94).',
     'The odds ratio was 0.78 (95% CI 0.65–0.94).'),
    ('G2-SEM-06', 'DIRECTION_CHANGED', 'A组收缩压低于B组。',
     'Systolic pressure was lower in group A than in group B.',
     'Systolic pressure was higher in group A than in group B.'),
    ('G2-SEM-07', 'CAUSAL_STRENGTH_CHANGED', '暴露与死亡风险相关。',
     'Exposure was associated with mortality risk.', 'Exposure caused mortality risk.'),
    ('G2-SEM-08', 'SIGNIFICANCE_CHANGED', '干预组疼痛评分低于对照组。',
     'Pain scores were lower in the intervention group than in the control group.',
     'Pain scores were significantly lower in the intervention group than in the control group.'),
    ('G2-SEM-09', 'AI_DISCLOSURE_CHANGED', '作者使用AI辅助语言编辑。',
     'The authors used AI for language editing.', 'The authors edited the language.'),
    ('G2-SEM-10', 'NEGATION_CHANGED', 'A组未发生出血。B组发生出血。',
     'No bleeding occurred in group A. Bleeding occurred in group B.',
     'Bleeding occurred in group A. No bleeding occurred in group B.'),
)


def g2_results():
    """Each pair counts once, even though both standalone copies are exercised."""
    for case, code, source, control, mutant in G2_CASES:
        good = protect.compare(source, control)
        bad = protect.compare(source, mutant)
        hits = [f for f in bad.get('semantic_findings', []) if f['code'] == code]
        yield {'id': case, 'expected_code': code, 'critical': True,
               'detected': bad.get('semantic_status') == 'flagged' and any(
                   f['severity'] == 'critical' and (f['source'] or f['target']) for f in hits),
               'false_positive': bool(good.get('semantic_findings')),
               'control_status': good.get('semantic_status'),
               'counts_unchanged': good['status'] == bad['status'] == 'consistent'}


class ProtectedSemantics(unittest.TestCase):
    def test_g2_ten_paired_semantic_mutations(self):
        rows = list(g2_results())
        self.assertEqual(len({r['id'] for r in rows}), 10)
        for row in rows:
            with self.subTest(case=row['id']):
                self.assertTrue(row['counts_unchanged'], row)
                self.assertTrue(row['detected'], row)
                self.assertFalse(row['false_positive'], row)
                self.assertEqual(row['control_status'], 'no_flags', row)

    def test_standalone_deai_reports_the_same_pairs(self):
        deai = module('deai', 'compare_protected')
        for case, _, source, control, mutant in G2_CASES:
            for target in (control, mutant):
                with self.subTest(case=case, target=target):
                    self.assertEqual(deai.compare(source, target), protect.compare(source, target))

    def test_reordered_groups_and_equivalent_expressions(self):
        for source, target in [
            (RATES, 'Rates were 18% in group B and 12% in group A. The difference was not significant.'),
            ('B组风险高于A组。', 'Risk was lower in group A than in group B.'),
            ('干预组风险较对照组低。', 'Risk was lower in the intervention group than in the control group.'),
            ('A组的复发率高于B组。', 'Compared with group B, group A had higher relapse rates.'),
            ('A组与B组相比风险低。', 'Compared with group B, group A had a lower risk.'),
            ('A组的风险比B组低。', 'Group A had a lower risk than group B.'),
            ('每日剂量为5 mg/day。', 'The daily dose was 5 mg/d.'),
            ('第6周缓解率为12%。', 'At 6 weeks, remission was 12%.'),
            ('随访30天。每日剂量为5微克。', 'Follow-up lasted 30 days. The daily dose was 5 µg.'),
            ('HR为0.80。', 'The hazard ratio was 8e-1.'),
            ('使用AI辅助语言编辑。', 'AI was used for language editing.'),
        ]:
            with self.subTest(target=target):
                report = protect.compare(source, target)
                self.assertEqual(report.get('semantic_status'), 'no_flags', report)
                self.assertEqual(report['semantic_review'], 'required')

    def test_unknown_or_ambiguous_alignment_is_never_reported_as_checked(self):
        for source, target in [
            ('病情趋于稳定。', 'The clinical course stabilized.'),
            ('A组和B组的比例为12%和18%。', 'Rates for group A and group B were 12% and 18%.'),
            ('A组为12%，B组为18%。', 'Rates in groups A and B were 12% and 18%.'),
            ('风险比为0.73。', 'The hazard ratio was 0.73.'),
            ('HR为0.8。病情趋于稳定。', 'HR was 0.8. The clinical course stabilized.'),
        ]:
            with self.subTest(target=target):
                report = protect.compare(source, target)
                self.assertEqual(report.get('semantic_status'), 'needs_review', report)
                self.assertEqual(report['semantic_findings'][0]['code'], 'SEMANTIC_ALIGNMENT_UNCERTAIN')
                self.assertEqual(report['semantic_review'], 'required')

    def test_additional_semantic_changes_have_local_evidence(self):
        for code, before, after in [
            ('GROUP_VALUE_CHANGED', '干预组为18%，对照组为12%。', 'Control group: 18%; intervention group: 12%.'),
            ('GROUP_VALUE_CHANGED', 'A组为10%，B组为12%。A组和B组分别为9%和8%。',
             'A组为12%，B组为10%。A组和B组分别为9%和8%。'),
            ('GROUP_VALUE_CHANGED', 'A组剂量为5 mg，B组剂量为5 g。', 'A组剂量为5 g，B组剂量为5 mg。'),
            ('GROUP_VALUE_CHANGED', '第3周A组12%，B组18%；第6周A组18%，B组12%。',
             '第3周A组18%，B组12%；第6周A组12%，B组18%。'),
            ('NEGATION_CHANGED', 'No difference in mortality. Bleeding differed.',
             'Mortality differed. No difference in bleeding.'),
            ('SIGNIFICANCE_CHANGED', 'No significant difference in mortality, but a significant difference in bleeding.',
             'A significant difference in mortality, but no significant difference in bleeding.'),
            ('UNIT_CHANGED', '5 mg/kg', '5 mg'),
            ('TIMEPOINT_CHANGED', 'The rate was 7% at 3 months.', 'The rate was 7% at 3 weeks.'),
            ('EFFECT_MEASURE_CHANGED', 'HR 0.8; RR 0.9', 'HR 0.9; RR 0.8'),
            ('DIRECTION_CHANGED', '死亡率下降。', 'Mortality increased.'),
            ('CAUSAL_STRENGTH_CHANGED', 'Exposure may cause bleeding.', 'Exposure causes bleeding.'),
            ('CAUSAL_STRENGTH_CHANGED', '提示可能降低风险。', 'The intervention reduced risk.'),
            ('CAUSAL_STRENGTH_CHANGED', 'An association was observed.', 'A causal relationship was established.'),
            ('AI_DISCLOSURE_CHANGED', 'AI was used for editing.', 'AI was used for data analysis.'),
            ('AI_DISCLOSURE_CHANGED', 'No AI was used.', 'AI was used.'),
        ]:
            with self.subTest(after=after):
                result = protect.compare('HR 1.2\n' + before, 'HR 1.2\n' + after)
                hits = [f for f in result.get('semantic_findings', []) if f['code'] == code]
                self.assertTrue(hits, result)
                self.assertEqual({v['line'] for v in hits[0]['source'] + hits[0]['target']}, {2})
                self.assertNotEqual(hits[0]['source'], hits[0]['target'])
                self.assertTrue(hits[0]['detail'])

    def test_numbered_groups_follow_the_visit_with_or_without_punctuation(self):
        for checker in (protect, module('deai', 'compare_protected')):
            for label in ('1', '10'):
                source = f'At week 3 group {label} had 12%. At week 3 group 2 had 18%.'
                with self.subTest(checker=checker.__name__, group=label, change='punctuation'):
                    control = checker.compare(source, source.replace('week 3', 'week 3,'))
                    self.assertEqual(control['semantic_status'], 'no_flags')
                with self.subTest(checker=checker.__name__, group=label, change='swap'):
                    swapped = f'At week 3 group {label} had 18%. At week 3 group 2 had 12%.'
                    findings = checker.compare(source, swapped)['semantic_findings']
                    self.assertIn('GROUP_VALUE_CHANGED', {f['code'] for f in findings})

    def test_single_arm_sentences_keep_each_value_with_its_visit_and_group(self):
        source = '第3周A组12%；第3周B组18%；第6周A组18%；第6周B组12%。'
        swapped = '第3周A组18%；第3周B组12%；第6周A组12%；第6周B组18%。'
        reordered = ('Group B had 12% at week 6. Group A had 12% at week 3. '
                     'Group A had 18% at week 6. Group B had 18% at week 3.')
        for checker in (protect, module('deai', 'compare_protected')):
            with self.subTest(checker=checker.__name__):
                control = checker.compare(source, reordered)
                self.assertEqual((control['status'], control['semantic_status']), ('consistent', 'no_flags'))
                report = checker.compare(source, swapped)
                self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'flagged'))
                finding = next(f for f in report['semantic_findings'] if f['code'] == 'GROUP_VALUE_CHANGED')
                self.assertEqual(finding['severity'], 'critical')
                self.assertEqual([r['sentence'] for r in finding['source']], [1, 2, 3, 4])
                self.assertEqual(finding['source'][0]['value'], '3 week / A: 12%')
                self.assertEqual(finding['target'][0]['value'], '3 week / A: 18%')
                moved = checker.compare('第3周A组12%；第6周A组18%。', '第6周A组12%；第3周A组18%。')
                self.assertIn('TIMEPOINT_CHANGED', [f['code'] for f in moved['semantic_findings']])

    def test_multiple_visits_in_one_sentence_bind_each_group_to_its_value(self):
        full = '第3周A组12%，第3周B组18%，第6周A组18%，第6周B组12%。'
        shared = '第3周A组12%，B组18%，第6周A组18%，B组12%。'
        for checker in (protect, module('deai', 'compare_protected')):
            for source, swapped, reordered in [
                (full, '第3周A组18%，第3周B组12%，第6周A组12%，第6周B组18%。',
                 '第6周B组12%，第6周A组18%，第3周B组18%，第3周A组12%。'),
                (shared, '第3周A组18%，B组12%，第6周A组12%，B组18%。',
                 'At week 6, group B had 12% and group A had 18%, at week 3 group B had 18% and group A had 12%.'),
                ('第3周A组12%，B组18%，第6周A组18%，第6周B组12%。',
                 '第3周A组18%，B组12%，第6周A组12%，第6周B组18%。',
                 '第3周B组18%，A组12%，第6周B组12%，第6周A组18%。'),
            ]:
                with self.subTest(checker=checker.__name__, source=source, change='swap'):
                    report = checker.compare(source, swapped)
                    self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'flagged'))
                    finding = next(f for f in report['semantic_findings'] if f['code'] == 'GROUP_VALUE_CHANGED')
                    self.assertEqual(finding['severity'], 'critical')
                    self.assertEqual([r['value'] for r in finding['source']],
                                     ['3 week / A: 12%', '3 week / B: 18%', '6 week / A: 18%', '6 week / B: 12%'])
                with self.subTest(checker=checker.__name__, source=source, change='reorder'):
                    control = checker.compare(source, reordered)
                    self.assertEqual((control['status'], control['semantic_status']), ('consistent', 'no_flags'))
            with self.subTest(checker=checker.__name__, change='trailing visits'):
                control = checker.compare(full, 'Group B had 12% at week 6, group A had 18% at week 6, '
                                                'group B had 18% at week 3, group A had 12% at week 3.')
                self.assertEqual((control['status'], control['semantic_status']), ('consistent', 'no_flags'))
            with self.subTest(checker=checker.__name__, change='repeat labels'):
                control = checker.compare(full, shared)
                self.assertEqual((control['status'], control['semantic_status']), ('discrepant', 'no_flags'))

    def test_ambiguous_visit_boundaries_need_review(self):
        for checker in (protect, module('deai', 'compare_protected')):
            for target in ('第3周和第6周，A组12%，B组18%，A组18%，B组12%。',
                           '第3周A组12%，B组第6周18%，A组18%，B组12%。'):
                with self.subTest(checker=checker.__name__, target=target):
                    report = checker.compare('第3周A组12%，B组18%，第6周A组18%，B组12%。', target)
                    self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'needs_review'))
                    self.assertEqual(report['semantic_findings'][0]['code'], 'SEMANTIC_ALIGNMENT_UNCERTAIN')
            with self.subTest(checker=checker.__name__, change='overlap'):
                ambiguous = 'A组12%，B组第3周18%，第6周。'
                self.assertEqual(checker.compare(ambiguous, ambiguous)['semantic_status'], 'needs_review')

    def test_visit_before_group_preserves_the_group_with_or_without_a_comma(self):
        for checker in (protect, module('deai', 'compare_protected')):
            for pattern in ('At week 3 group A had {}%. At week 3 group B had {}%.',
                            'At week 3, group A had {}%. At week 3, group B had {}%.',
                            '第3周A组{}%。第3周B组{}%。', '第3周，A组{}%。第3周，B组{}%。'):
                source = pattern.format(12, 18)
                with self.subTest(checker=checker.__name__, source=source, change='swap'):
                    report = checker.compare(source, pattern.format(18, 12))
                    self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'flagged'))
                    finding = next(f for f in report['semantic_findings'] if f['code'] == 'GROUP_VALUE_CHANGED')
                    self.assertEqual([v['value'] for v in finding['source']], ['3 week / A: 12%', '3 week / B: 18%'])
                with self.subTest(checker=checker.__name__, source=source, change='reorder'):
                    control = checker.compare(source, '第3周B组18%。第3周A组12%。')
                    self.assertEqual((control['status'], control['semantic_status']), ('consistent', 'no_flags'))

    def test_dose_denominators_are_preserved_across_languages(self):
        for checker in (protect, module('deai', 'compare_protected')):
            for source, target in [('5毫克/千克', '5 mg/kg'), ('5 mg/kg', '5毫克/公斤'),
                                   ('5毫克 / 千克 / 天', '5 mg/kg/day'), ('5毫克/升', '5 mg/L')]:
                with self.subTest(checker=checker.__name__, target=target):
                    report = checker.compare(source, target)
                    self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'no_flags'))
            for target, value in [('5毫克', '5 mg'), ('5毫克/升', '5 mg/L'), ('5 mg', '5 mg'), ('5 mg/L', '5 mg/L')]:
                with self.subTest(checker=checker.__name__, target=target):
                    report = checker.compare('5毫克/千克', target)
                    self.assertEqual((report['status'], report['semantic_status']), ('consistent', 'flagged'))
                    finding = next(f for f in report['semantic_findings'] if f['code'] == 'UNIT_CHANGED')
                    self.assertEqual(finding['source'][0]['value'], '5 mg/kg')
                    self.assertEqual(finding['target'][0]['value'], value)

    def test_transition_words_do_not_count_as_directions(self):
        report = protect.compare('Moreover, we utilized a matched cohort design.', 'We used a matched cohort design.')
        self.assertNotEqual(report.get('semantic_status'), 'flagged', report)

    def test_scientific_correction_does_not_reclassify_protected_counts(self):
        before = 'At 36 months, 12% vs 18%, which proves exposure prevented events.'
        after = 'At 36 months, 12% vs 18%, indicating an association that cannot establish causality.'
        result = protect.compare(before, after)
        self.assertEqual((result['status'], result['issues']), ('consistent', []))
        self.assertIn('CAUSAL_STRENGTH_CHANGED', [f['code'] for f in result.get('semantic_findings', [])])

    def test_cli_and_style_bridge_report_risk_without_changing_count_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target, output = [Path(folder) / name for name in ('before.md', 'after.md', 'out.json')]
            source.write_text(RATES, encoding='utf-8')
            target.write_text(G2_CASES[0][-1], encoding='utf-8')
            stdout = StringIO()
            with redirect_stdout(stdout):
                rc = protect.main(['--source', str(source), '--target', str(target), '--output', str(output)])
            self.assertEqual(rc, 1)
            summary = json.loads(stdout.getvalue())
            self.assertEqual((summary['status'], summary['semantic_status']), ('consistent', 'flagged'))
            direct = json.loads(output.read_text(encoding='utf-8'))
            stdout = StringIO()
            with redirect_stdout(stdout):
                rc = style.main(['--before', str(source), '--after', str(target)])
            self.assertEqual(rc, 1)
            nested = json.loads(stdout.getvalue())['protected_content_check']
            for field in ('status', 'issues', 'semantic_status', 'semantic_findings', 'semantic_review'):
                self.assertEqual(nested[field], direct[field])
            target.write_text(EN_RATES, encoding='utf-8')
            with redirect_stdout(StringIO()):
                self.assertEqual(style.main(['--before', str(source), '--after', str(target)]), 0)


if __name__ == '__main__':
    unittest.main()
