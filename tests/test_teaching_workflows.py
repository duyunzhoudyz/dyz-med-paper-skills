"""Exercise regenerated research examples rather than the checked-in snapshot."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('teaching_demos', ROOT / 'scripts/build_demos.py')
demos = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demos)


class TeachingWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        with contextlib.redirect_stdout(io.StringIO()):
            if demos.main(['--out-dir', str(cls.root)]) != 0:
                raise RuntimeError('example generation failed')
        cls.studies = sorted(p for p in cls.root.iterdir() if p.is_dir())

    def test_subgroups_do_not_imply_explained_heterogeneity(self):
        study = self.studies[1]
        draft = (study / 'manuscript/results.md').read_text(encoding='utf-8')
        self.assertNotIn('explained a substantial share', draft)
        matrix = json.loads((study / 'results/rob2-spec.json').read_bytes())
        self.assertEqual(len(matrix['studies']), 13)
        for row in matrix['studies']:
            self.assertEqual(set(row['judgments'].values()), {'no_information'})

    def test_review_exercise_keeps_synthetic_flow_separate_from_published_counts(self):
        study = self.studies[1]
        exercise = study / 'review-exercise'
        self.assertTrue((exercise / 'protocol.md').is_file())
        flow = json.loads((exercise / 'screening.json').read_bytes())
        self.assertEqual(flow['data_origin'], 'synthetic_only')
        counted = demos.prisma_counter.compute(flow, 'exercise-screening')
        self.assertEqual(counted['status'], 'reconciled')
        self.assertEqual(counted['counts']['included.reports']['count'], 4)
        self.assertEqual(counted['counts']['included.studies']['count'], 3)
        self.assertEqual(counted['counts']['database_register.reports_not_retrieved']['count'], 1)
        self.assertEqual(counted['counts']['database_register.reports_excluded']['count'], 1)
        recomputed, _, _ = demos.meta_mod.analyze_meta(exercise / 'extraction.csv')
        self.assertEqual(recomputed['overall']['k'], 3)
        self.assertEqual({r['study'] for r in recomputed['studies']}, set(counted['counts']['included.studies']['member_ids']))
        self.assertEqual(recomputed['overall'], json.loads((exercise / 'synthesis.json').read_bytes())['overall'])
        self.assertEqual(json.loads((study / 'results/meta-analysis-results.json').read_bytes())['overall']['k'], 13)

    def test_diagnostic_teaching_uses_actual_threshold_and_reference_denominators(self):
        folder = self.studies[2]
        sheet = folder / 'qc/threshold-exercise.md'
        self.assertTrue(sheet.is_file())
        text = sheet.read_text(encoding='utf-8')
        for value in ('≥ 0.50', '94/110', '143/190', '16/110', '47/190', '94/141'):
            self.assertIn(value, text)

    def test_snapshot_reports_do_not_imply_full_coverage(self):
        data = json.loads((self.root / 'summary.json').read_bytes())
        self.assertEqual(len(data['demos']), 3)
        for item, study in zip(data['demos'], self.studies):
            with self.subTest(study=study.name):
                summary = json.loads(next((study / 'qc').glob('*-audit-summary.json')).read_bytes())
                self.assertEqual(item['reporting']['scope'], 'selected_items')
                self.assertEqual(item['reporting']['human_review'], 'not_run')
                self.assertGreater(item['reporting']['out_of_scope_items'], 0)
                self.assertEqual(item['reporting']['covered'], summary['counts']['COVERED'])
                self.assertLessEqual(item['reporting']['located_items'], item['reporting']['covered'])
                self.assertNotIn('`valid`', (study / 'README.md').read_text(encoding='utf-8'))

    def test_teaching_packages_bind_results_and_have_no_fabricated_review(self):
        for study in self.studies:
            with self.subTest(study=study.name):
                path = study / 'manuscript/teaching-draft.md'
                self.assertTrue(path.is_file())
                text = path.read_text(encoding='utf-8')
                for section in ('Abstract', 'Introduction', 'Methods', 'Results', 'Discussion', '摘要'):
                    self.assertIn('## ' + section, text)
                report = json.loads((study / 'qc/teaching-evidence.json').read_bytes())
                self.assertEqual(report['scientific_acceptance'], 'not_assessed')
                self.assertEqual(report['status'], 'consistent', report['issues'])
                self.assertGreaterEqual(report['coverage']['observed'], 3)
                self.assertIn(demos.sha_file(path), [r['sha256'] for r in report['inputs']])
                with zipfile.ZipFile(study / 'delivery/teaching-review.docx') as archive:
                    doc = archive.read('word/document.xml').decode()
                    self.assertIn('Discussion', doc)
                    self.assertNotIn('[claim:', doc)
                self.assertTrue((study / 'qc/mentor-review.md').is_file())

    def test_statistical_claims_do_not_certify_abstract_interpretation(self):
        for folder in self.studies:
            text = (folder / 'manuscript/teaching-draft.md').read_text(encoding='utf-8')
            claims = [block for block in text.split('\n\n') if '[claim:' in block]
            self.assertEqual(len(claims), 3)
            self.assertFalse(any(any(term in block for term in ('结论：', 'cannot establish', 'need not apply', 'remains unknown')) for block in claims))
            self.assertIn('结论：', text)
            self.assertIn('not_assessed', json.loads((folder / 'qc/teaching-evidence.json').read_bytes()).values())

    def test_read_only_cohort_report_and_separate_author_revision(self):
        folder = self.studies[0]
        request = folder / 'qc/first-look.json'
        self.assertTrue(request.exists())
        record = json.loads(request.read_bytes())
        self.assertEqual(record['manuscript']['sha256'], demos.sha_file(folder / 'manuscript/results-v1.md'))
        snapshot = {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        report = demos.diagnose.summarize(folder, record)
        self.assertEqual(report['priority'][0]['severity'], 'critical')
        self.assertFalse(any(item['flags'] for item in report['findings']))
        self.assertEqual(report['verified_closed'], 0)
        self.assertIn('which proves exposure prevented events', (folder / 'qc/first-look.md').read_text(encoding='utf-8'))
        self.assertNotIn('## 请改', (folder / 'qc/first-look.md').read_text(encoding='utf-8'))
        self.assertIn('groups.Exposed', (folder / 'qc/mentor-review.md').read_text(encoding='utf-8'))
        self.assertEqual(snapshot, {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()})

    def test_numeric_bindings_across_all_three_views(self):
        folder = self.studies[0]
        path = folder / 'qc/result-check.json'
        self.assertTrue(path.is_file())
        result = json.loads(path.read_bytes())
        self.assertEqual(result['conclusion'], 'consistent')
        self.assertEqual({row['locator']['location'] for row in result['reported_items']}, {'摘要', 'Abstract', 'Results'})
        self.assertEqual(len(result['reported_items']), 6)
        manifest = folder / 'qc/result-artifacts.json'
        data = json.loads(manifest.read_bytes())
        for artifact in data['artifacts']:
            self.assertEqual(demos.sha_file(folder / artifact['path']), artifact['sha256'])

    def test_clinical_numbers_do_not_drift_when_regenerating_drafts(self):
        cohort, meta, diag = self.studies
        for folder, values in ((cohort, ('88.7%', '68.2%')), (meta, ('0.49', '92.1%')),
                               (diag, ('85.5%', '75.3%', '0.873'))):
            path = folder / 'manuscript/teaching-draft.md'
            self.assertTrue(path.exists(), folder.name)
            text = path.read_text(encoding='utf-8')
            for expected in values:
                self.assertIn(expected, text)
        self.assertNotIn('we searched', (meta / 'manuscript/teaching-draft.md').read_text(encoding='utf-8').lower())
