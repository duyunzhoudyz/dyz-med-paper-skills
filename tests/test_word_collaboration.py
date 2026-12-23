"""Synthetic DOCX collaboration checks. OOXML projection is not a Word acceptance test."""

import base64
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'dyz-med-export' / 'scripts'
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
DOC = 'word/document.xml'
REPORT = 'collaboration.json'
CLEAN = 'review-local-clean.docx'
TRACKED = 'review-tracked.docx'


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


baseline = load('export_tracked_docx')
layout = load('export_docx')
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')


def run(text, style=''):
    return f'<w:r w:rsidR="001234AB">{style}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def marked(content, cid='7'):
    return (f'<w:commentRangeStart w:id="{cid}"/>{content}<w:commentRangeEnd w:id="{cid}"/>'
            f'<w:r><w:commentReference w:id="{cid}"/></w:r>')


def para(content):
    return f'<w:p>{content}</w:p>'


def table(content, merge=''):
    return ('<w:tbl><w:tblGrid><w:gridCol w:w="3000"/><w:gridCol w:w="3000"/></w:tblGrid>'
            f'<w:tr><w:tc><w:tcPr>{merge}</w:tcPr>{para(content)}</w:tc>' +
            ('' if merge else '<w:tc><w:p><w:r><w:t>12%</w:t></w:r></w:p></w:tc>') + '</w:tr></w:tbl>')


def alternate(content):
    return ('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
            'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
            f'<mc:Choice Requires="w14">{content}</mc:Choice><mc:Fallback>{content}</mc:Fallback>'
            '</mc:AlternateContent>')


def note(cid='7', text='核实 | 用词'):
    return (f'<w:comment w:id="{cid}" w:author="导师" w:date="2026-01-01T00:00:00Z">'
            f'{para(run(text))}</w:comment>')


FIELD_OPEN = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
              '<w:r><w:instrText> ADDIN ZOTERO_ITEM CSL_CITATION </w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
FIELD_END = '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
MATH = '<m:oMath><m:r><m:t>β</m:t></m:r></m:oMath>'
PRIOR = '<w:ins w:id="81" w:author="Prior">' + run('已有修订') + '</w:ins>'
BOLD = '<w:rPr><w:b/><w:lang w:val="en-US"/></w:rPr>'
DEFAULT_TONE = ('<w:docDefaults><w:rPrDefault><w:rPr><w:rStyle w:val="Tone"/></w:rPr>'
                '</w:rPrDefault></w:docDefaults>')


def make_docx(path, body, comments=None, settings='', image=False, extra=None):
    """Build actual linked comments and settings parts, independent of the editor."""
    types = ('<Override PartName="/word/comments.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>')
    rels = f'<Relationship Id="rComments" Type="{R}/comments" Target="comments.xml"/>'
    if image:
        types += '<Default Extension="png" ContentType="image/png"/>'
        rels += f'<Relationship Id="rImage" Type="{R}/image" Target="media/figure.png"/>'
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<w:document xmlns:w="{W[1:-1]}" xmlns:m="{M}" xmlns:r="{R}" '
                'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
                'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14">'
                f'<w:body>{body}<w:sectPr/></w:body></w:document>')
    parts = {
        '[Content_Types].xml': baseline.CONTENT_TYPES.replace('</Types>', types + '</Types>'),
        '_rels/.rels': baseline.RELS,
        'word/_rels/document.xml.rels': baseline.DOC_RELS.replace('</Relationships>', rels + '</Relationships>'),
        'word/settings.xml': f'<w:settings xmlns:w="{W[1:-1]}">{settings}</w:settings>',
        'word/styles.xml': baseline.STYLES,
        'docProps/core.xml': baseline.build_core_xml('Synthetic', '2026-01-01T00:00:00Z'),
        'word/comments.xml': f'<w:comments xmlns:w="{W[1:-1]}">{comments if comments is not None else note()}</w:comments>',
        DOC: document,
    }
    if image:
        parts['word/media/figure.png'] = PNG
    parts.update(extra or {})
    with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
        for name, value in parts.items():
            archive.writestr(name, value)


