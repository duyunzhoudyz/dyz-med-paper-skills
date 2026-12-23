"""G1：从演示输入独立复算，不读取演示结果，也不以待测脚本的输出生成期望值。"""

import csv
import importlib.util
import math
import statistics
import tempfile
import unittest
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT / 'demos/01_cohort_strobe/cohort_deidentified.csv'
BCG = ROOT / 'demos/02_bcg_meta_prisma/bcg_trials_colditz1994.csv'
DIAGNOSTIC = ROOT / 'demos/03_diagnostic_stard/diagnostic_cohort.csv'
Z = statistics.NormalDist().inv_cdf(0.975)


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'dyz-med-analyze/scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


table1 = load('table1_summary')
km = load('km_survival')
meta = load('meta_analysis')
diag = load('diagnostic_accuracy')


def read_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def pairwise_dl(rows):
    # 按研究对展开 Q 与 DL 分母，在 RR 尺度做加权几何平均；仅用于无零格的 BCG 数据。
    rr, precision = [], []
    for row in rows:
        a, b, c, d = (int(row[key]) for key in ('tpos', 'tneg', 'cpos', 'cneg'))
        rr.append(Fraction(a * (c + d), c * (a + b)))
        precision.append(1 / (Fraction(b, a * (a + b)) + Fraction(d, c * (c + d))))
    total = sum(precision)
    q, denominator = 0., Fraction(0)
    for i, j in combinations(range(len(rr)), 2):
        pair = precision[i] * precision[j] / total
        q += pair * math.log(rr[i] / rr[j]) ** 2
        denominator += 2 * pair
    df = len(rr) - 1
    tau2 = max(0., (q - df) / denominator)
    weights = [w / (1 + tau2 * w) for w in precision]
    estimate = math.prod(r ** (w / sum(weights)) for r, w in zip(rr, weights))
    return estimate, 1 / math.sqrt(sum(weights)), q, tau2, 100 * max(0., 1 - df / q)


def trapezoid_auc(positive, negative):
    # 每一档同分值只产生一条线段，面积用两倍的整数格数累计。
    cases, controls = Counter(positive), Counter(negative)
    height = area = 0
    for score in sorted(cases | controls, reverse=True):
        area += controls[score] * (2 * height + cases[score])
        height += cases[score]
    return Fraction(area, 2 * len(positive) * len(negative))


