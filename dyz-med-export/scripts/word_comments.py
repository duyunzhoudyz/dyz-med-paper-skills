"""Inspect local Transitional DOCX comments without reserializing Word XML."""

from collections import Counter, defaultdict
from io import BytesIO
import re
from typing import NamedTuple
import xml.etree.ElementTree as ET
from xml.parsers import expat
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile


W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
ALTERNATE = '{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
REL = '{http://schemas.openxmlformats.org/package/2006/relationships}'
CT = '{http://schemas.openxmlformats.org/package/2006/content-types}'
DOC = 'word/document.xml'
COMMENTS = 'word/comments.xml'
STYLES = 'word/styles.xml'
HIDDEN = {W + name for name in ('vanish', 'specVanish', 'webHidden')}
OFF = ('0', 'false', 'off')
MARKERS = (W + 'commentRangeStart', W + 'commentRangeEnd', W + 'commentReference')
REVISION = {W + label for label in ('ins', 'del', 'moveFrom', 'moveTo', 'delText', 'cellIns', 'cellDel', 'cellMerge')}


class TextRun(NamedTuple):
    start: int
    end: int
    prefix: bytes
    text_tag: bytes
    text: bytes
    suffix: bytes


def parse_xml(raw):
    # Accept UTF-8 only so declarations, DTD checks and byte offsets refer to the same bytes.
    text = raw.decode('utf-8-sig')
    if ('\x00' in text or '<!DOCTYPE' in text or
            re.match(r'''<\?xml\s+[^?]*encoding\s*=\s*['"](?!utf-?8['"])''', text, re.I)):
        raise ValueError('仅处理无 DTD 的 UTF-8 XML')
    return ET.fromstring(raw)


