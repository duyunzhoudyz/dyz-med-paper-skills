#!/usr/bin/env python3
"""Run five synthetic writing rounds, pause after the table change, or read progress only."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT = {'id': 'synthetic-g5', 'synthetic': True, 'human_review': 'not_run'}
TABLE_V2 = 'group,events_30d,total\nA,10,100\nB,18,100\n'


def load(script):
    spec = importlib.util.spec_from_file_location(Path(script).stem, ROOT / script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


passport = load('dyz-med-passport/scripts/validate_passport.py')
revision = load('dyz-med-revision/scripts/blind_rereview_pack.py')


def save(root, name, content):
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, indent=2) + '\n'
    data = content.encode('utf-8')
    with (root / name).open('xb') as stream:
        stream.write(data)
    return {'path': name, 'sha256': hashlib.sha256(data).hexdigest()}


class Project:
    def __init__(self, root, document):
        self.root = root
        self.doc = document
        self.artifacts = {row['id']: row for row in document['artifacts']}
        self.replaced = []

    def bindings(self, *ids):
        return [{'artifact_id': key, 'version': self.artifacts[key]['version'],
                 'sha256': self.artifacts[key]['sha256']} for key in ids]

    def review_bindings(self, field, *ids):
        return {field: self.bindings(*ids),
                'dependency_snapshot': passport.dependency_snapshot(self.artifacts, ids)}

    def add(self, key, version, suffix, content, *sources):
        if key in self.artifacts:
            self.replaced.append(self.artifacts[key])
        file = save(self.root, f'{key}-{version}.{suffix}', content)
        record = {'id': key, 'version': version, 'status': 'draft', **file}
        if sources:
            record['depends_on'] = self.bindings(*sources)
        self.artifacts[key] = record

    def text(self, key):
        return (self.root / self.artifacts[key]['path']).read_text(encoding='utf-8')

    def counts(self):
        table = self.text('table')
        if self.artifacts['table']['version'] == 'v2' and table != TABLE_V2:
            raise ValueError('只允许从原始合成表 v2 续写，不接收替换材料。')
        rows = csv.DictReader(table.splitlines())
        return tuple(f"{row['events_30d']}/{row['total']}" for row in rows)

    def check(self, key, inputs, description, result, details):
        report = save(self.root, f'{key}.json', {'synthetic': True, **details})
        self.doc['checks'].append({
            'id': key, **self.review_bindings('inputs', *inputs),
            'scope': {'domain': 'synthetic_g5', 'description': description},
            'execution_status': 'completed', 'applicability': 'applicable',
            'domain_result': {'namespace': 'synthetic_g5', 'value': result},
            'report': report, 'checked_at': datetime.now(timezone.utc).isoformat(),
        })

    def locate(self, key, phrases, *sources):
        text = self.text(key)
        hits = {phrase: text.count(phrase) for phrase in phrases}
        result = 'located' if all(n == 1 for n in hits.values()) else 'needs_review'
        self.check(f'{key}-check', [key, *sources], '仅核对指定短语唯一出现，不判断医学含义',
                   result, {'artifact': key, 'occurrences': hits})

    def checkpoint(self, action, next_step):
        self.doc['artifacts'] = list(self.artifacts.values())
        number = len(self.doc['history']) + 1
        self.doc['history'].append({'round': number, 'action': action, 'next': next_step,
                                    'replaced': self.replaced})
        self.replaced = []
        report = passport.Validator(self.root).run(self.doc)
        if report['errors']:
            raise ValueError(report['errors'])
        save(self.root, f'passport-{number}.json', self.doc)


def begin(root):
    root.mkdir(parents=True, exist_ok=False)
    project = Project(root, {'schema_version': '1.1', 'project': PROJECT, 'artifacts': [],
                             'checks': [], 'history': [], 'open_items': [], 'human_approvals': {}})
    project.add('design', 'v1', 'md', '合成回顾性队列，观察 30 日内事件，未进行调整分析。\n')
    project.locate('design', ['回顾性队列'])
    project.add('table', 'v1', 'csv', 'group,events_30d,total\nA,12,100\nB,18,100\n')
    a, b = project.counts()
    project.add('results', 'v1', 'md', f'合成队列 30 日内发生事件者：A 组 {a}，B 组 {b}。\n',
                'table', 'design')
    project.locate('results', [f'A 组 {a}', f'B 组 {b}'], 'table')
    project.add('discussion', 'v1', 'md', '合成待改原句：A 组事件比例较低。\n', 'results')
    project.checkpoint('写结果', '补充讨论中的推断限制。')

    project.add('discussion', 'v2', 'md',
                f'合成队列 30 日事件比例为 A 组 {a}、B 组 {b}。未调整比较不能证明因果关系。\n',
                'results')
    project.locate('discussion', ['未调整比较不能证明因果关系'], 'results')
    # R2 的 human 字段只在这条显式合成的测试夹具中模拟，不产生任何授权。
    statement = 'SYNTHETIC TEST ONLY：合成讨论 v2 本地演练记录，无人审、无真实批准，不授权分析或投稿。'
    project.doc['human_approvals']['synthetic-discussion'] = {
        'synthetic': True, 'state': 'confirmed', **project.review_bindings('targets', 'discussion'),
        'role': 'synthetic_fixture', 'confirmed_at': '2026-01-02T00:00:00+00:00',
        'source': {'kind': 'human', 'actor_id': 'synthetic-fixture-only', 'statement': statement,
                   'locator': 'line 1', 'reference': save(root, 'synthetic-only.txt', statement + '\n')},
    }
    project.checkpoint('改讨论', '如更换结果表，先复查引用旧表的文字及合成批准。')

    project.add('table', 'v2', 'csv', TABLE_V2)
    project.checkpoint('换结果表', '旧结果和讨论待重核。翻译只用新表对应的中文摘要。')


def restore(root):
    number = next((n for n in range(5, 0, -1) if (root / f'passport-{n}.json').is_file()), None)
    if not number:
        raise ValueError('未找到合成演示快照。')
    path = revision.ensure_plain_path(root / f'passport-{number}.json')
    doc = passport.load_document(path)
    if not isinstance(doc, dict) or doc.get('project') != PROJECT:
        raise ValueError('仅可读取本演示的合成项目。')
    report = passport.Validator(root).run(doc)
    history = doc.get('history')
    if not isinstance(history, list) or len(history) != number or not isinstance(history[-1], dict):
        raise ValueError('演示快照与历史轮次不符。')
    report.update(PROJECT, round=number, last_action=history[-1]['action'],
                  next_step=history[-1]['next'], open_items=doc['open_items'])
    return doc, report


def resume(root, doc, report):
    if report['round'] != 3 or report['errors']:
        raise ValueError('只能从合同有效的第 3 轮快照恢复，不覆盖已有结果。')
    project = Project(root, doc)
    table = project.artifacts['table']
    if table['version'] != 'v2' or table['path'] != 'table-v2.csv':
        raise ValueError('第 3 轮缺少新表。')
    a, b = project.counts()
    project.add('abstract-zh', 'v1', 'md',
                f'合成回顾性队列 30 日内发生事件者：A 组 {a}，B 组 {b}。\n', 'table', 'design')
    project.add('abstract-en', 'v1', 'md',
                f'In this synthetic retrospective cohort, 30-day events occurred in {a} participants '
                f'in group A and {b} in group B.\n', 'abstract-zh')
    hits = {key: [project.text(key).count(n) for n in (a, b)] for key in ('abstract-zh', 'abstract-en')}
    result = 'counts_located' if all(row == [1, 1] for row in hits.values()) else 'needs_review'
    project.check('translation-check', ['abstract-zh', 'abstract-en', 'table'],
                  '仅查两版摘要的分子和分母，不认证翻译', result, {'occurrences': hits})
    project.checkpoint('翻摘要', '按导师意见改讨论，勿把回复当作改动。')

    comments = [{'id': 'M1', 'severity': 'suggestion', 'original_text': '请在讨论中明确混杂影响。'},
                {'id': 'M2', 'severity': 'major', 'original_text': '请补充按年龄调整的分析。'}]
    project.add('comments', 'v1', 'json', {'synthetic': True, 'comments': comments})
    quote = '未调整混杂因素，不能据此判定疗效。'
    project.add('discussion', 'v3', 'md',
                f'合成回顾性队列 30 日事件比例为 A 组 {a}、B 组 {b}。{quote}\n', 'table', 'design')
    responses = {'synthetic': True, 'responses': [
        {'id': 'M1', 'response_stance': 'ACCEPT', 'response': '已补充混杂限制，待复核。',
         'change_locator': 'quote:' + quote, 'status': 'awaiting_verification'},
        {'id': 'M2', 'response_stance': 'ACCEPT', 'response': '接受建议，尚未获批或执行新增分析。',
         'status': 'open'},
    ]}
    project.add('responses', 'v1', 'json', responses, 'comments', 'discussion')
    # 合成定位对照，不冒充独立盲审，也不据此关闭问题。
    manuscript = project.artifacts['discussion']
    verdicts = {'synthetic': True, 'schema_version': '1.0', 'human_review': 'not_run',
                'manuscript_sha256': manuscript['sha256'], 'verdicts': [
                    {'id': 'M1', 'blind_check_status': 'resolved_in_text',
                     'blind_check_locator': 'quote:' + quote},
                    {'id': 'M2', 'blind_check_status': 'not_found_in_text', 'blind_check_locator': ''},
                ]}
    project.add('verdicts', 'v1', 'json', verdicts, 'comments', 'discussion')
    checked = revision.reconcile_verdicts(verdicts, responses, root / manuscript['path'])
    project.check('mentor-check', ['comments', 'discussion', 'responses', 'verdicts'],
                  '核对合成回复与正文定位，不执行人审或分析', checked['status'], checked)
    project.doc['open_items'].extend(
        {'id': comment['id'], 'issue': comment['original_text'], 'severity': comment['severity'],
         'status': response['status'], 'owner_role': 'author'}
        for comment, response in zip(comments, responses['responses'], strict=True)
    )
    project.checkpoint('处理导师意见', '结果仍需按新表重核；M1 待独立复核，M2 未实施，不能关闭。')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--output', type=Path, help='Create a new synthetic project directory')
    mode.add_argument('--progress', type=Path, help='Read the latest snapshot; never write')
    mode.add_argument('--resume', type=Path, help='Continue a paused synthetic project')
    parser.add_argument('--pause', action='store_true', help='With --output, stop after round 3')
    args = parser.parse_args(argv)
    if args.pause and not args.output:
        parser.error('--pause requires --output')
    try:
        root = revision.ensure_plain_path(args.output or args.progress or args.resume)
        if args.output:
            begin(root)
        doc, report = restore(root)
        if not args.progress and not args.pause:
            resume(root, doc, report)
            _, report = restore(root)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'status': 'blocked', 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
