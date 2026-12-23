"""合成题录交换与离线核对；不启动外部进程，不访问数据库或真实账户。"""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    script = ROOT / 'dyz-med-cnki' / 'scripts' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


imports = load('import_references')
verify = load('verify_references')


class ReferenceExchangeTests(unittest.TestCase):
    def setUp(self):
        temp = ROOT / '.tmp'
        folder = tempfile.TemporaryDirectory(dir=temp if temp.is_dir() else None)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, content, encoding='utf-8'):
        path = self.root / name
        if not isinstance(content, (str, bytes)):
            content = json.dumps(content, ensure_ascii=False)
        path.write_bytes(content if isinstance(content, bytes) else content.encode(encoding))
        return path

    def library(self, paths, *flags, name='out', expected=0):
        folder = self.root / name
        args = ['import_references.py', *map(str, paths), '--output-dir', str(folder), *flags]
        output = io.StringIO()
        with patch('sys.argv', args), redirect_stdout(output), redirect_stderr(output):
            try:
                code = imports.main()
            except SystemExit as error:
                code = error.code
        self.assertEqual(code, expected, output.getvalue())
        if expected:
            return
        return json.loads((folder / 'library.json').read_bytes())

    def test_cnki_gb18030_tagged_records_keep_original_fields_and_position(self):
        data = ('SrcDatabase-来源库: 期刊\nTitle-题名: 合成研究一\nAuthor-作者: 甲一;乙二;\n'
                'Source-文献来源: 示例期刊\nYear-年: 2025年\nDOI-DOI: https://doi.org/10.5555/DEMO\n'
                'Summary-摘要: 样本文本\nSrcDatabase-来源库: 期刊\nTitle-题名: 合成研究二\n'
                'PubTime-发表时间: 2024-10-20\n').encode('gb18030')
        path = self.put('导出.txt', data)
        result = self.library([path], '--source', 'cnki')
        one, two = result['records']
        self.assertEqual([one[k] for k in ('title', 'first_author', 'journal', 'year', 'doi')],
                         ['合成研究一', '甲一', '示例期刊', '2025', '10.5555/demo'])
        self.assertEqual(two['year'], '2024')
        self.assertEqual(two['provenance'][0]['record_number'], 2)
        origin = one['provenance'][0]
        self.assertEqual(origin['input_sha256'], hashlib.sha256(data).hexdigest())
        self.assertEqual(origin['raw_fields']['Summary-摘要'], ['样本文本'])
        self.assertEqual(origin['field_map']['Author-作者'], 'first_author')
        self.assertEqual(result['inputs'][0]['source'], 'cnki')
        self.assertEqual(result['inputs'][0]['encoding'], 'gb18030')
        self.assertEqual(path.read_bytes(), data)
        batch = (self.root / 'out/identity-batch-001.json').read_bytes()
        self.assertEqual(len(verify.read_references(batch, '.json')), 2)
        self.assertNotIn('样本文本', batch.decode('utf-8'))

    def test_wanfang_quoted_csv_with_multiline_text_and_chinese_punctuation(self):
        path = self.put('万方.csv', '题名,作者,刊名,发表年份,DOI,摘要\r\n"示例,对照",甲，乙,模拟刊,2023,DOI:10.5555/A,"一\r\n二"\r\n', 'utf-8-sig')
        row = self.library([path], '--source', 'wanfang')['records'][0]
        self.assertEqual((row['title'], row['first_author'], row['journal'], row['doi']),
                         ('示例,对照', '甲', '模拟刊', '10.5555/a'))
        self.assertEqual(row['provenance'][0]['raw_fields']['摘要'], ['一\r\n二'])
        self.assertEqual(row['identity_status'], 'unverified')

    def test_vip_utf16_tabular_and_noteexpress(self):
        table = self.put('导出.tsv', '篇名\t作者姓名\t来源期刊\t年,卷(期)\tPMID\n合成乙\t甲、乙\t合成刊\t2024,3(1)\t12345', 'utf-16')
        tagged = self.put('导出.net', '{Reference Type}: Journal Article\n{Title}: 合成丙\n{Author}: 乙\n{Author}: 甲\n{Journal}: 合成刊\n{Year}: 2022\n')
        a, b = self.library([table, tagged], '--source', 'vip')['records']
        self.assertEqual((a['first_author'], a['year'], a['pmid']), ('甲', '2024', '12345'))
        self.assertEqual((b['title'], b['journal'], b['first_author']), ('合成丙', '合成刊', '乙'))
        self.assertEqual(b['provenance'][0]['raw_fields']['Author'], ['乙', '甲'])

    def test_refworks_endnote_and_bracket_labels_do_not_guess_accession_as_pmid(self):
        files = [self.put('ref.txt', 'RT Journal Article\nA1 甲;乙\nT1 甲题\nJF 示例\nYR 2025\nDO 10.5555/X\nRT Journal Article\nT1 乙题\n'),
                 self.put('end.enw', '%0 Journal Article\n%A Smith, John\n%T 丙题\n%J 刊\n%D 2025\n%M 123456\n%R 10.5555/E\n'),
                 self.put('标签.txt', '【题名】丁题\n【作者】甲；乙\n【刊名】示例\n【年，卷(期)】2022,3(1)\n')]
        rows = self.library(files)['records']
        self.assertEqual([r['title'] for r in rows], ['甲题', '乙题', '丙题', '丁题'])
        self.assertEqual((rows[0]['year'], rows[0]['first_author']), ('2025', '甲'))
        self.assertEqual((rows[2]['first_author'], rows[2]['pmid'], rows[2]['doi']), ('Smith, John', '', '10.5555/e'))
        self.assertEqual(rows[3]['year'], '2022')

    def test_conflicting_aliases_preserved_without_choosing_an_identifier(self):
        path = self.put('重复字段.txt', '题名：示例\nDOI: 10.5555/one\nDOI: 10.5555/two\n')
        result = self.library([path])
        row = result['records'][0]
        self.assertEqual(row['doi'], '')
        self.assertEqual(row['provenance'][0]['raw_fields']['DOI'], ['10.5555/one', '10.5555/two'])
        self.assertIn('FIELD_CONFLICT', {w['code'] for w in result['warnings']})
        self.assertEqual(result['status'], 'needs_review')

    def test_first_author_and_author_list_agree_without_duplicating_names(self):
        for i, text in enumerate(('题名,第一作者,作者\n合成,甲,甲;乙', '题名,作者,第一作者\n合成,甲;乙,甲',
                                  'Title,Authors,First Author\n合成,甲;乙,甲', '题名,作者,第一作者\n合成,,甲')):
            with self.subTest(text=text):
                data = self.library([self.put('authors.csv', text)], '--zotero', name=str(i))
                row = data['records'][0]
                expected = [{'literal': '甲'}, {'literal': '乙'}] if '甲;乙' in text else [{'literal': '甲'}]
                self.assertEqual((row['first_author'], row['authors']), ('甲', expected))
                self.assertEqual(data['warnings'], [])
                self.assertEqual(json.loads((self.root / str(i) / 'zotero.csl.json').read_bytes())[0]['author'], expected)

    def test_first_author_conflict_preserves_both_fields_without_exporting_a_guess(self):
        for i, text in enumerate(('题名,第一作者,作者\n合成,乙,甲;乙', '题名,作者,第一作者\n合成,甲;乙,乙')):
            with self.subTest(text=text):
                data = self.library([self.put('conflict.csv', text)], '--zotero', name=str(i))
                row = data['records'][0]
                self.assertEqual(row['provenance'][0]['raw_fields'], {'题名': ['合成'], '第一作者': ['乙'], '作者': ['甲;乙']})
                self.assertEqual((data['status'], row['first_author']), ('needs_review', ''))
                self.assertEqual([(w['code'], w['field']) for w in data['warnings']], [('FIELD_CONFLICT', 'first_author')])
                folder = self.root / str(i)
                self.assertEqual(json.loads((folder / data['batches'][0]).read_bytes())['references'][0]['first_author'], '')
                self.assertNotIn('author', json.loads((folder / 'zotero.csl.json').read_bytes())[0])

    def test_conflicting_bylines_keep_only_the_shared_first_author_for_identity(self):
        path = self.put('authors.csv', '题名,第一作者,作者,Authors\n合成,甲,甲;乙,甲;丙\n对照,甲,甲;乙,甲;乙')
        data = self.library([path], '--zotero')
        row = data['records'][0]
        self.assertEqual([(w['code'], w['field'], w['record']) for w in data['warnings']], [('FIELD_CONFLICT', 'authors', 1)])
        self.assertEqual(row['provenance'][0]['raw_fields']['Authors'], ['甲;丙'])
        folder = self.root / 'out'
        batch = verify.read_references((folder / data['batches'][0]).read_bytes(), '.json')
        self.assertEqual((row['first_author'], batch[0]['first_author']), ('甲', '甲'))
        conflict, control = json.loads((folder / 'zotero.csl.json').read_bytes())
        self.assertEqual(control['author'], [{'literal': '甲'}, {'literal': '乙'}])
        self.assertNotIn('author', conflict)
        self.assertFalse(row.get('authors'))

    def test_duplicate_rows_and_conflicting_years_never_silently_merge(self):
        path = self.put('export.csv', '题名,作者,年,DOI\n合成,甲,2024,10.5555/X\n合成,甲,2025,10.5555/X\n合成,甲,2024,10.5555/X\n')
        result = self.library([path])
        self.assertEqual(len(result['records']), 3)
        self.assertEqual([r['provenance'][0]['record_number'] for r in result['records']], [1, 2, 3])
        conflict = next(w for w in result['warnings'] if w['code'] == 'IDENTIFIER_CONFLICT')
        self.assertEqual(conflict['candidate_ids'], ['R000001'])
        self.assertIn('POSSIBLE_DUPLICATE_REVIEW', {w['code'] for w in result['warnings']})
        self.assertEqual(result['identity_verification'], 'not_run')

    def test_legacy_merge_keeps_both_origins_and_is_visible(self):
        a = self.put('a.ris', 'TY  - JOUR\nTI  - Title\nDO  - 10.5555/test\nER  -\n')
        b = self.put('b.bib', '@article{x,title={Title},doi={10.5555/test},year=2025}')
        result = imports.import_files([a, b])
        self.assertEqual(len(result['records']), 1)
        self.assertEqual(len(result['records'][0]['provenance']), 2)
        self.assertEqual(result.get('merges', []), [{'id': 'R000001', 'input_sha256': hashlib.sha256(b.read_bytes()).hexdigest(), 'record': 1}])
        explicit = self.library([a, b], '--source', 'zotero')
        self.assertEqual(len(explicit['records']), 2)

    def test_declared_ris_keeps_conflicting_identifiers_and_chinese_author_list(self):
        ris = self.put('source.ris', 'TY  - JOUR\nTI  - 合成中文期刊\nAU  - 甲;乙\nDO  - 10.5555/one\nDO  - 10.5555/two\nER  -\n')
        data = self.library([ris], '--source', 'cnki', '--zotero')
        row = data['records'][0]
        self.assertEqual((row['first_author'], row['doi']), ('甲', ''))
        self.assertEqual(row['provenance'][0]['raw_fields']['DO'], ['10.5555/one', '10.5555/two'])
        self.assertEqual(data['warnings'][0]['field'], 'doi')
        self.assertNotIn('DOI', json.loads((self.root / 'out/zotero.csl.json').read_bytes())[0])

    def test_ris_book_type_volume_and_authors_do_not_depend_on_source(self):
        ris = self.put('book.ris', 'TY  - BOOK\nTI  - 合成专著\nAU  - 甲;乙\nVL  - 7\nDP  - 2025\nER  -\n')
        for name, flags in [('local', []), ('zotero', ['--source', 'zotero'])]:
            with self.subTest(source=name):
                data = self.library([ris], *flags, '--zotero', name=name)
                row = data['records'][0]
                self.assertEqual(row['provenance'][0]['source'], name)
                item = json.loads((self.root / name / 'zotero.csl.json').read_bytes())[0]
                self.assertEqual((item['type'], item.get('volume')), ('book', '7'))
                self.assertEqual((row['year'], row['first_author']), ('2025', '甲'))
                self.assertEqual(item['author'], [{'literal': '甲'}, {'literal': '乙'}])

    def test_ris_pages_use_start_and_end_without_overriding_conflicts(self):
        for index, (tags, expected) in enumerate([
                ('SP  - 8\nEP  - 19', '8-19'), ('SP  - 8', '8'), ('OP  - 8-19', '8-19'),
                ('EP  - 19\nSP  - 8\nSP  - 8\nOP  - 8-19', '8-19'),
                ('SP  - 8\nSP  - 9\nEP  - 19', None), ('SP  - 8\nEP  - 19\nEP  - 20', None),
                ('SP  - 8\nEP  - 19\nOP  - 8-20', None), ('EP  - 20\nOP  - 8-19', None),
                ('SP  - 8\nOP  - 8-19', '8-19'), ('EP  - 19\nOP  - 8-19', '8-19'),
                ('SP  - 8\nEP  - 19\nOP  - 8-19\nOP  - 8-20', None), ('EP  - 19', '')]):
            with self.subTest(tags=tags):
                path = self.put('pages.ris', f'TY  - JOUR\nTI  - Test\n{tags}\nER  -\n')
                data = self.library([path], '--zotero', name=str(index))
                row = data['records'][0]
                item = json.loads((self.root / str(index) / 'zotero.csl.json').read_bytes())[0]
                origin = row['provenance'][0]
                for tag in ('SP', 'EP', 'OP'):
                    values = [line[6:] for line in tags.splitlines() if line.startswith(tag)]
                    if values:
                        self.assertEqual(origin['raw_fields'][tag], values)
                        self.assertEqual(origin['field_map'][tag], 'page')
                if expected is None:
                    self.assertEqual([(w['code'], w['field']) for w in data['warnings']], [('FIELD_CONFLICT', 'page')])
                    self.assertNotIn('page', row)
                    self.assertNotIn('page', item)
                else:
                    self.assertEqual((row.get('page', ''), item.get('page', '')), (expected, expected))
                    self.assertEqual(data['warnings'], [])

    def test_legacy_ris_merge_retains_extra_fields_and_stops_on_volume_conflict(self):
        bib = self.put('one.bib', '@book{x,title={合成},doi={10.5555/a}}')
        ris = self.put('two.ris', ''.join(f'TY  - BOOK\nTI  - 合成\nDO  - 10.5555/a\nVL  - {n}\nAU  - 甲;乙\nER  -\n' for n in (7, 8)))
        data = self.library([bib, ris], '--zotero')
        self.assertEqual([len(r['provenance']) for r in data['records']], [2, 1])
        self.assertEqual([r['volume'] for r in data['records']], ['7', '8'])
        self.assertEqual(data['warnings'][0]['fields'], ['volume'])
        item = json.loads((self.root / 'out/zotero.csl.json').read_bytes())[0]
        self.assertEqual((item['type'], item['volume'], item['author']), ('book', '7', [{'literal': '甲'}, {'literal': '乙'}]))

    def test_ris_bibtex_conflicts_keep_each_source_and_its_csl_fields(self):
        ris = self.put('one.ris', 'TY  - JOUR\nTI  - 合成\nDO  - 10.5555/a\nVL  - 7\nAU  - 甲\nAU  - 乙\nER  -\n')
        for field, volume, coauthor in [('volume', '8', '乙'), ('authors', '7', '丙'), ('same', '7', '乙')]:
            bib = self.put('two.bib', '@article{x,title={合成},doi={10.5555/a},volume=' + volume + ',author={甲 and ' + coauthor + '}}')
            for paths in ([ris, bib], [bib, ris]):
                name = field + paths[0].stem
                with self.subTest(case=name):
                    data = self.library(paths, '--zotero', name=name)
                    rows = data['records']
                    items = json.loads((self.root / name / 'zotero.csl.json').read_bytes())
                    self.assertEqual([p['path'] for r in rows for p in r['provenance']], list(map(str, paths)))
                    self.assertEqual([item['id'] for item in items], [r['id'] for r in rows])
                    if field == 'same':
                        self.assertEqual((len(rows), len(data['merges']), data['warnings']), (1, 1, []))
                        continue
                    self.assertEqual((len(rows), data['merges']), (2, []))
                    warning = next(w for w in data['warnings'] if w['code'] == 'IDENTIFIER_CONFLICT')
                    self.assertEqual(warning['fields'], [field])
                    actual = {r['provenance'][0]['format']: (item['volume'], [a['literal'] for a in item['author']])
                              for r, item in zip(rows, items)}
                    self.assertEqual(actual, {'ris': ('7', ['甲', '乙']), 'bibtex': (volume, ['甲', coauthor])})

    def test_bibtex_number_and_ris_issue_must_agree_before_merging(self):
        ris = self.put('one.ris', 'TY  - JOUR\nTI  - 合成\nDO  - 10.5555/a\nIS  - 3\nER  -\n')
        for number in ('3', '4'):
            bib = self.put('two.bib', '@article{x,title={合成},doi={10.5555/a},number=' + number + '}')
            for paths in ([ris, bib], [bib, ris]):
                name = number + paths[0].stem
                with self.subTest(case=name):
                    data = self.library(paths, '--zotero', name=name)
                    items = json.loads((self.root / name / 'zotero.csl.json').read_bytes())
                    if number == '3':
                        self.assertEqual((len(data['merges']), data['warnings']), (1, []))
                        self.assertEqual([i['issue'] for i in items], ['3'])
                        continue
                    self.assertEqual((len(data['records']), data['merges']), (2, []))
                    self.assertEqual(data['warnings'][0]['code'], 'IDENTIFIER_CONFLICT')
                    self.assertEqual(data['warnings'][0]['fields'], ['issue'])
                    self.assertEqual({r['provenance'][0]['format']: i['issue'] for r, i in zip(data['records'], items)},
                                     {'ris': '3', 'bibtex': '4'})

    def test_nbib_coauthor_conflict_keeps_each_byline_in_both_input_orders(self):
        for tag in ('AU', 'FAU'):
            base = f'PMID- 123\nTI  - 合成\nAID - 10.5555/a [doi]\n{tag} - 甲\n{tag} - '
            one = self.put('one.nbib', base + '乙\n')
            for coauthor in ('乙', '丙'):
                two = self.put('two.nbib', base + coauthor + '\n')
                for paths in ([one, two], [two, one]):
                    name = tag + coauthor + paths[0].stem
                    with self.subTest(case=name):
                        data = self.library(paths, '--zotero', name=name)
                        items = json.loads((self.root / name / 'zotero.csl.json').read_bytes())
                        bylines = [[a['literal'] for a in i['author']] for i in items]
                        if coauthor == '乙':
                            self.assertEqual((bylines, len(data['merges']), data['warnings']), ([['甲', '乙']], 1, []))
                            continue
                        self.assertEqual(bylines, [['甲', '乙' if p == one else '丙'] for p in paths])
                        self.assertEqual(data['merges'], [])
                        self.assertEqual([r['provenance'][0]['path'] for r in data['records']], list(map(str, paths)))
                        self.assertEqual(data['warnings'][0]['code'], 'IDENTIFIER_CONFLICT')
                        self.assertEqual(data['warnings'][0]['fields'], ['authors'])

    def test_nbib_conflicting_explicit_dois_never_enter_identity_or_csl(self):
        for n, (first, second, other) in enumerate([('AID', 'LID', 'a'), ('AID', 'LID', 'b'),
                                                     ('AID', 'AID', 'b'), ('LID', 'LID', 'b')]):
            with self.subTest(tags=(first, second), other=other):
                path = self.put('keys.nbib', f'PMID- 123\nTI  - 合成\nAID - 123 [pii]\n{first} - 10.5555/A [doi]\n'
                                             f'{second} - https://doi.org/10.5555/{other} [doi]\n')
                data = self.library([path], '--zotero', name=str(n))
                folder = self.root / str(n)
                row = data['records'][0]
                batch = verify.read_references((folder / data['batches'][0]).read_bytes(), '.json')[0]
                item = json.loads((folder / 'zotero.csl.json').read_bytes())[0]
                self.assertIn('10.5555/A [doi]', row['provenance'][0]['raw_fields'][first])
                self.assertIn(f'https://doi.org/10.5555/{other} [doi]', row['provenance'][0]['raw_fields'][second])
                if other == 'a':
                    self.assertEqual((row['doi'], batch['doi'], item['DOI']), ('10.5555/a',) * 3)
                    self.assertEqual(data['warnings'], [])
                else:
                    self.assertEqual((row['doi'], batch['doi'], batch['pmid']), ('', '', '123'))
                    self.assertNotIn('DOI', item)
                    self.assertEqual([(w['code'], w['field']) for w in data['warnings']], [('FIELD_CONFLICT', 'doi')])

    def test_refworks_optional_and_lowercase_tags_preserve_source_and_pages(self):
        path = self.put('records.txt', 'RT Journal Article\nT1 合成条目\nA1 甲\nAD \nJF 期刊\nYR 2026\nvo 12\nIS 2\nOP 20-23\n')
        data = self.library([path], '--source', 'wanfang', '--zotero')
        self.assertEqual(data['records'][0]['provenance'][0]['raw_fields']['AD'], [''])
        item = json.loads((self.root / 'out/zotero.csl.json').read_bytes())[0]
        self.assertEqual((item['volume'], item['issue'], item['page']), ('12', '2', '20-23'))

    def test_invalid_columns_binary_and_too_long_fields_leave_no_output(self):
        for number, (name, text) in enumerate((('bad.csv', '题名,题名\n甲,乙'), ('bad.csv', '题名,作者\n甲,乙,丙'),
                                                ('bad.csv', '未知,另一列\n甲,乙'), ('bad.txt', '杂项：无题录'),
                                                ('bad.csv', b'\xff\x00\xff'), ('bad.csv', '题名\n' + '甲' * 4001))):
            with self.subTest(case=number):
                self.library([self.put(name, text)], name=str(number), expected=2)
                self.assertFalse((self.root / str(number)).exists())

    def test_zotero_csl_local_roundtrip_excludes_private_notes_and_attachments(self):
        item = {'id': 'local-item', 'type': 'article-journal', 'title': '合成题名', 'container-title': '示例期刊',
                'author': [{'family': 'Example', 'given': 'A'}, {'literal': '协作组'}],
                'issued': {'date-parts': [[2024, 10, 8]]}, 'DOI': 'https://doi.org/10.5555/EX', 'PMID': '123456',
                'volume': '4', 'issue': '2', 'page': '8-10', 'note': '不应导出', 'URL': 'https://example.invalid/private'}
        path = self.put('条目.json', [item])
        result = self.library([path], '--source', 'zotero', '--zotero')
        row = result['records'][0]
        self.assertEqual(row['provenance'][0]['raw_fields'], item)
        self.assertEqual((row['first_author'], row['year'], row['doi']), ('Example', '2024', '10.5555/ex'))
        exported = self.root / 'out/zotero.csl.json'
        csl = json.loads(exported.read_bytes())[0]
        self.assertEqual(csl['author'], item['author'])
        self.assertEqual(csl['issued'], item['issued'])
        self.assertEqual((csl['volume'], csl['issue'], csl['page']), ('4', '2', '8-10'))
        self.assertNotIn('URL', csl)
        self.assertNotIn('note', csl)
        self.assertEqual(csl['id'], 'R000001')
        again = self.library([exported], name='again')['records'][0]
        for field in ('first_author', 'title', 'year', 'doi', 'pmid', 'journal'):
            self.assertEqual(again[field], row[field])
        self.library([path], '--zotero', expected=2)
        self.assertEqual(json.loads(exported.read_bytes())[0], csl)

    def test_chinese_to_zotero_keeps_authors_and_hundred_row_batch_contract(self):
        data = '题名,作者,年份,刊名\n' + ''.join(f'合成{i},甲;乙,2024,合成刊\n' for i in range(101))
        result = self.library([self.put('data.csv', data, 'gbk')], '--encoding', 'gbk', '--zotero')
        csl = json.loads((self.root / 'out/zotero.csl.json').read_bytes())
        self.assertEqual(len(csl), 101)
        self.assertEqual(csl[0]['author'], [{'literal': '甲'}, {'literal': '乙'}])
        self.assertEqual(csl[0]['issued'], {'date-parts': [[2024]]})
        self.assertEqual(csl[0]['container-title'], '合成刊')
        self.assertEqual([len(verify.read_references((self.root / 'out' / name).read_bytes(), '.json'))
                          for name in result['batches']], [100, 1])

    def test_invalid_zotero_data_is_not_reinterpreted_as_a_library(self):
        for index, value in enumerate(({'references': []}, [{'title': 'X', 'author': 'one'}],
                                       '[{"title":"X","title":"Y","type":"article"}]',
                                       [{'type': 'article', 'title': 'X', 'issued': {'date-parts': [[]]}}])):
            with self.subTest(index=index):
                self.library([self.put('items.json', value)], name=str(index), expected=2)
                self.assertFalse((self.root / str(index)).exists())

    def manifest(self, provider, document, rows):
        refs = self.put('references.json', {'schema_version': '1.0', 'references': rows})
        saved = self.put('saved.json', document)
        artifacts = [{'id': key, 'path': p.name, 'version': 'v1', 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
                     for key, p in [('batch', refs), ('saved', saved)]]
        return self.put('manifest.json', {'artifacts': artifacts, 'roles': {'references': 'batch', provider: 'saved'}})

    def check(self, manifest, expected=0, *flags):
        output = io.StringIO()
        args = [str(manifest), '--root', str(self.root), '--report', 'report.json', '--record', 'record.json', '--check-id', 'test', *flags]
        with patch.object(verify, 'HttpTransport', side_effect=AssertionError('network forbidden')), redirect_stdout(output):
            code = verify.main(args)
        self.assertEqual(code, expected, output.getvalue())
        if code == 2:
            self.assertFalse((self.root / 'record.json').exists())
            return
        report = (self.root / 'report.json').read_bytes()
        record = json.loads((self.root / 'record.json').read_bytes())['checks'][0]
        self.assertEqual(record['report']['sha256'], hashlib.sha256(report).hexdigest())
        self.assertEqual({item['artifact_id'] for item in record['inputs']}, {'batch', 'saved'})
        data = json.loads(report)
        self.assertEqual((data['mode'], data['network_requests']), ('offline', 0))
        self.assertEqual(data['records'][0]['claim_support']['status'], 'not_assessed')
        self.assertEqual(data['records'][0]['access_scope'], 'metadata_only')
        return data

    def test_openalex_matches_by_identifier_not_position_and_records_retraction(self):
        row = {'id': 'R1', 'title': 'Synthetic', 'doi': '10.5555/Study', 'pmid': '123456',
               'first_author': '甲', 'journal': '刊', 'year': '2024'}
        work = {'title': 'Synthetic', 'ids': {'doi': 'https://doi.org/10.5555/study', 'pmid': 'https://pubmed.ncbi.nlm.nih.gov/123456/'},
                'publication_year': 2024, 'authorships': [{'author': {'display_name': '甲'}}],
                'primary_location': {'source': {'display_name': '刊'}}, 'is_retracted': True}
        doc = {'results': [{'title': 'Synthetic', 'doi': '10.5555/different'}, work]}
        result = self.check(self.manifest('openalex', doc, [row]), 4)
        record = result['records'][0]
        self.assertEqual(record['identity_status'], 'matched')
        self.assertEqual(record['source']['provider'], 'openalex')
        self.assertEqual(record['source']['artifact_id'], 'saved')
        self.assertEqual(record['source']['record_number'], 2)
        self.assertEqual(record['attempts'], [])
        self.assertEqual(record['evidence_mode'], 'offline_export')
        self.assertEqual(result['integrity_status'], 'retraction_alert')

    def test_europe_pmc_medical_id_only_and_local_differences(self):
        rows = [{'id': 'A', 'pmid': '111', 'title': '甲', 'first_author': 'Example A', 'year': '2024', 'journal': 'Synthetic'},
                {'id': 'B', 'doi': '10.5555/b', 'title': '乙'}, {'id': 'C', 'pmid': '333', 'title': '丙'}]
        doc = {'resultList': {'result': [{'source': 'MED', 'id': '111', 'title': '甲', 'pubYear': '2024', 'journalTitle': 'Synthetic', 'authorString': 'Example A, Demo B.'},
                                        {'doi': '10.5555/b', 'title': '不同题名'}, {'source': 'PPR', 'id': '333', 'title': '丙'}]}}
        data = self.check(self.manifest('europepmc', doc, rows), 1)
        a, b, c = data['records']
        self.assertEqual(a['identity_status'], 'matched')
        self.assertEqual(b['differences'][0]['field'], 'title')
        self.assertEqual(c['identity_status'], 'unverified')
        self.assertEqual(c['reason'], 'identifier_not_in_export')

    def test_swapped_provider_cannot_hide_an_explicit_retraction(self):
        row = {'id': 'R', 'title': '合成', 'doi': '10.5555/a'}
        for provider, wrong, flags in [('openalex', 'europepmc', {'is_retracted': True}),
                                       ('europepmc', 'openalex', {'source': 'MED', 'pubTypeList': {'pubType': ['Retracted Publication']}})]:
            value = {'title': '合成', 'doi': '10.5555/a', **flags}
            correct = verify.verify([row], verify.SavedExport(provider, 'saved', [value]))
            self.assertEqual((correct['conclusion'], correct['integrity_status']), ('matched', 'retraction_alert'))
            wrapped = {'results': [value]} if wrong == 'openalex' else {'resultList': {'result': [value]}}
            for doc in ([value], wrapped):
                with self.subTest(provider=wrong, doc=doc), self.assertRaises(ValueError):
                    verify.SavedExport(wrong, 'saved', doc)

    def test_unwrapped_export_must_identify_each_source_independently(self):
        target = {'title': 'Target', 'doi': '10.5555/target'}
        for provider, flags in [('openalex', {'is_retracted': True}), ('europepmc', {'pubType': 'Retracted Publication'})]:
            other = {'title': 'Other', 'doi': '10.5555/other', **flags}
            for values in ([target, other], [other, target]):
                with self.subTest(provider=provider, first=values[0]['title']):
                    wrapped = {'results': values} if provider == 'openalex' else {'resultList': {'result': values}}
                    result = verify.verify([dict(target, id='R')], verify.SavedExport(provider, 'saved', wrapped))
                    self.assertEqual((result['conclusion'], result['retraction_alerts']), ('matched', []))
                    with self.assertRaises(ValueError):
                        verify.SavedExport(provider, 'saved', values)

    def test_unknown_or_mixed_export_format_and_malformed_notices_are_rejected(self):
        value = {'title': '合成', 'doi': '10.5555/a'}
        for provider, doc in [('openalex', value), ('openalex', [value]), ('europepmc', [value]),
                              ('openalex', [dict(value, is_retracted=False), dict(value, pubType='Retracted Publication')]),
                              ('openalex', [dict(value, is_retracted='true')]),
                              ('europepmc', [dict(value, source='MED', pubTypeList={'pubType': [123]})]),
                              ('europepmc', [dict(value, source='MED', pubType={'type': 'Retracted Publication'})])]:
            with self.subTest(provider=provider, doc=doc), self.assertRaises(ValueError):
                verify.SavedExport(provider, 'saved', doc)

    def test_europe_pmc_publication_types_distinguish_originals_notices_and_concerns(self):
        cases = [({'pubType': 'Journal Article'}, 'no_notice_in_record', None),
                 ({'pubTypeList': {'pubType': ['Retracted Publication']}}, 'retracted', None),
                 ({'pubType': 'Journal Article; Retracted Publication'}, 'retracted', None),
                 ({'pubTypeList': {'pubType': ['Journal Article', 'Retraction of Publication']}}, 'is_update_notice_itself', 'retraction'),
                 ({'pubType': ['Journal Article; Expression Of Concern']}, 'expression_of_concern', None),
                 ({'pubTypeList': {'pubType': 'Review; Published Erratum'}}, 'is_update_notice_itself', 'erratum'),
                 ({'pubType': 'Journal Article', 'pubTypeList': {'pubType': ['Corrected and Republished Article']}}, 'erratum_noted', None),
                 ({'pubType': ['Erratum']}, 'erratum_noted', None)]
        rows = [{'id': str(i), 'title': '合成', 'pmid': str(i)} for i in range(1, len(cases) + 1)]
        items = [{'title': '合成', 'source': 'MED', 'id': row['pmid'], **fields} for row, (fields, _, _) in zip(rows, cases)]
        report = self.check(self.manifest('europepmc', {'resultList': {'result': items}}, rows), 4)
        self.assertEqual(report['conclusion'], 'matched')
        for record, (fields, status, update_kind) in zip(report['records'], cases):
            with self.subTest(fields=fields):
                self.assertEqual(record['retraction_status'], status)
                if update_kind:
                    self.assertEqual(record['publication_notices'][0]['update_kind'], update_kind)
        self.assertEqual(len(report['retraction_alerts']), len(cases) - 1)

    def test_ambiguous_notices_are_attributed_to_candidates_not_the_cited_paper(self):
        target = {'doi': '10.5555/target', 'title': 'Target'}
        for provider, values, expected in [
                ('openalex', [dict(target, is_retracted=False), dict(target, is_retracted=True)], [(2, 'retraction')]),
                ('europepmc', [dict(target, pubType='Retraction of Publication'), dict(target, pubType='Journal Article'),
                               dict(target, pubTypeList={'pubType': ['Retracted Publication']})],
                 [(1, 'is_update_notice_itself'), (3, 'retraction')])]:
            with self.subTest(provider=provider):
                report = verify.verify([dict(target, id='R')], verify.SavedExport(provider, 'saved', values))
                item = report['records'][0]
                self.assertEqual((report['conclusion'], item['identity_status'], item['reason']),
                                 ('unverified', 'unverified', 'ambiguous_identifier'))
                self.assertEqual(item['source']['candidate_records'], list(range(1, len(values) + 1)))
                self.assertEqual(report['integrity_status'], 'candidate_notice')
                self.assertNotEqual(item.get('retraction_status'), 'retracted')
                notices = item['publication_notices']
                self.assertEqual([(n['candidate_record_number'], n['kind']) for n in notices], expected)
                self.assertEqual(report['retraction_alerts'], [{'id': 'R', 'retraction_status': 'candidate_notice', 'notices': notices}])

    def test_invalid_pmid_preserves_candidate_notices_from_valid_doi_only(self):
        target = {'title': '合成', 'doi': '10.5555/a'}
        for provider, clean, alert in [('openalex', {'is_retracted': False}, {'is_retracted': True}),
                                       ('europepmc', {'pubType': 'Journal Article'}, {'pubType': 'Retracted Publication'})]:
            saved = verify.SavedExport(provider, 'saved', [dict(target, **clean), dict(target, **alert),
                                                           dict(target, doi='10.5555/b', pmid='N/A', **alert)])
            for pmid, reason in [('', 'ambiguous_identifier'), ('N/A', 'invalid_pmid')]:
                with self.subTest(provider=provider, pmid=pmid):
                    report = verify.verify([dict(target, id='R', pmid=pmid)], saved)
                    row = report['records'][0]
                    self.assertEqual((report['conclusion'], row['identity_status'], row['reason']),
                                     ('unverified', 'unverified', reason))
                    self.assertEqual(row['source'].get('candidate_records'), [1, 2])
                    self.assertNotIn('record_number', row['source'])
                    self.assertEqual((report['integrity_status'], row['retraction_status']), ('candidate_notice',) * 2)
                    notices = row['publication_notices']
                    self.assertEqual([(n['candidate_record_number'], n['kind']) for n in notices], [(2, 'retraction')])
                    self.assertEqual(report['retraction_alerts'], [{'id': 'R', 'retraction_status': 'candidate_notice', 'notices': notices}])
                    self.assertEqual(report['network_requests'], 0)

    def test_ambiguous_identifiers_missing_title_and_missing_identifier_do_not_pass(self):
        rows = [{'id': 'A', 'doi': '10.5555/x', 'pmid': '222', 'title': 'Example'},
                {'id': 'B', 'doi': '10.5555/x', 'title': ''}, {'id': 'C', 'title': 'Example'},
                {'id': 'D', 'doi': '10.5555/invalid?query=1', 'title': 'Example'}]
        doc = [{'doi': '10.5555/x', 'title': 'Example'}, {'ids': {'pmid': '222'}, 'title': 'Example'},
               {'doi': '10.5555/invalid?query=1', 'title': 'Example'}]
        report = self.check(self.manifest('openalex', {'results': doc}, rows), 3)
        self.assertEqual(report['retraction_alerts'], [])
        items = report['records']
        self.assertEqual([r['identity_status'] for r in items], ['unverified'] * 4)
        self.assertEqual(items[0]['source']['candidate_records'], [1, 2])
        self.assertEqual(items[0]['reason'], 'ambiguous_identifier')
        self.assertIn('title', items[1]['missing_fields'])
        self.assertEqual(items[2]['reason'], 'identifier_missing')
        self.assertEqual(items[3]['reason'], 'invalid_doi')

    def test_saved_export_cannot_be_mixed_with_online_or_unbound_artifacts(self):
        manifest = self.manifest('openalex', {'results': []}, [{'id': 'R', 'title': '合成'}])
        self.check(manifest, 2, '--online')
        doc = json.loads(manifest.read_bytes())
        doc['roles']['responses'] = 'saved'
        self.check(self.put('mixed.json', doc), 2)
        self.put('saved.json', {'results': [{'doi': '10.5555/test'}]})
        self.check(manifest, 2)

    def test_broken_export_or_inconsistent_aliases_are_not_a_match(self):
        for provider, doc in [('openalex', {'error': 'not a work'}), ('europepmc', {'resultList': {}}),
                              ('openalex', {'doi': '10.5555/a', 'ids': {'doi': '10.5555/b'}, 'title': '合成'}),
                              ('europepmc', {'resultList': {'result': [{'source': 'MED', 'id': '111', 'pmid': '222'}]}})]:
            with self.subTest(provider=provider, doc=doc):
                self.check(self.manifest(provider, doc, [{'id': 'R', 'title': '合成', 'doi': '10.5555/a'}]), 2)


if __name__ == '__main__':
    unittest.main()