def _package(raw):
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 2048 or sum(p.file_size for p in entries) > 64 * 1024**2:
            raise ValueError('DOCX 解压大小或部件数超限')
        parts = {}
        names = set()
        for item in entries:
            name = item.filename
            if (name.casefold() in names or item.orig_filename != name or ':' in name or '\\' in name
                    or any(x in ('', '.', '..') for x in name.rstrip('/').split('/'))
                    or item.flag_bits & 1 or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise ValueError('拒绝重复、异常路径、加密或不支持的 ZIP 部件')
            names.add(name.casefold())
            parts[name] = archive.read(item)
    if not {DOC, '[Content_Types].xml', '_rels/.rels'} <= parts.keys():
        raise ValueError('缺少 DOCX 主文档或包定义')
    return parts


def _package_limits(parts, trees):
    limits = []
    types = trees['[Content_Types].xml']
    doc_rels = trees.get('word/_rels/document.xml.rels', ())
    for name, kind, content, rels in [(DOC, 'officeDocument', 'document.main', trees['_rels/.rels']),
                                     (COMMENTS, 'comments', 'comments', doc_rels),
                                     (STYLES, 'styles', 'styles', doc_rels),
                                     ('word/settings.xml', 'settings', 'settings', doc_rels)]:
        links = [e for e in rels if e.tag == REL + 'Relationship' and e.get('Type') == R + kind]
        entries = [e.get('ContentType') for e in types if e.tag == CT + 'Override' and e.get('PartName') == '/' + name]
        if name not in parts and not links and not entries:
            continue
        relative = name if name == DOC else name[5:]
        if (name not in parts or len(links) != 1 or links[0].get('Target') not in (relative, '/' + name)
                or entries != ['application/vnd.openxmlformats-officedocument.wordprocessingml.' + content + '+xml']):
            limits.append(f'{name} 部件、关系或内容类型无法唯一核对')
    if any(n.lower().startswith(('_xmlsignatures/', 'word/embeddings/')) or n.lower().endswith('vbaproject.bin') for n in parts):
        limits.append('存在签名、宏或嵌入对象，不支持回写')
    settings = trees.get('word/settings.xml')
    if settings is not None and any(e.tag in (W + 'documentProtection', W + 'writeProtection') for e in settings.iter()):
        limits.append('文档包含编辑或写入保护')
    for name, root in trees.items():
        if not name.endswith('.rels'):
            continue
        ids = [link.get('Id') for link in root]
        if root.tag != REL + 'Relationships' or None in ids or len(set(ids)) != len(ids):
            limits.append('关系定义缺失或重复')
        if any(link.get('TargetMode', 'Internal') != 'Internal' for link in root):
            limits.append('存在外部关系，仅作本地只读定位')
    return limits


def _run_spans(raw, document, limits):
    # Word uses QName-valued attributes (e.g. mc:Ignorable); serializing the tree can break them.
    parser = expat.ParserCreate(namespace_separator='}')
    nodes = iter(document.iter())
    stack, offsets = [], {}

    def start(tag, attrs):
        element = next(nodes)
        stack.append(element)
        if len(stack) > 128:
            raise ValueError('DOCX 嵌套层数超限')
        if element.tag in (W + 'r', W + 't'):
            offsets[element] = [parser.CurrentByteIndex]

    def end(tag):
        element = stack.pop()
        if element in offsets:
            offsets[element].append(parser.CurrentByteIndex)

    # The new del/ins wrappers sit outside the old run and must inherit the same w prefix.
    def namespace(prefix, uri):
        if prefix == 'w' and (uri != W[1:-1] or stack):
            limits.append('正文的 w 命名空间不统一')

    parser.StartNamespaceDeclHandler = namespace
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(raw, True)
    return offsets


def _plain_run(raw, offsets, run):
    if run.tag != W + 'r' or [e.tag for e in run] not in ([W + 't'], [W + 'rPr', W + 't']):
        return None
    text = run[-1]
    if len(text) or not (text.text or '').strip() or any(c in text.text for c in '\t\r\n'):
        return None
    start, last = offsets[run]
    t_start, t_last = offsets[text]
    end = raw.index(b'>', last) + 1
    opening = raw[t_start:raw.index(b'>', t_start) + 1]
    if (not raw.startswith(b'</w:r>', last) or not raw.startswith(b'</w:t>', t_last)
            or not re.fullmatch(rb'<w:t(?:\s+xml:space\s*=\s*[\'"]preserve[\'"])?\s*>', opening)
            or b'<!' in raw[start:end] or b'<?' in raw[start:end]):
        return None
    return TextRun(start, end, raw[start:t_start], opening, raw[t_start + len(opening):t_last],
                   raw[t_last + len(b'</w:t>'):end])


def _visibility_limit(node):
    for e in node.iter():
        if e.tag == ALTERNATE:
            return '选区格式含兼容分支，无法核实文字是否可见'
        if e.tag in HIDDEN and e.get(W + 'val') not in OFF:
            return '选区含隐藏文字设置'
        # A style's own w:hidden hides it in the UI, not the document text.
        if e.tag == W + 'trPr' and any(h.get(W + 'val') not in OFF for h in e.findall(W + 'hidden')):
            return '选区所在行含隐藏设置'
    return None


def _style_checker(root):
    # Only follow styles applicable to this selection; unrelated hidden styles may coexist.
    definitions, defaults = defaultdict(list), defaultdict(list)
    default_limit = None
    for style in root:
        if style.tag in (W + 'docDefaults', ALTERNATE):
            default_limit = default_limit or _visibility_limit(style)
        if style.tag != W + 'style':
            continue
        name = style.get(W + 'styleId')
        definitions[name].append(style)
        default = style.get(W + 'default', '0')
        if default not in OFF:
            defaults[style.get(W + 'type')].append(name if default in ('1', 'true', 'on') else None)
    unknown = '选区样式或继承关系无法唯一核实'

    def check_refs(refs, kind):
        seen = set()
        while refs:
            name = refs[0]
            if len(refs) != 1 or not name or name in seen or len(definitions.get(name, ())) != 1:
                return unknown
            style = definitions[name][0]
            if style.get(W + 'type') != kind:
                return unknown
            # Toggle overrides and conditional table formatting cannot prove visibility.
            if reason := _visibility_limit(style):
                return reason
            seen.add(name)
            refs = [e.get(W + 'val') for e in style.findall(W + 'basedOn')]
        return None

    # Document defaults may reference a style declared later in the same part.
    path = f'{W}docDefaults/{W}rPrDefault/{W}rPr/{W}rStyle'
    default_limit = default_limit or check_refs([e.get(W + 'val') for e in root.findall(path)], 'character')

    def check(node, kind):
        if root.tag != W + 'styles':
            return unknown
        if default_limit:
            return default_limit
        refs = [e.get(W + 'val') for e in node.findall(f'{node.tag}Pr/{node.tag}Style')] or defaults[kind]
        return check_refs(refs, kind)

    return check


def _paragraph_limits(p, parents, in_fields, style_limit):
    reasons = []
    ancestors = []
    parent = parents.get(p)
    while parent is not None and parent.tag != W + 'body':
        ancestors.append(parent)
        parent = parents.get(parent)
    if parent is None or (ancestors and [a.tag for a in ancestors] != [W + 'tc', W + 'tr', W + 'tbl']):
        reasons.append('不在普通正文段或单层表格单元格')
    tags = {e.tag for e in p.iter()} | {e.tag for e in ancestors}
    # Inspect ancestor formatting without inheriting hidden content from other rows or cells.
    formats = [p] + [e for a in ancestors for e in a if e.tag in (a.tag + 'Pr', W + 'tblPrEx', ALTERNATE)]
    for node in formats:
        if reason := _visibility_limit(node):
            reasons.append(reason)
            break
    if reason := style_limit(p, 'paragraph'):
        reasons.append(reason)
    for table in (a for a in ancestors if a.tag == W + 'tbl'):
        if reason := style_limit(table, 'table'):
            reasons.append(reason)
        table_tags = {e.tag for e in table.iter() if e is not table}
        if W + 'tbl' in table_tags:
            reasons.append('存在嵌套表格，只支持单层表格')
        if table_tags.intersection({W + 'gridSpan', W + 'vMerge', W + 'hMerge', W + 'cellMerge'}):
            reasons.append('所在表格含合并单元格')
        if table_tags & REVISION or any(t.endswith('Change') for t in table_tags):
            reasons.append('所在表格含既有修订')
    if p in in_fields or tags.intersection({W + 'fldSimple', W + 'fldChar', W + 'instrText', W + 'delInstrText'}):
        reasons.append('选区所在段落包含或跨越引文等域')
    if tags & REVISION or any(t.endswith('Change') for t in tags):
        reasons.append('涉及既有修订或嵌套修订')
    if any(t.startswith(M) for t in tags):
        reasons.append('选区所在段落含公式')
    if tags.intersection({W + 'drawing', W + 'object', W + 'pict'}):
        reasons.append('选区所在段落含图片或嵌入对象')
    if any(e.tag not in (W + 'pPr', W + 'r', *MARKERS[:2]) for e in p) or W + 'sdt' in tags:
        reasons.append('包含链接、内容控件或其他复杂标记')
    return reasons


def _text(node):
    if node.tag in (W + 't', M + 't'):
        return node.text or ''
    return {W + 'tab': '\t', W + 'br': '\n', W + 'cr': '\n'}.get(node.tag, '')


def _locations(raw, document, notes, limits, styles):
    style_limit = _style_checker(styles)
    offsets = _run_spans(raw, document, limits)
    parents = {child: node for node in document.iter() for child in node}
    paragraphs = {p: i for i, p in enumerate(document.iter(W + 'p'), 1)}
    owners, marks, positions = {}, defaultdict(lambda: defaultdict(list)), {}
    tokens, active, overlap, in_fields = [], set(), set(), set()
    depth = 0
    for e in document.iter():
        p = e if e.tag == W + 'p' else owners.get(parents.get(e))
        owners[e] = p
        if e is p:
            tokens.append('\n')
        if depth:
            in_fields.add(p)
        # These ranges can protect text in later paragraphs without wrapping their XML nodes.
        if e.tag.startswith((W + 'moveToRange', W + 'moveFromRange', W + 'customXmlMove', W + 'customXmlInsRange',
                             W + 'customXmlDelRange', W + 'permStart', W + 'permEnd')):
            limits.append('存在跨段移动修订、修订范围或权限范围，无法保证局部回写')
        if e.tag == W + 'fldChar':
            kind = e.get(W + 'fldCharType')
            if kind == 'begin':
                depth += 1
            elif kind == 'end' and depth:
                depth -= 1
            elif kind != 'separate' or not depth:
                limits.append('域的起止标记无法配对')
        if e.tag in MARKERS:
            cid = e.get(W + 'id', '')
            marks[cid][e.tag].append(e)
            positions[e] = len(tokens)
            if e.tag == MARKERS[0]:
                if active:
                    overlap.update(active | {cid})
                active.add(cid)
            elif e.tag == MARKERS[1]:
                active.discard(cid)
        value = _text(e)
        if value:
            tokens.append(value)
    if depth:
        limits.append('存在未结束的域')
    counts = Counter(n.get(W + 'id', '') for n in notes)
    rows, targets = [], {}
    records = [(n.get(W + 'id', ''), n) for n in notes]
    records.extend((cid, None) for cid in marks if cid not in counts)
    for cid, note in records:
        reasons = []
        if counts[cid] != 1 or not re.fullmatch(r'0|[1-9][0-9]{0,9}', cid):
            reasons.append('批注正文缺失、ID 非标准或重复')
        if cid in overlap:
            reasons.append('批注选区相互重叠')
        start, end, ref = [marks[cid][k] for k in MARKERS]
        p = owners[(start or end or ref)[0]] if start or end or ref else None
        anchor = ''
        if p is not None:
            reasons.extend(_paragraph_limits(p, parents, in_fields, style_limit))
        if not (len(start) == len(end) == len(ref) == 1 and p is not None):
            reasons.append('缺少唯一的批注起止标记或引用，不能推断选区')
        else:
            a, b, r = start[0], end[0], ref[0]
            anchor = ''.join(tokens[positions[a]:positions[b]])
            if any(owners[x] is not p for x in (b, r)):
                reasons.append('跨段批注或引用')
            elif parents[a] is not p or parents[b] is not p or parents.get(parents[r]) is not p:
                reasons.append('锚点嵌在复杂对象中')
            else:
                children = list(p)
                i, j = children.index(a), children.index(b)
                if j != i + 2 or children.index(parents[r]) <= j or parents[r].tag != W + 'r':
                    reasons.append('选区不是单一文本运行或引用顺序错误')
                elif not reasons:
                    target = _plain_run(raw, offsets, children[i + 1])
                    if target is None:
                        reasons.append('选区不是受支持的单个纯文本节点')
                    elif reason := style_limit(children[i + 1], 'character'):
                        reasons.append(reason)
                    else:
                        targets[cid] = target
        rows.append({'comment_id': cid, 'author': note.get(W + 'author', '') if note is not None else '',
                     'date': note.get(W + 'date', '') if note is not None else '',
                     'comment': '\n'.join(''.join(map(_text, q.iter())) for q in note.iter(W + 'p')) if note is not None else '',
                     'paragraph': paragraphs.get(p), 'paragraph_text': ''.join(map(_text, p.iter())) if p is not None else '',
                     'anchor': anchor, 'restrictions': reasons, 'action': 'pending', 'status': 'read_only',
                     'reason': '未指定修改', 'after': None, 'review': 'not_run'})
    return rows, targets


def inspect_docx(raw):
    """Return package parts, comment rows, exact editable run spans, document limits and a fresh ID."""
    parts = _package(raw)
    trees = {n: parse_xml(b) for n, b in parts.items() if n.lower().endswith(('.xml', '.rels'))}
    document = trees[DOC]
    if document.tag != W + 'document' or len(document.findall(W + 'body')) != 1:
        raise ValueError('只支持包含唯一正文的 Transitional DOCX')
    limits = _package_limits(parts, trees)
    notes = trees.get(COMMENTS, ET.Element(W + 'comments'))
    if notes.tag != W + 'comments':
        limits.append('非标准批注部件')
    styles = trees.get(STYLES, ET.Element(W + 'styles'))
    rows, targets = _locations(parts[DOC], document, notes.findall(W + 'comment'), limits, styles)
    used = (e.get(W + 'id', '') for root in trees.values() for e in root.iter())
    first_id = max((int(i) for i in used if re.fullmatch(r'\+?\d{1,10}', i)), default=0) + 1
    if first_id + 2 * len(rows) > 2**31 - 1:
        limits.append('无法分配安全的修订编号')
    return parts, rows, targets, list(dict.fromkeys(limits)), first_id
