#!/usr/bin/env python3
"""Check numeric/citation counts, explicit phrase pairs and local semantic cues. Offline."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import unicodedata

# CJK prose, N120 and P<0.05 may have no intervening space. Do not use
# Unicode \w as a boundary: it drops the whole number or its minus sign.
NUMBER = re.compile(r'(?<![\d.])(?:[<>≤≥]=?\s*)?[+−-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?\s*(?:%|％)?')
CITATION = re.compile(r'\[@[^\]\n]+\]|\[(?:\d+(?:\s*[,;–-]\s*\d+)*)\]')


def normal_number(value):
    value = re.sub(r'\s+', '', unicodedata.normalize('NFKC', value).replace('−', '-').replace(',', ''))
    match = re.fullmatch(r'([<>≤≥]=?)?([+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)(%)?', value)
    if not match:
        return value
    return (match[1] or '').replace('≤', '<=').replace('≥', '>=') + str(Decimal(match[2]).normalize()) + (match[3] or '')


# These terms identify surface cues, not clinical equivalence. Keep the standalone copies in sync.
def _aliases(entries):
    return {term: key for key, terms in entries.items() for term in terms.split('|')}


def _terms(aliases):
    return '|'.join(re.escape(term) for term in sorted(aliases, key=len, reverse=True))


GROUPS = _aliases({
    'control': '对照组|control group', 'intervention': '干预组|intervention group',
    'treatment': '治疗组|treatment group', 'experimental': '试验组|实验组|experimental group',
    'placebo': '安慰剂组|placebo group', 'case': '病例组|case group',
    'exposed': '暴露组|exposed group', 'unexposed': '未暴露组|非暴露组|unexposed group',
})
# In "week 3 group A", matching "3 group" would mask the visit number and lose the arm.
GROUP = re.compile(r'(?<![a-z0-9])(?:' + _terms(GROUPS) + r'|group\s+([a-z]|\d+)(?![a-z0-9])|'
                   r'([a-z]|\d+)\s*(?:组|group\b(?!\s+(?:[a-z]|\d+)\b))|([a-d])(?=\s*[:=]))', re.ASCII)
UNITS = _aliases({
    'mg': 'mg|毫克', 'g': 'g|克', 'kg': 'kg|千克|公斤', 'μg': 'μg|ug|mcg|微克', 'ng': 'ng|纳克',
    'mL': 'ml|毫升', 'L': 'l|升', 'μL': 'μl|微升', 'mmHg': 'mmhg|毫米汞柱', 'mmol': 'mmol|毫摩尔',
    'mol': 'mol|摩尔', 'mm': 'mm|毫米', 'cm': 'cm|厘米', 'm': 'm|米', 'IU': 'iu|国际单位',
    'points': 'points|point|分', 'percentage points': 'percentage points|percentage point|个百分点',
})
UNIT = re.compile(r'(' + _terms(UNITS) + r')(?![a-z])')
TIMES = _aliases({'day': '天|日|day|days|d', 'week': '周|星期|week|weeks|wk|wks',
                  'month': '个月|月|month|months|mo|mos', 'year': '年|year|years|yr|yrs',
                  'hour': '小时|时|hour|hours|hr|hrs|h', 'minute': '分钟|min|minutes|minute'})
DENOMINATORS = UNITS | TIMES
DENOMINATOR = re.compile(r'\s*/\s*((?:' + _terms(DENOMINATORS) + r')(?![a-zμ])|[a-zμ]+)([²2]?)')
TIME_AFTER = re.compile(r'[- ]*(' + _terms(TIMES) + r')(?!(?<=[a-z])[a-z])')
TIME_BEFORE = re.compile(r'\b(day|week|month|year|hour|minute)\s*$', re.ASCII)
EFFECTS = _aliases({
    'HR': 'hazard ratio|风险率比|危险比', 'RR': 'relative risk|risk ratio|相对危险度|相对风险',
    'ambiguous': '风险比',
    'OR': 'odds ratio|比值比|优势比|比数比', 'RD': 'risk difference|风险差',
    'SMD': 'standardized mean difference|标准化均数差', 'MD': 'mean difference|均数差',
    'IRR': 'incidence rate ratio|发生率比',
})
EFFECT = re.compile(r'(?<![a-zA-Z])([aA]?(?:HR|OR|RR)|IRR|RD|SMD|MD|(?i:' + _terms(EFFECTS) + r'))'
                    r'\)?\s*(?:[=:]|为|是|was|were|of|is)?\s*$')
NEGATION = re.compile(r"\b(?:no|not|none|never|without|cannot|failed to|absence of|unable to)\b|n['’]t\b|"
                      r'\b(?:non[- ]?|in)significant|未(?!暴露组)|无|不(?!良)|否认|非显著', re.ASCII)
SIGNIFICANCE = re.compile(r'\b(?:(?:non[- ]?|in)?significant(?:ly)?|significance)\b|显著|统计学(?:意义|差异)', re.ASCII)
DIRECTION = re.compile(r'\b(higher|greater|more|increas\w*|rose|rise|elevated|improv\w*|better)\b|'
                       r'(高于|较高|多于|增加|升高|上升|提高|改善|优于|[较比][^,;]{1,20}高)|'
                       r'\b(?:lower|less|fewer|decreas\w*|declin\w*|reduc\w*|fell|worse)\b|'
                       r'低于|较低|少于|减少|降低|下降|恶化|差于|[较比][^,;]{1,20}低', re.ASCII)
OUTCOMES = {'mortality': r'\b(?:death[s]?|mortality|died)\b|死亡',
            'bleeding': r'\b(?:bleeding|h[a]?emorrhage)\b|出血',
            'relapse': r'\b(?:relapse|recurrence)\b|复发', 'stroke': r'\bstroke\b|卒中'}
AI = re.compile(r'\b(?:ai|artificial intelligence|chatgpt|llms?)\b|人工智能|大语言模型', re.ASCII)
AI_ROLES = {'editing': r'edit(?:ing|ed)?\b|polish\w*|proofread\w*|润色|语言编辑|校对',
            'drafting': r'writing|draft\w*|撰写|写作|起草', 'analysis': r'analy[sz]\w*|分析',
            'translation': r'translat\w*|翻译'}
UNCERTAIN = 'SEMANTIC_ALIGNMENT_UNCERTAIN'
DETAILS = {
    'GROUP_VALUE_CHANGED': 'Group or group–value pairing changed. Verify group definitions and source rows.',
    'UNIT_CHANGED': 'Value–unit pairing changed. Verify the dose or scale; no conversions were applied.',
    'TIMEPOINT_CHANGED': 'Time label or time–value pairing changed. Check the visit and its outcome.',
    'EFFECT_MEASURE_CHANGED': 'Effect measure or estimate changed. Check the model, measure and estimate.',
    'DIRECTION_CHANGED': 'Comparison direction changed. Check both groups and the reference direction.',
    'CAUSAL_STRENGTH_CHANGED': 'Association, certainty or causal wording changed. Confirm the intended inference.',
    'SIGNIFICANCE_CHANGED': 'Significance wording changed. Verify the reported test; do not infer significance.',
    'NEGATION_CHANGED': 'Negation or its scope changed. Confirm what was absent and in which group.',
    'AI_DISCLOSURE_CHANGED': 'AI use, denial or purpose changed. Confirm the disclosure with the authors.',
    UNCERTAIN: 'No reliable alignment for the indicated text. Compare it manually or supply confirmed phrase pairs.',
}


def _groups(text):
    for match in GROUP.finditer(text):
        label = match[1] or match[2] or match[3]
        yield match.start(), label.upper() if label else GROUPS[match[0]]


def _pair(signals, code, labels, values, respectively):
    if not labels:
        return
    if not values:
        signals.extend((code, label) for _, label in labels)
        return
    # A, B, 12%, 18% does not establish which value belongs to which group.
    order = [kind for _, kind in sorted([(p, 'label') for p, _ in labels] + [(p, 'value') for p, _ in values])]
    if len(labels) != len(values) or (not respectively and any(a == b for a, b in zip(order, order[1:]))):
        signals.append((UNCERTAIN, code))
        return
    signals.extend((code, f'{label}: {value}') for (_, label), (_, value) in zip(labels, values))


def _group_visits(times, groups, values):
    if len(times) == 1:
        return [times[0][1]] * len(groups)
    if len(times) == len(groups):
        # A visit can precede or follow its pair, but adjacent triples must not overlap.
        end = -1
        for (t, _), (g, _), (v, _) in zip(times, groups, values):
            if min(t, g, v) <= end:
                return []
            end = max(t, g, v)
        return [visit for _, visit in times]

    # Shared visit labels must lead or trail nonempty runs of complete group–value pairs.
    cuts = []
    for pos, _ in times:
        count = bisect_left(groups, (pos,))
        if count != bisect_left(values, (pos,)):
            return []
        cuts.append(count)
    if cuts[0] == 0:
        cuts.append(len(groups))
    elif cuts[-1] == len(groups):
        cuts.insert(0, 0)
    else:
        return []
    if any(a >= b for a, b in zip(cuts, cuts[1:])):
        return []
    return [visit for (_, visit), a, b in zip(times, cuts, cuts[1:]) for _ in range(a, b)]


def _inference(text):
    if re.search(r'\b(?:prov(?:e[sd]?|en)|confirm\w*|establish\w*)\b|证明|证实|确证', text, re.ASCII):
        return 'proof'
    if re.search(r'\b(?:caus\w*|led to|leads? to|result(?:s|ed)? in|prevent\w*)\b|导致|引起|造成|因果|预防', text, re.ASCII):
        return 'causal'
    if re.search(r'\b(?:associat\w*|correlat\w*|linked|related)\b|相关|关联|有关', text, re.ASCII):
        return 'association'
    return None


def _signals(sentence):
    sentence = re.sub(r'\b(?:groups|arms) ([a-z]|\d+) and ([a-z]|\d+)\b', r'group \1 and group \2',
                      sentence, flags=re.ASCII | re.IGNORECASE)
    sentence = re.sub(r'\barm\b', 'group', sentence, flags=re.ASCII | re.IGNORECASE)
    text = sentence.lower()
    groups = list(_groups(text))
    signals, times, values = [], [], []
    # Group identifiers, P values and CIs are not outcomes for a nearby group or visit.
    numeric = GROUP.sub(lambda m: ' ' * len(m[0]), text)
    for number in NUMBER.finditer(numeric):
        value = normal_number(number[0])
        start = number.start()
        left, right = text[max(0, start - 64):start], text[number.end():number.end() + 48]
        time = TIME_BEFORE.search(left)
        if not sentence.startswith('HR', number.end()):
            time = time or TIME_AFTER.match(right)
        if time:
            times.append((start, f'{value} {TIMES[time[1]]}'))
            continue
        effect = EFFECT.search(sentence[max(0, start - 64):start])
        if effect:
            label = EFFECTS.get(effect[1].lower(), effect[1].upper())
            if label == 'ambiguous':
                signals.append((UNCERTAIN, 'EFFECT_MEASURE_CHANGED'))
            else:
                signals.append(('EFFECT_MEASURE_CHANGED', f'{label}: {value}'))
        unit = UNIT.match(right)
        if unit:
            value = f'{value} {UNITS[unit[1]]}'
            end = unit.end()
            while part := DENOMINATOR.match(right, end):
                value += f'/{DENOMINATORS.get(part[1], part[1])}{part[2]}'
                end = part.end()
            signals.append(('UNIT_CHANGED', value))
        if not (re.search(r'\bp\s*=?\s*$|\bci\s*[:=]?\s*$', left, re.ASCII) or re.match(r'\s*ci\b', right, re.ASCII)):
            values.append((start, value))
    respectively = '分别' in text or 'respectively' in text
    # Separate time–value and group–value counts can hide swaps across visits.
    if times and groups and len(groups) == len(values):
        visits = _group_visits(times, groups, values)
        if visits:
            times = [(pos, visit) for (pos, _), visit in zip(groups, visits)]
            groups = [(pos, f'{visit} / {name}') for (pos, name), visit in zip(groups, visits)]
        else:
            signals.extend([(UNCERTAIN, 'TIMEPOINT_CHANGED'), (UNCERTAIN, 'GROUP_VALUE_CHANGED')])
            times = groups = []
    _pair(signals, 'TIMEPOINT_CHANGED', times, values, respectively)
    _pair(signals, 'GROUP_VALUE_CHANGED', groups, values, respectively)

    # Scope polarity and strength to the assertion, so a negation moved between groups is not cancelled.
    # An introductory comparator names the reference, not the subject.
    text = re.sub(r'^(?:compared (?:with|to) |与)([^,]+?)(?:相比)?,\s*(.+)$', r'\2 than \1', text)
    for clause in re.split(r'[,、]|\b(?:but|whereas)\b|但是|然而', text, flags=re.ASCII):
        names = [name for _, name in _groups(clause)]
        outcomes = [name for name, pattern in OUTCOMES.items() if re.search(pattern, clause, re.ASCII)]
        anchors = (names if len(names) == 1 else []) + outcomes
        scope = ' / '.join(anchors) + ': ' if anchors else ''
        negative = bool(NEGATION.search(clause))
        significant = bool(SIGNIFICANCE.search(clause))
        inference = _inference(clause)
        direction = DIRECTION.search(clause)
        if AI.search(clause):
            roles = [role for role, pattern in AI_ROLES.items() if re.search(pattern, clause, re.ASCII)]
            if roles or re.search(r'\b(?:use[ds]?|using|assisted)\b|使用|用于|借助|辅助', clause, re.ASCII):
                label = 'not used' if negative else 'used'
                if re.search(r'\b(?:only|solely|exclusively)\b|仅|只用', clause, re.ASCII):
                    label += ' only'
                signals.append(('AI_DISCLOSURE_CHANGED', ' '.join([label, *roles])))
                continue
            signals.append((UNCERTAIN, 'AI context'))
        if negative:
            signals.append(('NEGATION_CHANGED', scope + ('significance' if significant else inference or 'statement')))
        if significant:
            signals.append(('SIGNIFICANCE_CHANGED', scope + ('negative' if negative else 'affirmative')))
        tentative = re.search(r'\b(?:may|might|could|possibly|potentially|suggest\w*)\b|可能|提示|或许', clause, re.ASCII)
        if inference or (direction and tentative):
            strength = ('negated ' if negative else '') + ('tentative ' if tentative else '')
            signals.append(('CAUSAL_STRENGTH_CHANGED', scope + strength + (inference or 'direction')))
        if direction:
            up = bool(direction[1] or direction[2])
            if len(names) == 2:
                if re.match(r'(?:compared (?:with|to) |与.+相比)', clause.strip(), re.ASCII):
                    names.reverse()
                low, high = names[::-1] if up else names
                label = f'{low} < {high}'
            else:
                label = scope + ('higher' if up else 'lower')
            signals.append(('DIRECTION_CHANGED', label))
    return signals or [(UNCERTAIN, 'unrecognized sentence')]


def _evidence(text):
    facts = defaultdict(list)
    for line_no, line in enumerate(text.splitlines(), 1):
        clean = unicodedata.normalize('NFKC', CITATION.sub('', line))
        clean = re.sub(r'\[(?:claim|evidence):[^\]]+\]', '', clean)
        for index, sentence in enumerate(re.split(r'[。!?;]|\.(?=\s|$)', clean), 1):
            if not sentence.strip():
                continue
            for code, value in _signals(sentence.strip()):
                facts[code].append({'line': line_no, 'sentence': index, 'value': value})
    if not facts:
        facts[UNCERTAIN].append({'line': 1, 'sentence': 1, 'value': 'no comparable text'})
    return facts


def _unmatched(rows, other):
    remaining = Counter(row['value'] for row in other)
    for row in rows:
        if remaining[row['value']]:
            remaining[row['value']] -= 1
        else:
            yield row


def _semantic_check(source, target):
    before, after = _evidence(source), _evidence(target)
    uncertain = {row['value'] for row in before[UNCERTAIN] + after[UNCERTAIN]}
    findings = []
    status = 'needs_review' if uncertain else 'no_flags'
    for code, detail in DETAILS.items():
        a, b = before[code], after[code]
        if code != UNCERTAIN:
            a, b = list(_unmatched(a, b)), list(_unmatched(b, a))
            # Ambiguous text cannot explain away a change in a different, aligned sentence.
            if code in uncertain:
                def aligned(rows, opposite):
                    unknown = {(r['line'], r['sentence']) for r in opposite[UNCERTAIN] if r['value'] == code}
                    return [r for r in rows if (r['line'], r['sentence']) not in unknown]
                a, b = aligned(a, after), aligned(b, before)
        if a or b:
            if code != UNCERTAIN:
                status = 'flagged'
            findings.append({'code': code, 'severity': 'major' if code == UNCERTAIN else 'critical',
                             'source': a, 'target': b, 'detail': detail, 'owner': 'author', 'review_status': 'pending'})
    return {'semantic_status': status, 'semantic_findings': findings}


def compare(source, target, phrases=None):
    issues = []
    for code, extract in [('NUMBER', lambda s: Counter(normal_number(x.group()) for x in NUMBER.finditer(CITATION.sub('', s)))),
                          ('CITATION', lambda s: Counter(re.sub(r'\s', '', x) for x in CITATION.findall(s)))]:
        before, after = extract(source), extract(target)
        for token in sorted(before.keys() | after.keys()):
            if before[token] != after[token]:
                issues.append({'code': code + '_COUNT_CHANGED', 'token': token,
                               'source_count': before[token], 'target_count': after[token]})
    for row in phrases or []:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ('id', 'source', 'target', 'kind')):
            raise ValueError('Protected phrase requires id/source/target/kind strings')
        before, after = source.count(row['source']), target.count(row['target'])
        if before == 0 or before != after:
            issues.append({'code': 'PROTECTED_PHRASE_CHANGED', 'id': row['id'], 'kind': row['kind'],
                           'source_count': before, 'target_count': after})
    return {'status': 'discrepant' if issues else 'consistent', 'issues': issues,
            'semantic_review': 'required', 'phrase_count': len(phrases or []),
            **_semantic_check(source, target),
            'limitations': ['Status covers counts and explicit phrases only. Semantic flags are heuristic, never approval.',
                            'Verify sentence alignment, unsupported terms, model, units and disclosure with the author.',
                            'Numeric normalization allows trailing zeros and decimal/scientific notation, not unit conversion.']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--phrases', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise ValueError('Output already exists')
        inputs = [args.source, args.target] + ([args.phrases] if args.phrases else [])
        raw = [p.read_bytes() for p in inputs]
        phrases = json.loads(raw[2].decode('utf-8-sig')) if args.phrases else []
        if not isinstance(phrases, list):
            raise ValueError('phrases must be an array')
        result = compare(raw[0].decode('utf-8-sig'), raw[1].decode('utf-8-sig'), phrases)
        result.update(schema_version='1.0', tool='compare_protected', checked_at=datetime.now(timezone.utc).isoformat(),
                      inputs=[{'path': str(p), 'sha256': hashlib.sha256(b).hexdigest()} for p, b in zip(inputs, raw)])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({key: result[key] for key in ('status', 'semantic_status', 'semantic_review')}))
        return 1 if result['issues'] or result['semantic_status'] == 'flagged' else 0
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
