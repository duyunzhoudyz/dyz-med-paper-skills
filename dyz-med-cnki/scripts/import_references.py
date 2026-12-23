#!/usr/bin/env python3
"""Import local bibliography exports; preserve provenance and emit <=100-row identity batches."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tagged(text, nbib=False):
    records, fields, key = [], {}, None
    pattern = r'^([A-Z0-9]{2,4})\s*-\s?(.*)$' if nbib else r'^([A-Z0-9]{2})  - ?(.*)$'
    for line in text.splitlines():
        m = re.match(pattern, line)
        if m:
            tag, value = m.groups()
            if (nbib and tag == 'PMID' and fields) or (not nbib and tag == 'TY' and fields):
                if not nbib:
                    raise ValueError('RIS record missing ER terminator')
                records.append(fields)
                fields = {}
            if tag == 'ER':
                records.append(fields)
                fields, key = {}, None
                continue
            fields.setdefault(tag, []).append(value.strip())
            key = tag
        elif line.strip() and key and line[:1].isspace():
            fields[key][-1] += ' ' + line.strip()
        elif line.strip():
            raise ValueError('Unrecognized tagged record line')
    if fields:
        if not nbib:
            raise ValueError('RIS record missing ER terminator')
        records.append(fields)
    return records


def bibtex(text):
    """Bounded literal BibTeX parser; reject macros/concatenation rather than corrupt values."""
    records, pos = [], 0
    while pos < len(text):
        m = re.search(r'@([A-Za-z]+)\s*\{', text[pos:])
        if not m:
            break
        kind = m[1].lower()
        start = pos + m.end()
        depth, quoted, escaped, end = 1, False, False, start
        for end in range(start, len(text)):
            char = text[end]
            if escaped:
                escaped = False
                continue
            if char == '\\':
                escaped = True
                continue
            if char == '"' and depth == 1:
                quoted = not quoted
            if not quoted:
                depth += (char == '{') - (char == '}')
            if depth == 0:
                break
        if depth:
            raise ValueError('Unclosed BibTeX entry')
        body, pos = text[start:end], end + 1
        if kind == 'comment':
            continue
        if kind in {'string', 'preamble'}:
            raise ValueError('BibTeX macros/preamble unsupported; export literal fields')
        if ',' not in body:
            raise ValueError('BibTeX entry lacks fields')
        citekey, body = body.split(',', 1)
        fields, cursor = {'citekey': [citekey.strip()]}, 0
        while cursor < len(body):
            while cursor < len(body) and (body[cursor].isspace() or body[cursor] == ','):
                cursor += 1
            if cursor == len(body):
                break
            field = re.match(r'([A-Za-z][A-Za-z0-9_-]*)\s*=\s*', body[cursor:])
            if not field:
                raise ValueError('Unsupported BibTeX field syntax')
            tag, cursor = field[1].lower(), cursor + field.end()
            if tag in fields:
                raise ValueError('Duplicate BibTeX field')
            begin = cursor
            if cursor < len(body) and body[cursor] in '{"':
                opener = body[cursor]
                cursor += 1
                begin, depth, escaped = cursor, 1, False
                while cursor < len(body):
                    ch = body[cursor]
                    if escaped:
                        escaped = False
                    elif ch == '\\':
                        escaped = True
                    elif opener == '{':
                        depth += (ch == '{') - (ch == '}')
                    elif ch == '"':
                        depth = 0
                    if not depth:
                        break
                    cursor += 1
                if depth:
                    raise ValueError('Unclosed BibTeX field')
                value = body[begin:cursor]
                cursor += 1
            else:
                while cursor < len(body) and body[cursor] != ',':
                    cursor += 1
                value = body[begin:cursor].strip()
                if not re.fullmatch(r'\d+', value):
                    raise ValueError('BibTeX string macros/concatenation unsupported')
            if body[cursor:].lstrip().startswith('#'):
                raise ValueError('BibTeX concatenation unsupported')
            fields[tag] = [' '.join(value.split())]
        records.append(fields)
    return records


def xml_records(text):
    if '<!ENTITY' in text.upper():
        raise ValueError('XML entity declarations unsupported')
    tree = ET.fromstring(text)
    records = []
    for article in tree.findall('.//PubmedArticle'):
        def value(path):
            node = article.find(path)
            return ''.join(node.itertext()).strip() if node is not None else ''
        author = article.find('.//AuthorList/Author')
        last = author.findtext('LastName', '') if author is not None else ''
        initials = author.findtext('Initials', '') if author is not None else ''
        doi = next((n.text or '' for n in article.findall('.//ArticleId') if n.get('IdType') == 'doi'), '')
        records.append({'TI': [value('.//ArticleTitle')], 'PMID': [value('.//MedlineCitation/PMID')],
                        'DO': [doi], 'AU': [(' '.join([last, initials])).strip()],
                        'JT': [value('.//Journal/Title')],
                        'DP': [value('.//JournalIssue/PubDate/Year') or value('.//JournalIssue/PubDate/MedlineDate')]})
    return records


def normalize_doi(value):
    return re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', value.strip(), flags=re.I).strip().lower()


def normalize(fields, *, conflicts=None):
    def pick(*keys):
        return next((fields[k][0].strip() for k in keys if fields.get(k) and fields[k][0].strip()), '')
    values = [*fields.get('DO', []), *fields.get('doi', [])]
    values.extend(v[:-5] for tag in ('AID', 'LID') for v in fields.get(tag, []) if v.lower().endswith('[doi]'))
    dois = {normalize_doi(v) for v in values if v.strip()}
    if len(dois) > 1 and conflicts is not None:
        conflicts.append('doi')
    doi = dois.pop() if len(dois) == 1 else ''
    year = re.search(r'\b(\d{4})\b', pick('PY', 'Y1', 'DP', 'year'))
    author = pick('AU', 'A1', 'FAU', 'author').split(' and ')[0]
    return {'title': pick('TI', 'T1', 'title'), 'doi': doi, 'pmid': pick('PMID', 'pmid'),
            'year': year[1] if year else '', 'first_author': author, 'journal': pick('JO', 'JF', 'T2', 'JT', 'TA', 'journal')}


def title_key(title):
    # Formatting braces/punctuation affect neither the candidate warning nor
    # identifier conflict comparison. Preserve the original title/raw fields.
    return re.sub(r'\W', '', unicodedata.normalize('NFKC', title)).casefold()


IDENTITY = ('title', 'doi', 'pmid', 'year', 'first_author', 'journal')
MERGE_FIELDS = (*IDENTITY, 'type', 'volume', 'issue', 'page', 'authors')
LEGACY_FORMATS = {'ris', 'bibtex', 'nbib', 'pubmed_xml'}
SOURCES = ('cnki', 'wanfang', 'vip', 'zotero')
ENCODINGS = ('auto', 'utf-8', 'utf-8-sig', 'utf-16', 'gb18030', 'gbk')


def label(key):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', key)).casefold()


# Accession numbers, database names and links are not PMIDs, journals or DOIs.
ALIASES = {label(alias): target for target, aliases in {
    'title': ('题名', '标题', '篇名', '文献题名', '中文题名', '中文篇名', 'Title-题名', 'Title', 'TI', 'T1', '%T'),
    'first_author': ('作者', '作者姓名', '第一作者', 'Author-作者', 'Author', 'Authors', 'First Author', 'AU', 'A1', '%A'),
    'journal': ('刊名', '期刊', '期刊名', '期刊名称', '来源期刊', '文献来源', '来源', '中文刊名', 'Source-文献来源',
                'Source', 'Journal', 'Journal Title', 'Publication Title', 'JO', 'JF', 'T2', 'JT', 'TA', '%J'),
    'year': ('年', '年份', '发表年份', '发表年', '出版年', '出版年份', '出版日期', '发表日期', '发表时间', '年,卷(期)',
             'Year-年', 'PubTime-发表时间', 'Year', 'Publication Year', 'PubTime', 'Date', 'PY', 'YR', 'Y1', 'DP', '%D'),
    'doi': ('DOI', 'DOI-DOI', '数字对象标识符', 'DO', '%R'),
    'pmid': ('PMID', 'PubMed ID'),
    'volume': ('卷', '卷号', 'Roll-卷', 'Volume', 'VL', 'VO', '%V'),
    'issue': ('期', '期号', 'Period-期', 'Issue', 'IS', '%N'),
    'page': ('页码', '页码范围', 'Page-页码', 'Pages', 'Page', 'OP', '%P'),
    'type': ('文献类型', 'Reference Type', 'Item Type', 'RT', 'TY', '%0'),
}.items() for alias in aliases}


def decode_export(data, encoding):
    if encoding == 'auto':
        if data.startswith((b'\xff\xfe', b'\xfe\xff')):
            encoding = 'utf-16'
        elif data.startswith(b'\xef\xbb\xbf'):
            encoding = 'utf-8-sig'
        else:
            try:
                return data.decode('utf-8'), 'utf-8'
            except UnicodeDecodeError:
                encoding = 'gb18030'
    return data.decode(encoding).removeprefix('\ufeff'), encoding


def table_records(text, delimiter):
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=delimiter, strict=True)
    keys = next(reader, [])
    labels = {label(k) for k in keys}
    if not keys or '' in labels or len(labels) != len(keys):
        raise ValueError('Empty or duplicate column name')
    rows = []
    for values in reader:
        if not values:
            continue
        if len(values) != len(keys):
            raise ValueError(f'Column count mismatch at line {reader.line_num}')
        rows.append({key: [value] for key, value in zip(keys, values)})
    return rows


def label_records(text):
    """Read CNKI labels, NoteExpress, RefWorks, EndNote and Chinese key/value records."""
    rows, fields, prior = [], {}, None
    starts = {'srcdatabase-来源库', 'datatype', 'referencetype', 'rt', '%0'}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            if fields:
                rows.append(fields)
                fields, prior = {}, None
            continue
        match = re.match(r'^(?:【([^】]+)】|\{([^}]+)\})\s*[:：]?\s*(.*)$', line.strip())
        if match:
            key, value = match[1] or match[2], match[3]
        else:
            match = re.match(r'^(%\S|[A-Za-z][A-Za-z0-9])\s+(.*)$', line.lstrip()) or re.match(
                r'^([^:：]{1,80})\s*[:：]\s*(.*)$', line.strip())
            if not match:
                if prior and line[:1].isspace():
                    fields[prior][-1] += '\n' + line.strip()
                    continue
                raise ValueError(f'Unrecognized bibliography label at line {number}')
            key, value = match.groups()
        key = key.strip()
        if key in fields and (label(key) in starts or ALIASES.get(label(key)) == 'title'):
            rows.append(fields)
            fields = {}
        fields.setdefault(key, []).append(value)
        prior = key
    if fields:
        rows.append(fields)
    return rows


def author_names(values):
    return [name.strip() for value in values
            for name in re.split(r'[;；、，]|(?<=[\u3400-\u9fff]),| and ', value) if name.strip()]


def mapped_record(fields, *, ris=False, bibtex=False):
    mapping = {key: ALIASES[label(key)] for key in fields if label(key) in ALIASES}
    if bibtex and 'number' in fields:
        mapping['number'] = 'issue'
    if not {'title', 'doi', 'pmid'}.intersection(mapping.values()):
        raise ValueError('No recognized title, DOI or PMID column/label')
    values, bylines = {}, []
    for key, target in mapping.items():
        entries = [v.strip() for v in fields[key] if v.strip()]
        if target == 'first_author':
            entries = author_names(entries)
            # Compare the byline's first name with explicit first authors, never append them to the byline.
            if entries and label(key) not in {'第一作者', 'firstauthor'}:
                bylines.append(entries)
                entries = entries[:1]
        values.setdefault(target, []).extend(entries)
    row = dict.fromkeys(IDENTITY, '')
    conflicts = []
    for target, entries in values.items():
        if not entries:
            continue
        if target == 'doi':
            entries = [normalize_doi(v) for v in entries]
        elif target == 'year':
            entries = [m[0] for v in entries if (m := re.search(r'(?<!\d)[12]\d{3}(?!\d)', v))]
        if len(set(entries)) > 1:
            conflicts.append(target)
        elif entries:
            row[target] = entries[0]
    if ris and ('SP' in fields or 'EP' in fields):
        mapping.update({tag: 'page' for tag in ('SP', 'EP') if tag in fields})
        starts = {v for v in fields.get('SP', []) if v}
        ends = {v for v in fields.get('EP', []) if v}
        if 'page' in row:
            # A partial range may corroborate an existing page field, never replace it.
            pages = re.split(r'\s*[-–—]+\s*', row['page'], maxsplit=1)
            starts.add(pages[0])
            ends.add(pages[-1])
        if 'page' not in conflicts:
            if len(starts) > 1 or len(ends) > 1:
                row.pop('page', None)
                conflicts.append('page')
            elif starts and 'page' not in row:
                row['page'] = '-'.join((*starts, *ends))
    if row['first_author']:
        names = bylines[0] if bylines else [row['first_author']]
        if any(other != names for other in bylines):
            conflicts.append('authors')
            names = []
        row['authors'] = [{'literal': name} for name in names]
    if not any(row[k] for k in ('title', 'doi', 'pmid')) and not conflicts:
        raise ValueError('Record lacks a title and identifiers')
    return row, mapping, conflicts


CSL_FIELDS = {'title': 'title', 'DOI': 'doi', 'PMID': 'pmid', 'container-title': 'journal',
              'volume': 'volume', 'issue': 'issue', 'page': 'page', 'type': 'type'}


def csl_items(text):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Duplicate CSL JSON key')
        return result

    def reject(value):
        raise ValueError('Invalid CSL JSON number')

    items = json.loads(text, object_pairs_hook=unique, parse_constant=reject)
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError('Expected a Zotero CSL JSON array')
    return items


def csl_record(item):
    """Keep the full local source, but only exchange selected bibliographic fields."""
    row = dict.fromkeys(IDENTITY, '')
    mapping = {}
    for key, target in CSL_FIELDS.items():
        if key not in item:
            continue
        value = item[key]
        if key in ('volume', 'issue', 'page', 'PMID') and type(value) is int:
            value = str(value)
        if not isinstance(value, str):
            raise ValueError(f'Invalid CSL field: {key}')
        row[target], mapping[key] = value.strip(), target
    if not row.get('type') or not any(row[k] for k in ('title', 'doi', 'pmid')):
        raise ValueError('CSL item requires type and a title or identifier')
    row['doi'] = normalize_doi(row['doi'])
    authors = item.get('author', [])
    if not isinstance(authors, list):
        raise ValueError('Expected a CSL author array')
    if authors:
        row['authors'] = []
        for author in authors:
            if not isinstance(author, dict):
                raise ValueError('Invalid CSL author')
            names = {key: author[key] for key in ('family', 'given', 'literal', 'suffix',
                     'dropping-particle', 'non-dropping-particle') if key in author}
            if not all(isinstance(v, str) for v in names.values()) or not (names.get('family') or names.get('literal')):
                raise ValueError('CSL author requires family or literal')
            row['authors'].append(names)
        row['first_author'] = authors[0].get('family') or authors[0]['literal']
        mapping['author'] = 'first_author'
    if 'issued' in item:
        issued = item['issued']
        parts = issued.get('date-parts') if isinstance(issued, dict) else None
        if (not isinstance(parts, list) or not parts or any(not isinstance(part, list) or not 1 <= len(part) <= 3
                or any(type(v) is not int and not (isinstance(v, str) and v.isascii() and v.isdigit())
                       for v in part) for part in parts)):
            raise ValueError('Expected CSL issued.date-parts')
        row['issued'] = {'date-parts': parts}
        row['year'] = str(parts[0][0])
        mapping['issued'] = 'year'
    return row, mapping, []


def zotero_items(records):
    """Export CSL JSON, never raw fields, notes, URLs, attachments or source paths."""
    items = []
    types = {'journalarticle': 'article-journal', 'jour': 'article-journal', '期刊': 'article-journal', '期刊论文': 'article-journal',
             'book': 'book', 'thesis': 'thesis', '学位论文': 'thesis', 'conferencepaper': 'paper-conference'}
    for row in records:
        origin = row['provenance'][0]
        item = {key: row[target] for key, target in CSL_FIELDS.items() if row.get(target)}
        item['id'] = row['id']
        if origin['format'] != 'csl':
            item['type'] = types.get(label(row.get('type', '')), 'article-journal' if row['journal'] else 'article')
        if row.get('authors'):
            item['author'] = row['authors']
        # An empty byline marks a conflict; only legacy records without this field need a fallback.
        elif 'authors' not in row and row['first_author']:
            raw = origin['raw_fields']
            authors = raw.get('AU') or raw.get('A1') or raw.get('FAU') or raw.get('author') or [row['first_author']]
            item['author'] = [{'literal': name} for name in author_names(authors)]
        if row['year']:
            item['issued'] = row.get('issued') or {'date-parts': [[int(row['year'])]]}
        items.append(item)
    return items


def parse_export(text, suffix):
    if suffix == '.json':
        return 'csl', csl_items(text)
    if suffix == '.ris' or (suffix == '.txt' and text.startswith('TY  -')):
        return 'ris', tagged(text)
    if suffix in {'.bib', '.bibtex'}:
        return 'bibtex', bibtex(text)
    if suffix in {'.nbib', '.medline'}:
        return 'nbib', tagged(text, True)
    if suffix == '.xml':
        return 'pubmed_xml', xml_records(text)
    head = text.partition('\n')[0]
    if suffix in {'.csv', '.tsv'} or (suffix == '.txt' and '\t' in head and
                                      any(ALIASES.get(label(k)) == 'title' for k in head.split('\t'))):
        delimiter = '\t' if suffix == '.tsv' or '\t' in head else ','
        return 'table', table_records(text, delimiter)
    if suffix in {'.txt', '.net', '.enw', '.ref'}:
        return 'labels', label_records(text)
    raise ValueError('Supported formats: RIS, BibTeX, NBIB, PubMed XML, CSV, TSV, tagged text and CSL JSON')


def import_files(paths, *, source=None, encoding='auto'):
    if source not in (None, *SOURCES) or encoding not in ENCODINGS:
        raise ValueError('Unsupported source or encoding')
    records, warnings, inputs, merges = [], [], [], []
    identifiers, titles, mergeable = {}, set(), set()
    for path in paths:
        with path.open('rb') as handle:
            data = handle.read(20_000_001)
        if len(data) > 20_000_000:
            raise ValueError('Input exceeds 20 MB')
        text, codec = decode_export(data, encoding)
        if '\x00' in text:
            raise ValueError('Binary input or unsupported encoding')
        fmt, rows = parse_export(text, path.suffix.lower())
        if not rows:
            raise ValueError('No recognized records in ' + path.name)
        digest = sha(data)
        inputs.append({'path': str(path), 'sha256': digest, 'records': len(rows), 'format': fmt,
                       'source': source or 'local', 'encoding': codec})
        for index, fields in enumerate(rows, 1):
            origin = {'input_sha256': digest, 'record_number': index, 'raw_fields': fields,
                      'path': str(path), 'format': fmt, 'source': source or 'local'}
            if fmt in {'table', 'labels', 'ris', 'bibtex'}:
                row, origin['field_map'], conflicts = mapped_record(fields, ris=fmt == 'ris', bibtex=fmt == 'bibtex')
            elif fmt == 'csl':
                row, origin['field_map'], conflicts = csl_record(fields)
            else:
                conflicts = []
                row = normalize(fields, conflicts=conflicts)
                # NBIB lists authors in order; the XML reader only extracts the first author.
                if fmt == 'nbib':
                    names = author_names(fields.get('AU') or fields.get('A1') or fields.get('FAU') or [])
                    if names:
                        row['first_author'] = names[0]
                        row['authors'] = [{'literal': name} for name in names]
            if any(len(row[k]) > 4000 for k in IDENTITY):
                raise ValueError(f'Record {index}: identity field exceeds 4000 characters')
            locator = {'record': index, 'input_sha256': digest}
            for field in conflicts:
                warnings.append({'code': 'FIELD_CONFLICT', 'field': field, **locator})
            can_merge = not source and not conflicts and fmt in LEGACY_FORMATS
            matches = sorted({n for k in ('doi', 'pmid') if row[k] for n in identifiers.get((k, row[k]), [])})
            if matches:
                existing = records[matches[0]]
                candidates = [records[n]['id'] for n in matches]
                differences = [k for k in MERGE_FIELDS if row.get(k) and existing.get(k) and
                               (title_key(row[k]) != title_key(existing[k]) if k == 'title' else row[k] != existing[k])]
                if len(matches) > 1:
                    warnings.append({'code': 'AMBIGUOUS_IDENTIFIER_MERGE', 'candidate_ids': candidates, **locator})
                elif differences:
                    warnings.append({'code': 'IDENTIFIER_CONFLICT', 'fields': differences, 'candidate_ids': candidates, **locator})
                elif can_merge and matches[0] in mergeable:
                    # Keep the original RIS/BibTeX/NBIB/XML merge contract, with an explicit audit trail.
                    for key in MERGE_FIELDS:
                        if not existing.get(key) and row.get(key):
                            existing[key] = row[key]
                            if key in ('doi', 'pmid'):
                                identifiers.setdefault((key, row[key]), []).append(matches[0])
                    existing['provenance'].append(origin)
                    merges.append({'id': existing['id'], **locator})
                    titles.add((title_key(existing['title']), existing['year']))
                    continue
                else:
                    warnings.append({'code': 'DUPLICATE_IDENTIFIER_REVIEW', 'candidate_ids': candidates, **locator})
            row.update(id=f'R{len(records) + 1:06}', provenance=[origin], identity_status='unverified', access_status='imported_metadata')
            if not row['title']:
                warnings.append({'code': 'TITLE_MISSING', 'id': row['id']})
            key = title_key(row['title']), row['year']
            if row['title'] and key in titles:
                warnings.append({'code': 'POSSIBLE_DUPLICATE_REVIEW', 'id': row['id']})
            titles.add(key)
            for k in ('doi', 'pmid'):
                if row[k]:
                    identifiers.setdefault((k, row[k]), []).append(len(records))
            if can_merge:
                mergeable.add(len(records))
            records.append(row)
    return {'schema_version': '1.0', 'status': 'needs_review' if warnings else 'imported', 'merges': merges,
            'inputs': inputs, 'records': records, 'warnings': warnings, 'identity_verification': 'not_run'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path, nargs='+')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--source', choices=SOURCES, help='User-declared origin for all inputs; preserve each record')
    parser.add_argument('--encoding', choices=ENCODINGS, default='auto', type=str.lower)
    parser.add_argument('--zotero', action='store_true', help='Also write a local zotero.csl.json for import')
    args = parser.parse_args(argv)
    try:
        if args.output_dir.exists():
            raise ValueError('Output directory already exists')
        result = import_files(args.inputs, source=args.source, encoding=args.encoding)
        csl = zotero_items(result['records']) if args.zotero else None
        args.output_dir.mkdir(parents=True)
        if csl is not None:
            result['zotero_export'] = 'zotero.csl.json'
            (args.output_dir / result['zotero_export']).write_text(json.dumps(csl, ensure_ascii=False, indent=2), encoding='utf-8')
        result['batches'] = []
        for start in range(0, len(result['records']), 100):
            name = f'identity-batch-{start // 100 + 1:03}.json'
            rows = [{k: row[k] for k in ('id', *IDENTITY)}
                    for row in result['records'][start:start + 100]]
            (args.output_dir / name).write_text(json.dumps({'schema_version': '1.0', 'references': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
            result['batches'].append(name)
        (args.output_dir / 'library.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'status': result['status'], 'records': len(result['records']), 'batches': len(result['batches']),
                          'merges': len(result['merges']), 'warnings': len(result['warnings'])}))
        return 0
    except (OSError, ValueError, ET.ParseError, csv.Error) as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