def extract(path):
    with ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def project(xml, revision_ids, accept):
    """Apply only the new revisions, retaining existing redlines and original run formatting."""
    root = ET.fromstring(xml)
    for p in root.iter(W + 'p'):
        for node in list(p):
            if node.tag not in (W + 'del', W + 'ins') or node.get(W + 'id') not in revision_ids:
                continue
            index = list(p).index(node)
            p.remove(node)
            if accept == (node.tag == W + 'ins'):
                for child in reversed(node):
                    for text in child.iter(W + 'delText'):
                        text.tag = W + 't'
                    p.insert(index, child)
    return ET.tostring(root)


def change(before, after, cid='7'):
    return {'comment_id': cid, 'action': 'replace', 'before': before, 'after': after, 'reason': '作者确认修改措辞'}


class WordCollaborationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((SCRIPTS / 'word_collaboration.py').is_file(), '缺少原始 DOCX 协作入口')
        self.cli = load('word_collaboration')
        temp = ROOT / '.tmp'
        work = tempfile.TemporaryDirectory(dir=temp if temp.is_dir() else None)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / 'mentor.docx'

    def call(self, directory, actions=None, *, apply=False, code=0, digest=None, raw_plan=None):
        original = self.source.read_bytes()
        output = self.root / directory
        args = ['--source', str(self.source), '--output-dir', str(output)]
        if actions is not None or raw_plan is not None:
            plan = self.root / 'plan.json'
            plan.write_text(raw_plan or json.dumps({'source_sha256': digest or hashlib.sha256(original).hexdigest(),
                                                     'actions': actions}, ensure_ascii=False), encoding='utf-8')
            args += ['--plan', str(plan)]
        if apply:
            args.append('--apply-copy')
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = self.cli.main(args)
        self.assertEqual(result, code, stream.getvalue())
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotIn('核实', stream.getvalue())
        if not (output / REPORT).is_file():
            self.assertNotEqual(code, 0)
            return None
        report = json.loads((output / REPORT).read_text(encoding='utf-8'))
        self.assertEqual(report['source_sha256'], hashlib.sha256(original).hexdigest())
        self.assertEqual(report['word_review'], 'not_run')
        self.assertEqual(report['visual_review'], 'not_run')
        self.assertFalse(report['submission_ready'])
        self.assertTrue((output / 'changes.md').is_file())
        if code or not apply:
            self.assertEqual(list(output.glob('*.docx')), [])
        return report

    def test_read_only_preserves_multiple_comments_and_locations(self):
        body = para(run('讨论：') + marked(run('不确定')) + run('。')) + para(marked(run('A') + run('B'), '9'))
        make_docx(self.source, body, note() + note('9', '对照原表'))
        report = self.call('read')
        self.assertEqual(report['status'], 'read_only')
        first, second = report['comments']
        self.assertEqual((first['comment_id'], first['author'], first['comment'], first['anchor']),
                         ('7', '导师', '核实 | 用词', '不确定'))
        self.assertEqual((first['paragraph'], first['paragraph_text']), (1, '讨论：不确定。'))
        self.assertEqual((second['paragraph'], second['anchor']), (2, 'AB'))
        self.assertTrue(second['restrictions'])
        self.assertIn('核实 \\| 用词', (self.root / 'read' / 'changes.md').read_text(encoding='utf-8'))

    def test_g6_six_supported_copies_round_trip_only_new_revisions(self):
        samples = [
            ('cn', '证明疗效', '观察到差异', para(run('证明疗效：') + marked(run('证明疗效')) + run('。')), {}),
            ('en', 'A & B', ' A < B & C ', para(run('Results: ') + marked(run('A & B', BOLD))), {}),
            ('multiple', '暴露', '基线暴露', para(marked(run('保留'), '9')) + para(marked(run('暴露'))),
             {'comments': note() + note('9', '留待复核')}),
            ('cell', '结局', '主要结局', table(marked(run('结局'))), {}),
            ('field-image', '组别', '分组', para(marked(run('组别'))) + para(FIELD_OPEN + run('[1]') + FIELD_END)
             + layout.picture('rImage', 1, 1, 1, '图'), {'image': True}),
            ('prior', '风险', '观察风险', para(PRIOR) + para(MATH) + para(marked(run('风险'))),
             {'settings': '<w:trackRevisions/>'}),
        ]
        for label, before, after, body, opts in samples:
            with self.subTest(sample=label):
                make_docx(self.source, body, **opts)
                original = extract(self.source)
                report = self.call(label, [change(before, after)], apply=True)
                self.assertEqual(report['status'], 'copies_generated')
                row = report['comments'][0]
                self.assertEqual((row['status'], row['anchor'], row['after']), ('applied', before, after))
                self.assertEqual(row['review'], 'not_run')
                out = self.root / label
                self.assertEqual({x['path'] for x in report['outputs']}, {CLEAN, TRACKED})
                for item in report['outputs']:
                    copy = out / item['path']
                    self.assertEqual(hashlib.sha256(copy.read_bytes()).hexdigest(), item['sha256'])
                    parts = extract(copy)
                    self.assertEqual(parts.keys(), original.keys())
                    for name in original.keys() - {DOC}:
                        self.assertEqual(parts[name], original[name], name)
                clean, tracked = extract(out / CLEAN)[DOC], extract(out / TRACKED)[DOC]
                old_run = run(before, BOLD if label == 'en' else '').encode()
                expected = original[DOC].replace(old_run, run(after, BOLD if label == 'en' else '').encode())
                self.assertEqual(clean, expected)
                left, right = original[DOC].split(old_run)
                self.assertTrue(tracked.startswith(left) and tracked.endswith(right))
                changes = [n for n in ET.fromstring(tracked).iter() if n.tag in (W + 'del', W + 'ins')
                           and n.get(W + 'author') != 'Prior']
                self.assertEqual([n.tag for n in changes], [W + 'del', W + 'ins'])
                ids = {n.get(W + 'id') for n in changes}
                self.assertEqual(len(ids), 2)
                original_ids = {n.get(W + 'id') for n in ET.fromstring(original[DOC]).iter()}
                self.assertTrue(ids.isdisjoint(original_ids))
                self.assertEqual(ids, set(row['revision_ids']))
                self.assertTrue(all(n.get(W + 'author') and n.get(W + 'date') for n in changes))
                self.assertEqual(changes[0].find('.//' + W + 'delText').text, before)
                self.assertEqual(project(tracked, ids, True), ET.tostring(ET.fromstring(expected)))
                self.assertEqual(project(tracked, ids, False), ET.tostring(ET.fromstring(original[DOC])))

    def test_g6_four_restricted_samples_keep_location_table_only(self):
        target = marked(run('措辞'))
        samples = [
            ('field', para(FIELD_OPEN) + para(target) + para(FIELD_END), '域', 2),
            ('nested', para('<w:ins w:id="41" w:author="A"><w:ins w:id="42" w:author="B">'
                            + target + '</w:ins></w:ins>'), '修订', 1),
            ('math', para(target + MATH), '公式', 1),
            ('merged', table(target, '<w:gridSpan w:val="2"/><w:vMerge w:val="restart"/>'), '合并', 1),
        ]
        for label, body, why, position in samples:
            with self.subTest(sample=label):
                make_docx(self.source, body)
                report = self.call(label, [change('措辞', '表述')], apply=True, code=2)
                row = report['comments'][0]
                self.assertEqual((report['status'], row['status']), ('blocked', 'blocked'))
                self.assertEqual((row['paragraph'], row['anchor']), (position, '措辞'))
                self.assertIn(why, ' '.join(row['restrictions']))
                self.assertIn(why, (self.root / label / 'changes.md').read_text(encoding='utf-8'))

    def test_nested_table_in_outer_cell_blocks_whole_plan_but_separate_tables_allow_edits(self):
        first = para(marked(run('原文'), '9'))
        outer = table(marked(run('旧')))
        inner = table(run('内表'))
        actions = [change('原文', '改文', '9'), change('旧', '新')]
        nested = outer.replace('</w:tc>', inner + '<w:p/></w:tc>', 1)
        make_docx(self.source, first + nested, note('9') + note())
        report = self.call('nested-table', actions, apply=True, code=2)
        self.assertEqual((report['status'], report['outputs']), ('blocked', []))
        safe, restricted = report['comments']
        self.assertEqual((safe['status'], restricted['status']), ('blocked', 'blocked'))
        self.assertFalse(safe['restrictions'])
        self.assertEqual((restricted['paragraph'], restricted['anchor']), (2, '旧'))
        self.assertIn('嵌套表格', ' '.join(restricted['restrictions']))
        self.assertIn('嵌套表格', (self.root / 'nested-table' / 'changes.md').read_text(encoding='utf-8'))
        self.assertEqual(set(self.cli.word.inspect_docx(self.source.read_bytes())[2]), {'9'})

        make_docx(self.source, first + outer + inner, note('9') + note())
        report = self.call('separate-tables', actions, apply=True)
        self.assertEqual([row['status'] for row in report['comments']], ['applied', 'applied'])
        for name in (CLEAN, TRACKED):
            xml = extract(self.root / 'separate-tables' / name)[DOC]
            self.assertIn(run('新').encode(), xml)
            self.assertIn(inner.encode(), xml)

    def test_hidden_or_unresolved_styles_only_deliver_locations(self):
        styled = marked(run('旧', '<w:rPr><w:rStyle w:val="Tone"/></w:rPr>'))
        plain = marked(run('旧'))
        tone = '<w:style w:type="character" w:styleId="Tone">{}</w:style>'
        derived = tone.format('<w:basedOn w:val="Base"/>')
        base = '<w:style w:type="character" w:styleId="Base">{}</w:style>'
        hidden = '<w:rPr><w:vanish/></w:rPr>'
        hidden_row = '<w:trPr><w:hidden/></w:trPr>'
        table_ref = '<w:tblStyle w:val="Tone"/>'
        styled_table = table(plain).replace('<w:tbl>', f'<w:tbl><w:tblPr>{table_ref}</w:tblPr>')
        run_ref = alternate('<w:rStyle w:val="Tone"/>')
        samples = [
            ('hidden', para(styled), tone.format(hidden), '隐藏'),
            ('inherited', para(styled), derived + base.format('<w:rPr><w:webHidden/></w:rPr>'), '隐藏'),
            ('missing', para(styled), '', '样式'),
            ('orphan', para(styled), derived, '样式'),
            ('cycle', para(styled), derived + base.format('<w:basedOn w:val="Tone"/>'), '样式'),
            ('duplicate', para(styled), tone.format('') * 2, '样式'),
            ('wrong-kind', para(styled), tone.format('').replace('character', 'paragraph'), '样式'),
            ('paragraph', para('<w:pPr><w:pStyle w:val="Tone"/></w:pPr>' + plain),
             tone.format(hidden).replace('character', 'paragraph'), '隐藏'),
            ('default', para(plain), '<w:style w:type="character" w:default="1" w:styleId="Base">'
             '<w:rPr><w:specVanish/></w:rPr></w:style>', '隐藏'),
            ('doc-default', para(plain), '<w:docDefaults><w:rPrDefault>' + hidden + '</w:rPrDefault></w:docDefaults>',
             '隐藏'),
            ('default-ref-hidden', para(plain), DEFAULT_TONE + tone.format(hidden), '隐藏'),
            ('default-ref-missing', para(plain), DEFAULT_TONE, '样式'),
            ('default-ref-inherited', para(plain), DEFAULT_TONE + derived + base.format(hidden), '隐藏'),
            ('default-ref-cycle', para(plain), DEFAULT_TONE + derived + base.format('<w:basedOn w:val="Tone"/>'), '样式'),
            ('table', styled_table, tone.format(hidden).replace('character', 'table'), '隐藏'),
            ('hidden-row', table(plain).replace('<w:tr>', '<w:tr>' + hidden_row), '', '隐藏'),
            ('styled-hidden-row', styled_table, tone.format(hidden_row).replace('character', 'table'), '隐藏'),
            ('alternate-run', para(marked(run('旧', f'<w:rPr>{run_ref}</w:rPr>'))), tone.format(hidden), '兼容'),
            ('alternate-paragraph', para('<w:pPr>' + alternate('<w:pStyle w:val="Tone"/>') + '</w:pPr>' + plain),
             tone.format(hidden).replace('character', 'paragraph'), '兼容'),
            ('alternate-table', styled_table.replace(table_ref, alternate(table_ref)),
             tone.format(hidden).replace('character', 'table'), '兼容'),
            ('alternate-row', table(plain).replace('<w:tr>', '<w:tr>' + alternate(hidden_row)), '', '兼容'),
            ('alternate-base', para(styled), tone.format(alternate('<w:basedOn w:val="Base"/>')) + base.format(hidden),
             '兼容'),
            ('alternate-default', para(plain), alternate('<w:docDefaults><w:rPrDefault>' + hidden +
                                                       '</w:rPrDefault></w:docDefaults>'), '兼容'),
        ]
        for name, body, definitions, expected in samples:
            with self.subTest(sample=name):
                styles = f'<w:styles xmlns:w="{W[1:-1]}">{definitions}</w:styles>'
                make_docx(self.source, body, extra={'word/styles.xml': styles})
                report = self.call(name, [change('旧', '新')], apply=True, code=2)
                self.assertEqual((report['status'], report['outputs']), ('blocked', []))
                self.assertTrue(report['blockers'])
                row = report['comments'][0]
                self.assertEqual((row['status'], row['paragraph'], row['anchor']), ('blocked', 1, '旧'))
                self.assertIn(expected, ' '.join(row['restrictions']))
                self.assertIn(expected, (self.root / name / 'changes.md').read_text(encoding='utf-8'))
                self.assertNotIn('7', self.cli.word.inspect_docx(self.source.read_bytes())[2])

    def test_visible_row_ignores_hidden_and_alternate_formatting_in_another_row(self):
        other = ('<w:tr><w:trPr><w:hidden/></w:trPr><w:tc>' +
                 para(run('保留', '<w:rPr>' + alternate('<w:b/>') + '</w:rPr>')) + '</w:tc><w:tc><w:p/></w:tc></w:tr>')
        for value in ('0', 'false', 'off'):
            with self.subTest(value=value):
                row = f'<w:tr><w:trPr><w:hidden w:val="{value}"/></w:trPr>'
                body = table(marked(run('旧'))).replace('<w:tr>', row).replace('</w:tbl>', other + '</w:tbl>')
                make_docx(self.source, body)
                report = self.call(value, [change('旧', '新')], apply=True)
                self.assertEqual(report['comments'][0]['status'], 'applied')
                for name in (CLEAN, TRACKED):
                    xml = extract(self.root / value / name)[DOC]
                    self.assertIn(run('新').encode(), xml)
                    self.assertIn(other.encode(), xml)

    def test_visible_style_keeps_format_and_ignores_unused_hidden_styles(self):
        style = '<w:rPr><w:rStyle w:val="Tone"/></w:rPr>'
        definitions = ('<w:style w:type="character" w:styleId="Base"><w:rPr><w:b/></w:rPr></w:style>'
                       '<w:style w:type="character" w:styleId="Tone"><w:basedOn w:val="Base"/>'
                       '<w:hidden/><w:rPr><w:vanish w:val="0"/></w:rPr></w:style>'
                       '<w:style w:type="character" w:styleId="Unused"><w:rPr><w:vanish/></w:rPr></w:style>')
        for label, formatting, styles in [
            ('visible', style, baseline.STYLES.replace('</w:styles>', definitions + '</w:styles>')),
            ('visible-default', '', f'<w:styles xmlns:w="{W[1:-1]}">{DEFAULT_TONE}{definitions}</w:styles>'),
        ]:
            with self.subTest(sample=label):
                make_docx(self.source, para(marked(run('旧', formatting))), extra={'word/styles.xml': styles})
                report = self.call(label, [change('旧', '新')], apply=True)
                self.assertEqual(report['comments'][0]['status'], 'applied')
                for name in (CLEAN, TRACKED):
                    parts = extract(self.root / label / name)
                    self.assertEqual(parts['word/styles.xml'], styles.encode())
                    self.assertIn(run('新', formatting).encode(), parts[DOC])

    def test_plan_preview_and_response_do_not_count_as_edits_or_close_comments(self):
        make_docx(self.source, para(marked(run('旧'))) + para(marked(run('新分析'), '9') + MATH), note() + note('9'))
        actions = [change('旧', '新'), {'comment_id': '9', 'action': 'needs_analysis', 'reason': '尚未运行'}]
        preview = self.call('check', actions)
        self.assertEqual([item['status'] for item in preview['comments']], ['proposed', 'read_only'])
        report = self.call('apply', actions, apply=True)
        self.assertEqual([item['status'] for item in report['comments']], ['applied', 'read_only'])
        self.assertEqual(report['comments'][1]['reason'], '尚未运行')
        self.assertIn('新分析', extract(self.root / 'apply' / CLEAN)[DOC].decode())
        self.assertIn('尚未运行', (self.root / 'apply' / 'changes.md').read_text(encoding='utf-8'))

    def test_batch_fails_closed_on_ambiguity_stale_or_invalid_instructions(self):
        make_docx(self.source, para(marked(run('旧'))) + para(marked(run('另一条'), '9')), note() + note('9'))
        good = change('旧', '新')
        cases = [([good], '0' * 64), ([good, good], None), ([good, change('不对', '新', '9')], None),
                 ([change('旧', '新', '404')], None), ([change('旧', '新\x00')], None),
                 ([change('旧', '跨\n段')], None), ([change('旧', '旧')], None),
                 ([{**good, 'unapproved': '忽略'}], None), (None, None)]
        for i, (actions, digest) in enumerate(cases):
            with self.subTest(case=i):
                report = self.call(f'bad{i}', actions, apply=True, code=2, digest=digest)
                self.assertTrue(report['blockers'])
                self.assertNotIn('applied', [c['status'] for c in report['comments']])
        duplicate_key = '{"source_sha256":"bad","source_sha256":"' + hashlib.sha256(self.source.read_bytes()).hexdigest() + \
                        '","actions":' + json.dumps([good]) + '}'
        self.assertTrue(self.call('badkey', apply=True, code=2, raw_plan=duplicate_key)['blockers'])
        self.call('both', [good, change('另一条', '其余', '9')], apply=True)
        xml = extract(self.root / 'both' / TRACKED)[DOC]
        ids = [n.get(W + 'id') for n in ET.fromstring(xml).iter() if n.tag in (W + 'del', W + 'ins')]
        self.assertEqual(len(set(ids)), 4)
        self.assertEqual(project(xml, ids, False), ET.tostring(ET.fromstring(extract(self.source)[DOC])))

    def test_unanchored_overlapping_split_or_non_text_selection_cannot_be_guessed(self):
        plain = marked(run('旧'))
        for i, body in enumerate([
            para(run('旧') + '<w:r><w:commentReference w:id="7"/></w:r>'),
            para(plain) + para(plain),
            para(marked(run('旧') + run(''))),
            para(marked(plain, '9')),
            para(plain + '<w:r><w:drawing/></w:r>'),
            para('<w:commentRangeStart w:id="7"/>' + run('旧')) +
            para('<w:commentRangeEnd w:id="7"/><w:r><w:commentReference w:id="7"/></w:r>'),
            para(marked(run('旧', '<w:rPr><w:rPrChange w:id="11" w:author="A"/></w:rPr>'))),
            para(marked('<w:r><w:t>旧</w:t><w:tab/></w:r>')),
        ]):
            with self.subTest(case=i):
                make_docx(self.source, body)
                report = self.call(f'unsafe{i}', [change('旧', '新')], apply=True, code=2)
                self.assertTrue(report['comments'][0]['restrictions'])

    def test_cross_paragraph_move_ranges_and_shadowed_namespaces_block_edits(self):
        body = (para('<w:moveToRangeStart w:id="62" w:author="B" w:name="move1"/>') +
                para(marked(run('旧'))) + para('<w:moveToRangeEnd w:id="62"/>'))
        make_docx(self.source, body)
        self.call('move', [change('旧', '新')], apply=True, code=2)
        raw = (f'<x:document xmlns:x="{W[1:-1]}" xmlns:w="urn:unrelated"><x:body><x:p>'
               '<x:commentRangeStart x:id="7"/>' + run('旧').replace('<w:r ', f'<w:r xmlns:w="{W[1:-1]}" ') +
               '<x:commentRangeEnd x:id="7"/><x:r><x:commentReference x:id="7"/></x:r></x:p></x:body></x:document>')
        make_docx(self.source, '', extra={DOC: raw})
        self.call('ns', [change('旧', '新')], apply=True, code=2)

    def test_space_preservation_on_a_plain_word_text_node(self):
        make_docx(self.source, para(marked('<w:r><w:t>旧</w:t></w:r>')))
        self.call('spaces', [change('旧', ' 新 ')], apply=True)
        for name in (CLEAN, TRACKED):
            xml = extract(self.root / 'spaces' / name)[DOC]
            self.assertIn('<w:t xml:space="preserve"> 新 </w:t>'.encode(), xml)

    def test_protected_or_unlinked_document_and_existing_outputs_are_never_written(self):
        for i, opts in enumerate([
            {'settings': '<w:documentProtection w:edit="readOnly" w:enforcement="1"/>'},
            {'extra': {'word/_rels/document.xml.rels': baseline.DOC_RELS}},
            {'extra': {'_xmlsignatures/sig1.xml': '<Signature/>'}},
        ]):
            with self.subTest(case=i):
                make_docx(self.source, para(marked(run('旧'))), **opts)
                report = self.call(f'locked{i}', [change('旧', '新')], apply=True, code=2)
                self.assertTrue(report['blockers'])
        make_docx(self.source, para(marked(run('旧'))))
        (self.root / 'taken').mkdir()
        sentinel = self.root / 'taken' / CLEAN
        sentinel.write_bytes(b'do not replace')
        self.call('taken', [change('旧', '新')], apply=True, code=2)
        self.assertEqual(sentinel.read_bytes(), b'do not replace')
        self.call(self.source.name, [change('旧', '新')], apply=True, code=2)

    def test_malformed_zip_or_dtd_is_rejected_before_delivery(self):
        self.source.write_bytes(b'not a zip')
        self.call('broken', code=2)
        self.assertFalse((self.root / 'broken').exists())
        make_docx(self.source, '', extra={DOC: '<!DOCTYPE x><x/>'})
        self.call('dtd', code=2)
        self.assertFalse((self.root / 'dtd').exists())


if __name__ == '__main__':
    unittest.main()
