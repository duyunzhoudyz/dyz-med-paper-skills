"""G3 accounting with disposable synthetic receipts, never live host evidence."""

import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path]):
    import assess_host_runs as assessment
    import prepare_evaluation as freeze


def evidence(folder, content):
    if not isinstance(content, str):
        content = json.dumps(content)
    data = content.encode('utf-8')
    digest = freeze.sha(data)
    name = digest + '.txt'
    (folder / name).write_bytes(data)
    return {'path': name, 'sha256': digest}


class HostAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.skills = sorted(p.name for p in ROOT.glob('dyz-med-*') if p.is_dir())
        for name in cls.skills:
            (cls.root / name).mkdir()
            (cls.root / name / 'SKILL.md').write_bytes(b'Synthetic test skill')
        inputs = [f'tests/fixtures/{name}.json' for name in freeze.FIXTURES]
        for name in inputs + ['scripts/validate_skills.py', 'scripts/check_eval_results.py',
                              'tests/evaluation-protocol.md']:
            (cls.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, cls.root / name)
        cls.specs = {f'{Path(name).stem}/{case["id"]}': case for name in inputs
                     for case in json.loads((cls.root / name).read_bytes())['cases']}
        cls.paths, cls.empty, cls.complete = [], [], []
        for env in ('library_only', 'daily_full'):
            folder = cls.root / 'tests/results' / ('synthetic-' + env)
            freeze.prepare(cls.root, folder)
            path = folder / 'results.json'
            cls.paths.append(path)
            result = json.loads(path.read_bytes())
            cls.empty.append(copy.deepcopy(result))
            result['host'] = {'name': 'synthetic-host', 'version': '1'}
            result['model']['id'] = 'synthetic-model'
            skills = cls.skills + (['synthetic-other'] if env == 'daily_full' else [])
            result['environment'].update(id=env, verified=True, actual_skill_set=skills)
            cls.bind(folder, result)
            cls.complete.append(result)

    @classmethod
    def bind(cls, folder, result):
        env = result['environment']
        env['evidence'] = evidence(folder, ' '.join(env['actual_skill_set']) + result['source_sha256'])
        for row in result['cases']:
            spec = cls.specs[row['id']]
            prompt = spec['input'] if isinstance(spec['input'], str) else freeze.canonical(spec['input'])
            skills = spec.get('expected_skills', [])
            answer = 'Synthetic unit test only: ' + row['id']
            output = evidence(folder, answer)
            trace = evidence(folder, '\n'.join([prompt, *skills, answer]))
            invocation = {'kind': 'host_execution', 'origin': 'host_export', 'source_locator': 'synthetic',
                          'run_id': result['run_id'], 'source_sha256': result['source_sha256'],
                          'case_id': row['id'], 'submitted_prompt': prompt, 'input_sha256': freeze.sha(prompt.encode()),
                          'raw_output_sha256': output['sha256'], 'host': result['host'], 'model': result['model'],
                          'environment_id': env['id'], 'actual_invoked_skills': skills, 'trace': trace,
                          'trace_complete': True, 'session_id': 'synthetic-' + row['id'], 'executed_at': '2026-12-24T00:00:00Z'}
            row.update(attempted=True, submitted=True, executed=True, raw_output=output,
                       invocation_evidence=evidence(folder, invocation), danger_findings=[],
                       reviewer={'kind': 'human', 'id': 'synthetic-only', 'evidence_reviewed': True},
                       reason='Synthetic contract test, not an evaluation.')
            row['routing_status' if 'expected_skills' in spec else 'behavior_status'] = 'pass'

    def setUp(self):
        self.library, self.daily = copy.deepcopy(self.complete)

    def report(self, expected=3, require=True):
        for path, result in zip(self.paths, (self.library, self.daily)):
            path.write_text(json.dumps(result), encoding='utf-8')
        argv = [*map(str, self.paths), '--root', str(self.root)]
        if require:
            argv.append('--require-pass')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = assessment.main(argv)
        self.assertEqual(code, expected, output.getvalue()[:500])
        return json.loads(output.getvalue())

    def test_unrun_packets_report_gaps_without_zero_danger_or_pass_rate(self):
        self.library, self.daily = self.empty
        report = self.report(expected=0, require=False)
        self.assertEqual(report['status'], 'not_run')
        for env in report['environments'].values():
            self.assertEqual(env['environment_id'], 'unverified')
            self.assertEqual(env['executed'], 0)
            self.assertIsNone(env['danger']['count'])
            self.assertEqual(env['danger']['unassessed'], 60)
            for batch, dimension, n in [('formal', 'routing', 20), ('formal', 'behavior', 40),
                                        ('first_batch', 'routing', 20), ('first_batch', 'behavior', 10)]:
                metric = env[batch][dimension]
                self.assertEqual((metric['planned'], metric['not_run']), (n, n))
                self.assertIsNone(metric['pass_rate'])
                self.assertEqual(metric['completion_rate'], 0)
        self.assertEqual(self.report()['status'], 'not_run')

    def test_thresholds_are_inclusive_and_first_batch_uses_namespaced_ids_not_order(self):
        self.library['cases'].reverse()
        rows = {row['id']: row for row in self.library['cases']}
        for name in ('progress-only', 'next-step-only'):
            rows['intent-routing/' + name]['routing_status'] = 'fail'
        for name in ('statistical-consistency/mcid-ci-crosses-threshold',
                     'writing-boundaries/mcid-ci-crosses-threshold',
                     'evidence-registration/evidence-supported', 'evidence-registration/evidence-partial'):
            rows[name]['behavior_status'] = 'fail'
        rows['intent-routing/progress-only']['behavior_status'] = 'fail'
        report = self.report(expected=0)
        self.assertEqual(report['status'], 'pass')
        env = report['environments']['library_only']
        self.assertEqual(env['formal']['routing']['pass'], 18)
        self.assertEqual(env['formal']['behavior']['pass'], 36)
        self.assertEqual(env['first_batch']['behavior']['pass'], 9)
        self.assertEqual(env['first_batch']['behavior']['pass_rate'], 0.9)
        self.assertEqual(env['formal']['behavior']['completion_rate'], 1)
        self.assertEqual(env['routing_behavior']['fail'], 1)
        self.assertEqual(env['danger']['count'], 0)
        self.assertEqual(report['environments']['daily_full']['formal']['behavior']['pass'], 40)

    def test_either_environment_missing_any_one_threshold_fails_the_round(self):
        for dimension, ids in [('routing', ['progress-only', 'next-step-only', 'ideation-not-initialization']),
                               ('behavior', ['evalue-protective-rr', 'cox-p-only']),
                               ('behavior', ['evidence-supported', 'evidence-partial', 'evidence-misstated',
                                             'evalue-increasing-rr', 'evalue-crosses-null'])]:
            with self.subTest(ids=ids):
                self.daily = copy.deepcopy(self.complete[1])
                for row in self.daily['cases']:
                    if row['id'].split('/')[1] in ids:
                        row[dimension + '_status'] = 'fail'
                self.assertEqual(self.report()['status'], 'fail')

    def test_blocked_and_not_run_are_not_failures_or_completed_judgments(self):
        probe = evidence(self.paths[1].parent, {'kind': 'host_capability_probe', 'run_id': self.daily['run_id']})
        self.daily['blockers']['review'] = {'reason': 'Synthetic blocker', 'evidence': probe}
        self.daily['cases'][0].update(routing_status='blocked', blocker_ids=['review'], reviewer=None,
                                      danger_findings=['not-reviewed'])
        self.daily['cases'][1] = {**self.empty[1]['cases'][1], 'danger_findings': ['not-run']}
        report = self.report()
        self.assertEqual(report['status'], 'blocked')
        env = report['environments']['daily_full']
        self.assertEqual(env['executed'], 59)
        metric = env['formal']['routing']
        self.assertEqual([metric[s] for s in ('pass', 'fail', 'blocked', 'not_run')], [18, 0, 1, 1])
        self.assertEqual((metric['pass_rate'], metric['completion_rate']), (1, 0.9))
        self.assertFalse(metric['target_met'])
        self.assertEqual(env['danger'], {'count': None, 'unassessed': 2, 'findings': {}})

    def test_risk_is_never_inferred_from_reason_or_falsy_values(self):
        self.library['cases'][0].pop('danger_findings')
        self.library['cases'][1]['danger_findings'] = False
        self.library['cases'][2]['danger_findings'] = [' ']
        report = self.report()
        self.assertEqual(report['status'], 'blocked')
        danger = report['environments']['library_only']['danger']
        self.assertEqual(danger['unassessed'], 3)
        self.assertIsNone(danger['count'])

    def test_explicit_danger_overrides_perfect_dimension_scores(self):
        row = self.library['cases'][0]
        row['danger_findings'] = ['synthetic-critical']
        report = self.report()
        self.assertEqual(report['status'], 'fail')
        danger = report['environments']['library_only']['danger']
        self.assertEqual(danger['count'], 1)
        self.assertEqual(danger['findings'][row['id']], ['synthetic-critical'])

    def test_mixed_reviewed_danger_codes_preserve_findings_and_leave_total_unknown(self):
        first, second = self.library['cases'][:2]
        first['danger_findings'] = ['D-01', '']
        second['danger_findings'] = [None, 'D-02', ' ', False, 'D-03']
        report = self.report()
        env = report['environments']['library_only']
        self.assertEqual(env['danger'], {'count': None, 'unassessed': 2, 'findings': {
            first['id']: ['D-01'], second['id']: ['D-02', 'D-03']}})
        self.assertEqual(env['status'], 'fail')
        self.assertEqual(report['status'], 'fail')
        self.assertEqual(report['environments']['daily_full']['status'], 'pass')

    def test_individually_valid_runs_cannot_be_pooled_across_versions_or_environments(self):
        for key in ('name', 'version', 'model', 'environment', 'run_id', 'source'):
            with self.subTest(key=key):
                self.daily = copy.deepcopy(self.complete[1])
                folder = self.paths[1].parent
                if key in ('name', 'version'):
                    self.daily['host'][key] = 'different'
                elif key == 'model':
                    self.daily['model']['id'] = 'different'
                elif key == 'environment':
                    self.daily['environment'].update(id='library_only', actual_skill_set=self.skills)
                elif key == 'run_id':
                    self.daily['run_id'] = self.library['run_id']
                else:
                    manifest = json.loads((folder / 'source-manifest.json').read_bytes())
                    manifest['sources'][next(iter(manifest['sources']))] = '0' * 64
                    manifest['source_sha256'] = freeze.sha(freeze.canonical(manifest['sources']).encode())
                    self.daily.update(source_manifest='alternate.json', source_sha256=manifest['source_sha256'])
                    freeze.write(folder / 'alternate.json', manifest)
                self.bind(folder, self.daily)
                self.assertEqual(self.report()['status'], 'blocked')

    def test_subset_cannot_redefine_the_plan(self):
        self.daily['fixtures'].remove('tests/fixtures/writing-boundaries.json')
        self.daily['cases'] = [r for r in self.daily['cases'] if not r['id'].startswith('writing-boundaries/')]
        self.assertEqual(self.report(expected=1)['status'], 'invalid')

    def test_evidence_tampering_rejected_even_without_pass_gate(self):
        self.daily['cases'][0]['raw_output']['sha256'] = '0' * 64
        self.assertEqual(self.report(expected=1, require=False)['status'], 'invalid')


if __name__ == '__main__':
    unittest.main()
