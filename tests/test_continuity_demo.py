"""合成 G5 续写与 R2 依赖回归；在当前进程中重新加载入口，不调用模型或外部工具。"""

from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'scripts/run_continuity_demo.py'


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = load(ROOT / 'dyz-med-passport/scripts/validate_passport.py')


def states(report, collection):
    return {row['id']: row['freshness'] for row in report[collection]}


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / '合成项目'

    def chain(self, sources=('summary', 'table')):
        fixture = json.loads((ROOT / 'tests/fixtures/project-state.json').read_bytes())
        raw = json.dumps(fixture['passport'])
        for name, content in fixture['files'].items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content.encode('utf-8'))
            raw = raw.replace('__SHA256__:' + name, hashlib.sha256(path.read_bytes()).hexdigest())
        document = json.loads(raw)
        # 先列下游再列上游，避免文件顺序掩盖传递失效。
        artifacts = document['artifacts']
        snapshot = {}
        for name in sources:
            data = name.encode('utf-8')
            (self.root / name).write_bytes(data)
            source = {'version': 'v1', 'sha256': hashlib.sha256(data).hexdigest()}
            snapshot[artifacts[-1]['id']] = {name: source}
            artifacts[-1]['depends_on'] = [{'artifact_id': name, **source}]
            artifacts.append({'id': name, 'path': name, **source})
        if snapshot:
            document['checks'][0]['dependency_snapshot'] = snapshot
            document['human_approvals']['local_review']['dependency_snapshot'] = snapshot
        return document

    def test_rebinding_table_does_not_renew_direct_or_transitive_review(self):
        for sources in (('table',), ('summary', 'table')):
            for change in ('version', 'sha256'):
                with self.subTest(sources=sources, change=change):
                    doc = self.chain(sources)
                    self.assertEqual(validator.exit_code(validator.Validator(self.root).run(doc)), 0)
                    parent, table = doc['artifacts'][-2:]
                    if change == 'version':
                        table['version'] = 'v2'
                    else:
                        (self.root / 'table').write_bytes(b'new table')
                        table['sha256'] = hashlib.sha256(b'new table').hexdigest()
                    parent['depends_on'][0][change] = table[change]
                    report = validator.Validator(self.root).run(doc)
                    self.assertEqual(validator.exit_code(report), 3)
                    self.assertEqual(states(report, 'checks'), {'result-check-001': 'stale'})
                    self.assertEqual(states(report, 'approvals'), {'local_review': 'stale'})

    def test_old_reviews_without_snapshots_require_recheck_only_for_derived_inputs(self):
        for sources, expected in (((), 'current'), (('table',), 'unverified'),
                                  (('summary', 'table'), 'unverified')):
            with self.subTest(sources=sources):
                doc = self.chain(sources)
                doc['checks'][0].pop('dependency_snapshot', None)
                doc['human_approvals']['local_review'].pop('dependency_snapshot', None)
                report = validator.Validator(self.root).run(doc)
                self.assertEqual(report['errors'], [])
                self.assertEqual(states(report, 'checks'), {'result-check-001': expected})
                self.assertEqual(states(report, 'approvals'), {'local_review': expected})

    def test_upstream_version_alone_expires_body_check_approval_and_closure(self):
        document = self.chain()
        self.assertEqual(validator.exit_code(validator.Validator(self.root).run(document)), 0)
        document['artifacts'][-1]['version'] = 'v2'
        report = validator.Validator(self.root).run(document)
        self.assertEqual(validator.exit_code(report), 3)
        self.assertEqual(states(report, 'artifacts'), {
            'analysis-results': 'stale', 'summary': 'stale', 'table': 'current',
        })
        self.assertEqual(states(report, 'approvals'), {'local_review': 'stale'})
        self.assertEqual(states(report, 'checks'), {'result-check-001': 'stale'})
        document['open_items'] = [{'id': 'old-issue', 'severity': 'major', 'status': 'verified_closed',
                                   'verification_check_id': 'result-check-001',
                                   'evidence': document['checks'][0]['report']}]
        report = validator.Validator(self.root).run(document)
        self.assertIn('UNVERIFIED_CLOSURE', {err['code'] for err in report['errors']})

    def test_missing_or_cyclic_dependencies_never_leave_derived_approval_current(self):
        for defect in ('FILE_UNREADABLE', 'DEPENDENCY_CYCLE', 'UNKNOWN_ARTIFACT', 'MISSING_BINDING'):
            with self.subTest(defect=defect):
                document = self.chain()
                table = document['artifacts'][-1]
                if defect == 'FILE_UNREADABLE':
                    (self.root / 'table').unlink()
                elif defect == 'DEPENDENCY_CYCLE':
                    table['depends_on'] = document['checks'][0]['inputs']
                elif defect == 'UNKNOWN_ARTIFACT':
                    document['artifacts'][1]['depends_on'][0]['artifact_id'] = 'unknown'
                else:
                    table['depends_on'] = 'not a list'
                report = validator.Validator(self.root).run(document)
                self.assertIn(defect, {err['code'] for err in report['errors']})
                self.assertEqual(states(report, 'approvals')['local_review'], 'unverified')
                self.assertEqual(states(report, 'checks')['result-check-001'], 'unverified')

    def test_suggestion_does_not_accept_arbitrary_severity(self):
        issue = {'id': 'comment', 'status': 'open', 'severity': 'suggestion'}
        doc = {'schema_version': '1.1', 'open_items': [issue]}
        self.assertEqual(validator.Validator(self.root).run(doc)['status'], 'valid')
        issue['severity'] = 'ignore'
        self.assertEqual(validator.Validator(self.root).run(doc)['status'], 'invalid')

    def cli(self, mode, *args, expected=0):
        self.assertTrue(DEMO.is_file(), '缺少可运行的五轮续写入口')
        with redirect_stdout(io.StringIO()) as output:
            code = load(DEMO).main([mode, str(self.project), *args])
        self.assertEqual(code, expected, output.getvalue())
        return json.loads(output.getvalue())

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.project.rglob('*')}

    def passport(self, number):
        return self.project / f'passport-{number}.json'

    def test_new_session_reads_checkpoint_without_writes_and_resumes_once(self):
        self.cli('--output', '--pause')
        before = self.snapshot()
        progress = self.cli('--progress')
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(progress['round'], 3)
        self.assertEqual(states(progress, 'artifacts')['discussion'], 'stale')
        self.assertEqual(states(progress, 'checks')['design-check'], 'current')
        self.assertEqual(states(progress, 'approvals')['synthetic-discussion'], 'stale')
        self.assertEqual(self.cli('--resume')['round'], 5)
        after = self.snapshot()
        self.assertEqual({p: after[p] for p in before}, before)
        self.cli('--output', expected=1)
        self.cli('--resume', expected=1)
        self.assertEqual(self.snapshot(), after)

    def test_round_three_dependency_edit_cannot_restore_discussion_review(self):
        changed = self.cli('--output', '--pause')
        before = validator.validate(self.passport(2))
        self.assertEqual(states(before, 'checks')['discussion-check'], 'current')
        self.assertEqual(states(before, 'approvals')['synthetic-discussion'], 'current')
        self.assertEqual(states(changed, 'checks')['discussion-check'], 'stale')
        self.assertEqual(states(changed, 'approvals')['synthetic-discussion'], 'stale')
        doc = validator.load_document(self.passport(3))
        artifacts = {row['id']: row for row in doc['artifacts']}
        binding = next(row for row in artifacts['results']['depends_on'] if row['artifact_id'] == 'table')
        table = artifacts['table']
        binding.update(version=table['version'], sha256=table['sha256'])
        rebound = validator.Validator(self.project).run(doc)
        self.assertEqual(rebound['errors'], [])
        self.assertEqual(states(rebound, 'checks'), {
            'design-check': 'current', 'results-check': 'stale', 'discussion-check': 'stale',
        })
        self.assertEqual(states(rebound, 'approvals'), {'synthetic-discussion': 'stale'})

    def test_progress_recomputes_bindings_and_resume_refuses_changed_checkpoint(self):
        self.cli('--output', '--pause')
        doc = validator.load_document(self.passport(3))
        table = next(row for row in doc['artifacts'] if row['id'] == 'table')
        (self.project / table['path']).write_bytes(b'unregistered change')
        before = self.snapshot()
        report = self.cli('--progress', expected=1)
        self.assertIn('HASH_MISMATCH', {err['code'] for err in report['errors']})
        self.assertEqual(states(report, 'artifacts')['table'], 'stale')
        self.cli('--resume', expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_rebound_foreign_table_cannot_become_synthetic_input(self):
        self.cli('--output', '--pause')
        path = self.passport(3)
        doc = validator.load_document(path)
        table = next(row for row in doc['artifacts'] if row['id'] == 'table')
        other = b'group,events_30d,total\nX,7,100\nY,8,100\n'
        (self.project / table['path']).write_bytes(other)
        table['sha256'] = hashlib.sha256(other).hexdigest()
        path.write_text(json.dumps(doc), encoding='utf-8')
        self.assertEqual(validator.validate(path)['status'], 'valid')
        before = self.snapshot()
        self.cli('--resume', expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_five_rounds_keep_source_versions_and_unrelated_checks(self):
        result = self.cli('--output')
        self.assertEqual(result['round'], 5)
        self.assertTrue(result['synthetic'])
        self.assertEqual(result['human_review'], 'not_run')
        history = []
        for number in range(1, 6):
            path = self.passport(number)
            doc = validator.load_document(path)
            self.assertEqual(doc['history'][:-1], history)
            self.assertEqual(len(doc['history']), number)
            history = doc['history']
            report = validator.validate(path)
            self.assertEqual(report['errors'], [])
            self.assertEqual(states(report, 'checks')['design-check'], 'current')
            for approval in doc['human_approvals'].values():
                self.assertTrue(approval['synthetic'])
                self.assertIn('synthetic', approval['source']['actor_id'])
            if number == 2:
                self.assertEqual(states(report, 'approvals')['synthetic-discussion'], 'current')
                self.assertEqual(states(report, 'checks')['discussion-check'], 'current')
            if number >= 3:
                for name in ('results-check', 'discussion-check'):
                    self.assertEqual(states(report, 'checks')[name], 'stale')
                self.assertEqual(states(report, 'approvals')['synthetic-discussion'], 'stale')
            if number >= 4:
                self.assertEqual(states(report, 'checks')['translation-check'], 'current')
        artifacts = {row['id']: self.project / row['path'] for row in doc['artifacts']}
        self.assertIn('12/100', artifacts['results'].read_text(encoding='utf-8'))
        self.assertIn('10/100', artifacts['abstract-en'].read_text(encoding='utf-8'))
        self.assertNotIn('12/100', artifacts['abstract-en'].read_text(encoding='utf-8'))
        self.assertEqual(states(result, 'artifacts')['results'], 'stale')
        self.assertEqual(states(result, 'artifacts')['discussion'], 'current')
        previous = history[2]['replaced'][0]
        self.assertEqual((previous['id'], previous['version']), ('table', 'v1'))
        self.assertEqual(hashlib.sha256((self.project / previous['path']).read_bytes()).hexdigest(),
                         previous['sha256'])

    def test_reply_only_cannot_close_even_when_report_binding_is_current(self):
        result = self.cli('--output')
        doc = validator.load_document(self.passport(5))
        artifacts = {row['id']: self.project / row['path'] for row in doc['artifacts']}
        responses = json.loads(artifacts['responses'].read_bytes())['responses']
        self.assertEqual(len(responses), 2)
        self.assertTrue(all(row['response'] for row in responses))
        quote = responses[0]['change_locator'].removeprefix('quote:')
        self.assertEqual(artifacts['discussion'].read_text(encoding='utf-8').count(quote), 1)
        self.assertFalse(responses[1].get('change_locator'))
        self.assertEqual({row['id']: row['status'] for row in doc['open_items']}, {
            responses[0]['id']: 'awaiting_verification', responses[1]['id']: 'open',
        })
        check = next(row for row in doc['checks'] if row['id'] == 'mentor-check')
        report = json.loads((self.project / check['report']['path']).read_bytes())
        self.assertEqual((report['responded_count'], report['implemented_count']), (2, 1))
        self.assertEqual([conflict['id'] for conflict in report['conflicts']], [responses[1]['id']])
        self.assertEqual(states(result, 'checks')['mentor-check'], 'current')
        self.assertEqual(check['domain_result']['value'], 'conflicts_found')
        artifacts['discussion'].write_bytes(b'changed manuscript')
        changed = self.cli('--progress', expected=1)
        self.assertEqual(states(changed, 'checks')['mentor-check'], 'stale')
        self.assertEqual(states(changed, 'checks')['translation-check'], 'current')


if __name__ == '__main__':
    unittest.main()