class StatisticalReferences(unittest.TestCase):
    def near(self, actual, expected, decimals=4):
        self.assertAlmostEqual(actual, float(expected), delta=0.5 * 10 ** -decimals + 1e-12)

    def test_table1_sample_sd_inclusive_quartiles_and_equal_arm_pearson_balance(self):
        result = table1.summarize_table1(COHORT, 'exposure', ['age_years', 'bmi', 'hba1c_pct'], ['sex', 'ckd_stage'])
        rows = read_rows(COHORT)
        groups = {g: [r for r in rows if r['exposure'] == g] for g in ('Exposed', 'Unexposed')}
        self.assertEqual(result['group_counts'], {'Exposed': 120, 'Unexposed': 120})
        self.assertEqual([len(g) for g in groups.values()], [120, 120])
        for key in ('age_years', 'bmi', 'hba1c_pct'):
            row = next(r for r in result['rows'] if r['variable'] == key)
            samples = [[Fraction(r[key]) for r in g] for g in [*groups.values(), rows]]
            outputs = [row['numeric']['groups'][g] for g in groups] + [row['numeric']['overall']]
            for sample, stats in zip(samples, outputs):
                self.assertEqual(stats['n'], len(sample))
                self.near(stats['mean'], statistics.mean(sample))
                self.near(stats['sd'], statistics.stdev(sample))
                for field, value in zip(('q1', 'median', 'q3'), statistics.quantiles(sample, method='inclusive')):
                    self.near(stats[field], value)
            a, b, _ = samples
            diff = statistics.mean(a) - statistics.mean(b)
            self.near(row['smd'], math.sqrt(2 * diff ** 2 / (statistics.variance(a) + statistics.variance(b))), 3)
        for key in ('sex', 'ckd_stage'):
            # 等大两组完整观测时，可由 Pearson X² 还原马氏距离，不求协方差矩阵逆。
            a, b = [Counter(r[key] for r in g) for g in groups.values()]
            chi2 = sum(Fraction((a[i] - b[i]) ** 2, a[i] + b[i]) for i in a | b)
            levels = [r for r in result['rows'] if r['variable'] == key]
            self.assertEqual({r['level'] for r in levels}, set(a | b))
            for level in levels:
                k = level['level']
                self.assertEqual(level['overall'], f'{a[k] + b[k]} ({100 * (a[k] + b[k]) / 240:.1f}%)')
            self.near(levels[0]['smd'], 2 * math.sqrt(chi2 / (240 - chi2)), 3)
            self.assertTrue(all(r['smd'] is None for r in levels[1:]))

    def test_km_redistributed_censor_mass_greenwood_and_conditional_log_rank(self):
        ticks = [0, 12, 24, 36]
        results, spec = km.analyze_survival(COHORT, 'exposure', 'followup_months', 'event', ticks)
        rows = read_rows(COHORT)
        groups = [[(float(r['followup_months']), int(r['event'])) for r in rows if r['exposure'] == g]
                  for g in ('Exposed', 'Unexposed')]
        for curve, group in zip(spec['curves'], groups):
            summary = results['groups'][curve['short_label']]
            self.assertEqual(summary['events'], sum(e for _, e in group))
            self.assertIsNone(summary['median_survival'])
            mass, survival, greenwood = Fraction(1, len(group)), Fraction(1), Fraction(0)
            risk = len(group)
            points = {p['t']: p for p in curve['points']}
            self.assertEqual(set(points), {0} | {t for t, _ in group})
            for t in sorted(set(ticks) | set(points)):
                statuses = [e for time, e in group if time == t]
                d, c = statuses.count(1), statuses.count(0)
                # Efron：先扣除事件质量，再将删失质量平分给仍随访者。
                survival -= d * mass
                greenwood += Fraction(1, risk - d) - Fraction(1, risk)
                if t in ticks:
                    self.assertEqual(summary['number_at_risk'][str(t)], risk)
                    self.near(summary['survival_at_ticks'][str(t)], survival)
                if t in points:
                    p = points[t]
                    self.assertEqual((p['at_risk'], p['events'], p['censored']), (risk, d, c))
                    self.near(p['s'], survival, 6)
                    self.near(p['ci_low'], max(0, survival * (1 - Z * math.sqrt(greenwood))), 6)
                    self.near(p['ci_high'], min(1, survival * (1 + Z * math.sqrt(greenwood))), 6)
                risk -= c + d
                if risk:
                    mass += c * mass / risk
        expected = variance = Fraction(0)
        observed = sum(e for _, e in groups[0])
        for t in {time for g in groups for time, event in g if event}:
            a, b = [sum(time >= t for time, _ in g) for g in groups]
            d = sum(time == t and event for g in groups for time, event in g)
            # 枚举该时点每一种事件分配的超几何概率，不套用生产代码的闭式方差。
            probs = [Fraction(math.comb(a, j) * math.comb(b, d - j), math.comb(a + b, d)) for j in range(d + 1)]
            mu = sum(j * p for j, p in enumerate(probs))
            expected += mu
            variance += sum((j - mu) ** 2 * p for j, p in enumerate(probs))
        lr = results['log_rank_test']
        chi2 = (observed - expected) ** 2 / variance
        self.assertEqual((lr['observed_group0'], lr['df']), (13, 1))
        self.near(lr['expected_group0'], expected, 3)
        self.near(lr['chi2'], chi2)
        self.near(lr['p_value'], 2 * statistics.NormalDist().cdf(-math.sqrt(chi2)), 6)

    def test_meta_bcg_pairwise_dl_prediction_interval_strata_and_leave_one_out(self):
        result, _, _ = meta.analyze_meta(BCG, 'latitude_band')
        rows = read_rows(BCG)
        self.assertEqual(len(rows), 13)
        for band, subset in [('overall', rows)] + [(name, [r for r in rows if r['latitude_band'] == name])
                                                  for name in sorted({r['latitude_band'] for r in rows})]:
            actual = result['overall'] if band == 'overall' else result['subgroups'][band]
            rr, se, q, tau2, i2 = pairwise_dl(subset)
            self.assertEqual((actual['k'], actual['df']), (len(subset), len(subset) - 1))
            self.near(actual['pooled_rr'], rr)
            self.near(actual['q_stat'], q, 2)
            self.near(actual['tau2'], tau2)
            self.near(actual['i2_pct'], i2, 1)
            for i, sign in enumerate((-1, 1)):
                self.near(actual['ci_95'][i], rr * math.exp(sign * Z * se))
                if band == 'overall':
                    # 独立 t(11) 的 0.975 分位数，未调用待测实现的近似查表。
                    self.near(actual['prediction_interval_95'][i], rr * math.exp(sign * 2.200985160082949 * math.hypot(math.sqrt(tau2), se)), 3)
        self.assertEqual(len(result['leave_one_out']), len(rows))
        for i, omitted in enumerate(result['leave_one_out']):
            self.assertEqual(omitted['omitted_study'], rows[i]['study'])
            self.near(omitted['pooled_rr'], pairwise_dl(rows[:i] + rows[i+1:])[0])

    def test_diagnostic_score_inversion_and_stratified_delete_one_roc(self):
        result, spec, _ = diag.analyze_diagnostic(DIAGNOSTIC, 'reference_standard', 'index_score', 0.5)
        rows = read_rows(DIAGNOSTIC)
        pos, neg = [[float(r['index_score']) for r in rows if r['reference_standard'] == value] for value in ('1', '0')]
        self.assertEqual((len(pos), len(neg)), (110, 190))
        self.assertEqual(result['confusion_matrix'], {'tp': 94, 'fn': 16, 'fp': 47, 'tn': 143})
        self.near(result['lr_positive'], 94 * 190 / (47 * 110), 3)
        self.near(result['lr_negative'], 16 * 190 / (143 * 110), 3)
        for key, k, n in [('sensitivity', 94, 110), ('specificity', 143, 190), ('ppv', 94, 141), ('npv', 143, 159)]:
            self.near(result[key], k / n)
            for endpoint, target in zip(result[key + '_wilson_95ci'], (Z, -Z)):
                lo, hi = 0., 1.
                for _ in range(50):
                    p = (lo + hi) / 2
                    if (k - n * p) / math.sqrt(n * p * (1 - p)) > target:
                        lo = p
                    else:
                        hi = p
                self.near(endpoint, (lo + hi) / 2)
        auc = trapezoid_auc(pos, neg)
        self.assertEqual(auc, Fraction(36481, 41800))
        self.near(result['roc_auc'], auc)
        self.near(spec['operating_point']['fpr'], 47 / 190)
        self.near(spec['operating_point']['tpr'], 94 / 110)
        # 分层逐例删除，避免重用 DeLong 的成对比较或结构分量。
        variance = Fraction(0)
        for sample in (pos, neg):
            values = []
            for i in range(len(sample)):
                reduced = sample[:i] + sample[i+1:]
                values.append(trapezoid_auc(reduced, neg) if sample is pos else trapezoid_auc(pos, reduced))
            variance += statistics.variance(values) * Fraction((len(sample) - 1) ** 2, len(sample))
        for i, sign in enumerate((-1, 1)):
            self.near(result['roc_auc_delong_95ci'][i], auc + sign * Z * math.sqrt(variance))
        # NIST Dataplot, Proportion Confidence Interval: 8/30，双侧 95%。
        lo, hi = diag.wilson_ci(8, 30)
        self.near(lo, 0.141827)
        self.near(hi, 0.444480)


class StatisticalBoundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'synthetic.csv'

    def data(self, text):
        self.path.write_text(text, encoding='utf-8')
        return self.path

    def test_table1_excludes_missing_group_and_never_invents_sd_or_missing_stratum_percent(self):
        data = self.data('g,x,y,z\nA,3,,\nA,NA,.,\nB,4,a,\nB,6,b,\n,19,c,c\n')
        result = table1.summarize_table1(data, 'g', ['x'], ['y', 'z'])
        self.assertEqual(result['input']['excluded_missing_group_rows'], 1)
        self.assertEqual(result['input']['analyzed_rows'], 4)
        rows = {r['variable']: r for r in reversed(result['rows'])}
        with self.subTest('single observation'):
            self.assertIsNone(rows['x']['numeric']['groups']['A']['sd'])
            self.assertIn('± NA', rows['x']['groups']['A'])
            self.assertEqual(rows['x']['numeric']['groups']['B']['sd'], 1.4142)
        with self.subTest('no categorical denominator in A'):
            self.assertIsNone(rows['y']['smd'])
            self.assertEqual(rows['y']['groups'], {'A': 'NA', 'B': '1 (50.0%)'})
        with self.subTest('all missing category'):
            self.assertIn('z', rows)
            self.assertEqual((rows['z']['missing_total'], rows['z']['overall']), (4, 'NA'))

    def test_table1_zero_pooled_variance_does_not_imply_balance(self):
        data = self.data('g,x,y,z\nA,1,a,I\nA,1,a,II\nB,2,b,III\nB,2,b,IV\n')
        rows = table1.summarize_table1(data, 'g', ['x'], ['y', 'z'])['rows']
        for r in rows:
            with self.subTest(r['variable'], level=r['level']):
                self.assertIsNone(r['smd'])

    def test_km_last_lone_event_counts_in_observed_and_expected_but_not_variance(self):
        a = [(1, 1), (1, 0), (3, 1), (4, 1)]
        b = [(1, 1), (2, 0), (3, 0), (3, 0)]
        result = km.log_rank_two_group(a, b)
        self.assertEqual(result, {'observed_group0': 3, 'expected_group0': 2.5, 'chi2': 0.3684, 'df': 1, 'p_value': 0.543866})
        self.assertIsNone(km.log_rank_two_group([(1, 0)], [(2, 0)]))
        self.assertEqual([p['s'] for p in km.km_curve(a)], [1, 0.75, 0.375, 0])

    def test_km_ticks_before_event_outside_followup_and_single_rounding(self):
        data = self.data('g,t,e\nA,1.00004,1\nA,2,0\n')
        result, _ = km.analyze_survival(data, 'g', 't', 'e', [1, 1.00004, 2, 3])
        with self.subTest('observed followup'):
            self.assertEqual(result['groups']['A']['survival_at_ticks'], {'1': 1, '1.00004': 0.5, '2': 0.5, '3': None})
            self.assertEqual(result['groups']['A']['median_survival'], 1.00004)
        data = self.data('g,t,e\n' + 'A,1,1\n' * 37 + 'A,2,0\n' * 72)
        result, _ = km.analyze_survival(data, 'g', 't', 'e', [1])
        self.assertEqual(result['groups']['A']['survival_at_ticks']['1'], round(72 / 109, 4))

    def test_event_and_reference_must_be_binary_without_truncation(self):
        for invalid in ('0.2', '1.8', '-0.2', 'inf', '1e-400', '1.00000000000000001', 'sNaN', '',
                        '1_', '_1', '0__0', '1._0', '1e_0'):
            path = self.data(f'g,t,e,s\nA,1,1.0,.9\nA,2,1,.5\nA,3,0,.5\nA,4,0.0_0,.2\nA,1,{invalid},.6\n')
            with self.subTest(event=invalid):
                result, _ = km.analyze_survival(path, 'g', 't', 'e', [1])
                group = result['groups']['A']
                self.assertEqual((result['input']['excluded_invalid_rows'], group['n'], group['events']), (1, 4, 2))
            with self.subTest(reference=invalid):
                result, _, _ = diag.analyze_diagnostic(path, 'e', 's', .5)
                self.assertEqual((result['input']['excluded_invalid_rows'], result['input']['n']), (1, 4))
                self.assertEqual(result['confusion_matrix'], {'tp': 2, 'fn': 0, 'fp': 1, 'tn': 1})
                self.assertEqual(result['roc_auc'], .875)

    def test_nonfinite_threshold_or_invalid_ticks_cannot_create_estimates(self):
        data = self.data('g,t,e\nA,1,1\nA,2,1\nA,3,0\nA,4,0\n')
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(threshold=value), self.assertRaises(ValueError):
                diag.analyze_diagnostic(data, 'e', 't', value)
        for tick in (-1, math.nan, math.inf):
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                km.analyze_survival(data, 'g', 't', 'e', [tick])

    def test_meta_impossible_counts_and_double_zero_need_a_plan_not_a_correction(self):
        for counts in ('-1,10,3,7', '5,-1,1,9', '0,0,2,8', '2,8,0,0', '0,10,0,20', '5,0,10,0', '1,1,1'):
            with self.subTest(counts), self.assertRaises(ValueError):
                meta.analyze_meta(self.data(f'study,tpos,tneg,cpos,cneg\nS,{counts}\n'))
        data = self.data('study,tpos,tneg,cpos,cneg\nS1,0,10,2,8\nS2,1,9,2,8\n')
        result, _, _ = meta.analyze_meta(data)
        self.assertEqual([r['continuity_corrected'] for r in result['studies']], [True, False])
        self.assertEqual([r['rr'] for r in result['studies']], [.2, .5])
        self.assertIsNone(result['overall']['prediction_interval_95'])

    def test_meta_one_study_does_not_show_zero_heterogeneity(self):
        data = self.data('study,tpos,tneg,cpos,cneg\nS,1,9,2,8\n')
        result, forest, table = meta.analyze_meta(data)
        self.assertEqual(result['overall']['pooled_rr'], .5)
        self.assertEqual(len(forest['items']), 1)
        self.assertNotIn('Pooled', table)
        self.assertIsNone(result['overall']['tau2'])
        self.assertIsNone(result['overall']['i2_pct'])
        self.assertNotIn('0.0%', forest['footnote'])

    def test_no_predicted_positive_or_negative_is_not_zero_predictive_value(self):
        data = self.data('y,s\n1,.9\n1,.5\n0,.5\n0,.2\n')
        for threshold, undefined, defined in [(1, 'ppv', 'npv'), (0, 'npv', 'ppv')]:
            with self.subTest(threshold):
                result, _, table = diag.analyze_diagnostic(data, 'y', 's', threshold)
                self.assertIsNone(result[undefined])
                self.assertIsNone(result[undefined + '_wilson_95ci'])
                self.assertIn(f'| {undefined.upper()} | NA |', table)
                self.assertEqual(result[defined], .5)
        with self.assertRaises(ValueError):
            diag.analyze_diagnostic(self.data('y,s\n1,.5\n0,.2\n0,.4\n'), 'y', 's')

    def test_diagnostic_threshold_label_preserves_cutoff_precision(self):
        data = self.data('y,s\n1,.9\n1,.5\n0,.5\n0,.2\n')
        result, spec, table = diag.analyze_diagnostic(data, 'y', 's', .501)
        self.assertEqual(result['confusion_matrix'], {'tp': 1, 'fn': 1, 'fp': 0, 'tn': 2})
        self.assertIn('≥ 0.501', spec['operating_point']['label'])
        self.assertIn('≥ 0.501', table)


if __name__ == '__main__':
    unittest.main()
