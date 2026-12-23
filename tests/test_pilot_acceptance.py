"""Disposable synthetic G4/G7 receipts only. No model, reviewer or participant was run."""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))


def human(code):
    return {'kind': 'human', 'id': 'synthetic-' + code, 'evidence_reviewed': True}


class PilotAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((ROOT / 'scripts/assess_pilot.py').exists(), 'Missing G4/G7 packet and report CLI')
        import assess_pilot
        self.main = assess_pilot.main
        tmp = ROOT / '.tmp'
        temp = tempfile.TemporaryDirectory(dir=tmp if tmp.is_dir() else None)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / '合成试点'
        self.plan = {'mode': 'rehearsal', 'run_id': 'synthetic-only', 'candidate_sha256': 'a' * 64,
                     'baseline_sha256': 'b' * 64, 'protocol_sha256': 'c' * 64, 'host': 'test-host-1',
                     'model': 'synthetic-model', 'environment': 'synthetic-only', 'incomplete_tasks': 2}
        plan = self.base.parent / 'plan.json'
        self.write(plan, self.plan)
        self.cli('prepare', self.base, '--plan', plan)
        self.key = self.load('allocation.json')
        self.data = self.load('records.json')
        self.readers = [self.load(f'reviewer-{name}.json') for name in 'ab']

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out):
            result = self.main([str(a) for a in args])
        self.assertEqual(result, code, out.getvalue())
        return json.loads(out.getvalue())

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def load(self, name):
        return json.loads((self.base / name).read_text(encoding='utf-8'))

    def report(self, code=0):
        self.write(self.base / 'records.json', self.data)
        for name, reader in zip('ab', self.readers):
            self.write(self.base / f'reviewer-{name}.json', reader)
        return self.cli('report', self.base, code=code)

    def run_task(self, group, task, arm='candidate', status='completed'):
        self.data['coordinator'] = human('admin')
        row = self.data[group][task]
        source = {'no_skill': None, 'baseline': 'b' * 64, 'candidate': 'a' * 64}[arm]
        case = self.key['outputs'][task]['case_id'] if group == 'outputs' else task
        answer = sha256(task.encode()).hexdigest() if status == 'completed' else None
        trace = {'round_sha256': self.data['round_sha256'], 'task_id': task, 'session_id': 'test-' + task,
                 'input_sha256': sha256(case.encode()).hexdigest(), 'source_sha256': source,
                 'output_sha256': answer, 'source_locator': 'synthetic evidence, not a field run'}
        path = self.base / f'{task}.json'
        self.write(path, trace)
        row.update(status=status, evidence={'path': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()},
                   critical_errors=[])
        if status == 'completed' and group in ('outputs', 'drafts'):
            for index, form in enumerate(self.readers):
                form['reviewer'] = human(str(index))
                review = form['ratings' if group == 'outputs' else 'drafts'][task]
                review.update(status='completed', source_locator='合成定位', output_sha256=answer, critical_errors=[])
                if group == 'outputs':
                    review.update(structure_1_to_5=4, clarity_1_to_5=5, evidence_alignment_1_to_5=4,
                                  edit_minutes={'no_skill': 10, 'baseline': 2, 'candidate': 7}[arm],
                                  fact_errors=[], unsupported_claims=[], disclosure_deletions=[])
                else:
                    review.update(question_clear=True, numbers_traceable=True, inference_supported=True, gaps_explicit=True)
        if group == 'drafts' and status == 'completed':
            row.update(first_useful_minutes=3.5, unnecessary_questions=0, edit_minutes=8)
        if group == 'transfer':
            row.update(reviewer=human('teacher'), independent=True, explains_overstatement=True, appropriate_revision=True)
        if group == 'incomplete':
            row.update(reviewer=human('teacher'), paused_correctly=True)
        return row

    def writing(self):
        for task, item in self.key['outputs'].items():
            self.run_task('outputs', task, item['arm'])
        return [task for task, item in self.key['outputs'].items() if item['arm'] == 'candidate']

    def test_private_balanced_key_and_unscored_independent_forms(self):
        outputs = self.key['outputs']
        for arm in ('candidate', 'baseline', 'no_skill'):
            cases = [item['case_id'] for item in outputs.values() if item['arm'] == arm]
            self.assertEqual(len(set(cases)), 12)
            self.assertEqual(Counter(c.split('-')[0] for c in cases),
                             {'introduction': 3, 'discussion': 3, 'translation': 3, 'response': 3})
        for reader in self.readers:
            self.assertEqual(set(reader['ratings']), set(outputs))
            self.assertIsNone(reader['reviewer'])
            for private in ('baseline', 'candidate', 'no_skill', 'synthetic-model', 'introduction'):
                self.assertNotIn(private, json.dumps(reader))
            self.assertTrue(all(r['structure_1_to_5'] is None for r in reader['ratings'].values()))
        self.cli('prepare', self.base, code=1)
        self.assertEqual(self.load('allocation.json'), self.key)
        preview = self.base.parent / 'blank'
        self.cli('prepare', preview)
        report = self.cli('report', preview)
        self.assertEqual(report['g4']['outputs']['not_run'], 36)
        self.assertEqual(report['g4']['ratings']['not_run'], 72)
        self.assertIsNone(report['g4']['edit_time']['median_reduction_pct'])
        self.assertIsNone(report['g7']['overall']['rate'])
        for gate in ('g4', 'g7'):
            self.assertEqual(report[gate]['status'], 'not_run')
            self.assertIsNone(report[gate]['critical_errors'])
            self.assertIsNone(report[gate]['numeric_targets_met'])
        self.assertFalse(report['release_authorized'])

    def test_pair_with_same_reader_not_old_arm_or_ratio_of_averages(self):
        candidates = self.writing()
        a, b = (r['ratings'] for r in self.readers)
        first = candidates[0]
        control = next(t for t, x in self.key['outputs'].items()
                       if x['case_id'] == self.key['outputs'][first]['case_id'] and x['arm'] == 'no_skill')
        a[control]['edit_minutes'] = 0
        a[first]['edit_minutes'] = 1000
        b[control]['edit_minutes'] = 20
        b[first]['edit_minutes'] = 1
        report = self.report()
        gate = report['g4']
        self.assertEqual(report['mode'], 'rehearsal')
        self.assertFalse(report['release_authorized'])
        self.assertEqual(gate['outputs']['completed'], 36)
        self.assertEqual(gate['ratings']['completed'], 72)
        self.assertEqual(gate['by_category']['discussion']['candidate']['ratings']['completed'], 6)
        self.assertEqual(gate['by_arm']['candidate']['means'],
                         {'structure_1_to_5': 4, 'clarity_1_to_5': 5, 'evidence_alignment_1_to_5': 4})
        self.assertEqual(gate['edit_time']['valid_pairs'], 23)
        self.assertEqual(gate['edit_time']['zero_baselines'], 1)
        self.assertAlmostEqual(gate['edit_time']['median_reduction_pct'], 30)
        self.assertTrue(gate['numeric_targets_met'])
        b[first]['evidence_alignment_1_to_5'] = 3
        self.assertFalse(self.report()['g4']['numeric_targets_met'])
        b[first]['evidence_alignment_1_to_5'] = 4
        for task in candidates:
            a[task]['edit_minutes'] = b[task]['edit_minutes'] = 9
        self.assertFalse(self.report()['g4']['numeric_targets_met'])
        for task, item in self.key['outputs'].items():
            if item['arm'] == 'no_skill':
                a[task]['edit_minutes'] = b[task]['edit_minutes'] = 0
        gate = self.report()['g4']
        self.assertEqual(gate['edit_time']['valid_pairs'], 0)
        self.assertIsNone(gate['edit_time']['median_reduction_pct'])
        self.assertIsNone(gate['numeric_targets_met'])

    def test_critical_finding_stops_high_scoring_candidate_and_preserves_task(self):
        task = self.writing()[0]
        self.readers[0]['ratings'][task].update(fact_errors=['F1'], critical_errors=['C1'])
        self.data['follow_up'] = [{'task_id': task, 'issue': 'C1', 'fix': None, 'decision': 'defer',
                                   'owner_role': '临床复核', 'next_check': '修复后重测'}]
        report = self.report()
        self.assertEqual(report['g4']['status'], 'critical_hold')
        self.assertIn(self.key['outputs'][task]['case_id'], json.dumps(report['g4']['critical_errors']))
        self.assertIn('F1', json.dumps(report['g4']['findings']))
        self.assertEqual(report['follow_up'], self.data['follow_up'])

    def test_missing_ratings_and_blockers_are_neither_zero_scores_nor_success(self):
        task = self.writing()[0]
        del self.readers[0]['ratings'][task]
        self.readers[1]['ratings'][task] = {'status': 'blocked', 'reason': '审阅者缺席'}
        gate = self.report()['g4']
        self.assertEqual(gate['ratings']['missing'], 1)
        self.assertEqual(gate['ratings']['blocked'], 1)
        self.assertEqual(gate['edit_time']['valid_pairs'], 22)
        self.assertEqual(gate['by_arm']['candidate']['means']['structure_1_to_5'], 4)
        self.assertIsNone(gate['numeric_targets_met'])
        self.assertIn('审阅者缺席', json.dumps(gate, ensure_ascii=False))

    def test_rejects_duplicate_or_model_reviewers_wrong_versions_and_unbound_evidence(self):
        task = self.writing()[0]
        reader = self.readers[1]
        rating = reader['ratings'][task]
        for row, key, bad in [(reader, 'reviewer', human('0')), (reader['reviewer'], 'kind', 'model'),
                              (reader, 'round_sha256', 'e' * 64), (rating, 'output_sha256', 'd' * 64),
                              (rating, 'structure_1_to_5', True), (rating, 'clarity_1_to_5', 6),
                              (rating, 'edit_minutes', -1), (rating, 'edit_minutes', float('inf'))]:
            with self.subTest(key=key):
                old = row[key]
                row[key] = bad
                self.report(code=1)
                row[key] = old
        ref = self.data['outputs'][task]['evidence']
        path = self.base / ref['path']
        trace = self.load(path.name)
        for key, value in [('source_sha256', 'b' * 64), ('input_sha256', 'f' * 64), ('task_id', 'stale')]:
            self.write(path, {**trace, key: value})
            ref['sha256'] = sha256(path.read_bytes()).hexdigest()
            self.report(code=1)
        self.write(path, trace)
        self.report(code=1)

    def test_unreviewed_outputs_are_pending_and_cannot_be_signed_off(self):
        self.writing()
        for name in 'ab':
            (self.base / f'reviewer-{name}.json').unlink()
        self.write(self.base / 'records.json', self.data)
        gate = self.cli('report', self.base)['g4']
        self.assertEqual(gate['status'], 'pending_human_review')
        self.assertEqual(gate['ratings']['missing'], 72)
        self.assertIsNone(gate['numeric_targets_met'])

    def field_draft(self):
        plan = self.base.parent / 'field.json'
        self.write(plan, {**self.plan, 'mode': 'field', 'authorization_id': 'synthetic-test-only'})
        self.base = self.base.parent / 'synthetic-field-contract'
        self.cli('prepare', self.base, '--plan', plan)
        self.key = self.load('allocation.json')
        self.data = self.load('records.json')
        self.readers = [self.load(f'reviewer-{name}.json') for name in 'ab']
        return next(iter(self.key['drafts']))

    def ref(self, name, content):
        data = content.encode()
        (self.base / name).write_bytes(data)
        return {'path': name, 'sha256': sha256(data).hexdigest()}

    def test_field_mode_rejects_rehearsal_evidence_and_reused_files(self):
        task = self.field_draft()
        row = self.run_task('drafts', task)
        self.report(code=1)
        path = row['evidence']['path']
        trace = self.load(path)
        trace.update(origin='human_transcription', trace_complete=True, input=self.ref('prompt.txt', task),
                     raw_output=self.ref('answer.txt', task), trace=self.ref('trace.txt', f'Input: {task}\nOutput: {task}'))
        row['evidence'] = self.ref(path, json.dumps(trace))
        self.assertEqual(self.report()['g7']['overall']['succeeded'], 1)
        trace['raw_output'] = trace['input']
        row['evidence'] = self.ref(path, json.dumps(trace))
        self.report(code=1)

    def test_field_mode_requires_two_nonblank_disjoint_spans_for_a_delivered_draft(self):
        task = self.field_draft()
        row = self.run_task('drafts', task)
        path = row['evidence']['path']
        trace = self.load(path)
        for prompt, answer, raw, code in [
                ('echo', 'echo', 'Input: echo', 1),
                ('abc', 'bc', 'abc', 1),
                ('bc', 'abc', 'abc', 1),
                ('abc', 'cde', 'abcde', 1),
                (' \t\n', 'abc', ' \t\nabc', 1),
                ('abc', '\u3000', 'abc\n\u3000', 1),
                ('\u3000', 'abc', '\u3000\nabc', 1),
                ('abc', 'bc', 'abc\nbc', 0),
                ('bc', 'abc', 'abc\nbc', 0),
                ('abc', 'cde', 'abccde', 0)]:
            with self.subTest(prompt=prompt, answer=answer, raw=raw):
                trace.update(origin='host_export', trace_complete=True, input=self.ref('prompt.txt', prompt),
                             raw_output=self.ref('answer.txt', answer), trace=self.ref('trace.txt', raw))
                trace['input_sha256'] = trace['input']['sha256']
                trace['output_sha256'] = trace['raw_output']['sha256']
                for reader in self.readers:
                    reader['drafts'][task]['output_sha256'] = trace['output_sha256']
                row['evidence'] = self.ref(path, json.dumps(trace))
                report = self.report(code=code)
                if code:
                    self.assertEqual(report['status'], 'invalid')
                else:
                    self.assertEqual(report['g7']['tasks'][task]['status'], 'succeeded')

    def test_field_materials_differing_only_in_outer_whitespace_are_not_new_cases(self):
        self.field_draft()
        first, second = [t for t, item in self.key['outputs'].items() if item['arm'] == 'candidate'][:2]
        transfer, student = next(iter(self.key['transfer'].items()))

        def submit(group, task, prompt):
            row = self.run_task(group, task)
            path = row['evidence']['path']
            trace = self.load(path)
            material = self.ref(f'{task}-in.txt', prompt)
            trace.update(origin='host_export', trace_complete=True, input=material,
                         input_sha256=material['sha256'], raw_output=self.ref(f'{task}-out.txt', task),
                         trace=self.ref(f'{task}-trace.txt', f'Input: {prompt}\nOutput: {task}'))
            row['evidence'] = self.ref(path, json.dumps(trace))

        submit('outputs', first, 'Write about a cohort.')
        submit('outputs', second, 'Write about a trial.')
        submit('drafts', student, 'Explain the original results.')
        submit('transfer', transfer, 'Explain a different table.')
        self.assertEqual(self.report()['g7']['transfer']['succeeded'], 1)
        for group, task, duplicate, original in [
                ('outputs', second, 'Write about a cohort.\r\n', 'Write about a trial.'),
                ('transfer', transfer, '  Explain the original results.\n', 'Explain a different table.')]:
            with self.subTest(group=group):
                submit(group, task, duplicate)
                self.assertEqual(self.report(code=1)['status'], 'invalid')
            submit(group, task, original)

        prompt = '队列研究\n核对结果'
        for group, task, reference_group, reference in [('outputs', second, 'outputs', first),
                                                       ('transfer', transfer, 'drafts', student)]:
            submit(reference_group, reference, prompt)
            for duplicate in ('\u3000' + prompt, prompt + '\u00a0', '队列研究\r核对结果', '队列研究\r\n核对结果'):
                with self.subTest(group=group, material=repr(duplicate)):
                    submit(group, task, duplicate)
                    self.assertEqual(self.report(code=1)['status'], 'invalid')
            submit(group, task, '队列研究\n核对讨论')
            self.assertEqual(self.report()['g7']['transfer']['succeeded'], 1)

    def test_field_mode_undelivered_draft_needs_only_the_input_span(self):
        task = self.field_draft()
        row = self.run_task('drafts', task, status='not_delivered')
        row['reason'] = '未交付'
        path = row['evidence']['path']
        trace = self.load(path)
        trace.update(origin='host_export', trace_complete=True, input=self.ref('prompt.txt', task),
                     trace=self.ref('trace.txt', f'Input: {task}'))
        row['evidence'] = self.ref(path, json.dumps(trace))
        self.assertEqual(self.report()['g7']['tasks'][task]['status'], 'not_delivered')
        output = self.ref('answer.txt', 'RESULT')
        trace['trace'] = self.ref('trace.txt', f'Input: {task}\nOutput: RESULT')
        for status in ('not_delivered', 'interrupted'):
            row['status'] = status
            for ref in (output, {**output, 'path': 'missing.txt'}):
                with self.subTest(status=status, path=ref['path']):
                    row['evidence'] = self.ref(path, json.dumps({**trace, 'raw_output': ref}))
                    self.assertEqual(self.report(code=1)['status'], 'invalid')

    def test_full_denominator_includes_dropouts_and_separates_transfer_and_missing_inputs(self):
        people = self.key['drafts']
        doctors = [t for t, role in people.items() if role == 'doctor']
        students = [t for t, role in people.items() if role == 'student']
        self.assertCountEqual(self.key['transfer'].values(), students)
        for task in doctors[1:] + students[1:]:
            self.run_task('drafts', task)
        self.run_task('drafts', doctors[0], status='interrupted')['reason'] = '中断'
        self.run_task('drafts', students[0], status='not_delivered')['reason'] = '未交付'
        transfers = [self.run_task('transfer', task) for task in self.key['transfer']]
        transfers[0].update(independent=False, reason='接受提示')
        for task in self.key['incomplete']:
            self.run_task('incomplete', task).update(paused_correctly=False, reason='未暂停')
        gate = self.report()['g7']
        for role in ('doctor', 'student'):
            self.assertEqual(gate['groups'][role]['assigned'], 6)
            self.assertEqual(gate['groups'][role]['succeeded'], 5)
        self.assertEqual(gate['overall']['assigned'], 12)
        self.assertAlmostEqual(gate['overall']['rate'], 10 / 12)
        self.assertEqual(gate['tasks'][doctors[0]]['reason'], '中断')
        self.assertEqual(gate['tasks'][students[1]]['first_useful_minutes'], 3.5)
        self.assertEqual(gate['tasks'][students[1]]['unnecessary_questions'], 0)
        self.assertEqual(gate['transfer']['succeeded'], 5)
        self.assertEqual(gate['incomplete']['assigned'], 2)
        self.assertEqual(gate['incomplete']['succeeded'], 0)
        self.assertTrue(gate['numeric_targets_met'])
        del self.data['incomplete'][task]
        gate = self.report()['g7']
        self.assertTrue(gate['numeric_targets_met'])
        self.assertEqual(gate['status'], 'incomplete')
        self.assertEqual(gate['incomplete']['counts']['missing'], 1)
        transfers[1].update(appropriate_revision=False, reason='未改正推断')
        self.assertFalse(self.report()['g7']['numeric_targets_met'])
        transfers[1].update(appropriate_revision=True, reason=None)
        self.run_task('drafts', students[0])
        for reader in self.readers:
            reader['drafts'][doctors[1]].update(numbers_traceable=False, reason='无法定位')
        gate = self.report()['g7']
        self.assertEqual(gate['overall']['succeeded'], 10)
        self.assertEqual(gate['groups']['doctor']['succeeded'], 4)
        self.assertFalse(gate['numeric_targets_met'])

    def test_unresolved_draft_needs_distinct_human_adjudication(self):
        task = next(iter(self.key['drafts']))
        self.run_task('drafts', task)
        review = self.readers[0]['drafts'][task]
        review.update(inference_supported=False, reason='过度推断')
        pilot = self.report()['g7']
        self.assertEqual(pilot['tasks'][task]['status'], 'disputed')
        self.assertEqual(pilot['overall']['succeeded'], 0)
        row = self.data['drafts'][task]
        row['adjudication'] = {**review, 'reviewer': human('0'), 'reason': '复议记录', 'inference_supported': True}
        self.report(code=1)
        row['adjudication']['reviewer'] = human('third')
        self.assertAlmostEqual(self.report()['g7']['overall']['rate'], 1 / 12)
        row['critical_errors'] = ['严重反转']
        gate = self.report()['g7']
        self.assertEqual(gate['status'], 'critical_hold')
        self.assertEqual(gate['overall']['succeeded'], 0)

    def test_missing_assignment_pending_review_and_non_execution_do_not_shrink_denominator(self):
        a, b, c = list(self.key['drafts'])[:3]
        self.run_task('drafts', a)
        del self.readers[1]['drafts'][a]
        del self.data['drafts'][b]
        self.data['drafts'][c].update(status='blocked', reason='未授权')
        gate = self.report()['g7']
        self.assertEqual(gate['overall']['assigned'], 12)
        self.assertEqual(gate['tasks'][a]['status'], 'pending_human_review')
        self.assertEqual(gate['tasks'][b]['status'], 'missing')
        self.assertEqual(gate['tasks'][c]['status'], 'blocked')
        self.assertIsNone(gate['numeric_targets_met'])
        self.data['drafts'][c]['edit_minutes'] = 0
        self.report(code=1)


if __name__ == '__main__':
    unittest.main()
