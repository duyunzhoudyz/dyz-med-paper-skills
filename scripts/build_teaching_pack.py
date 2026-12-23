"""Build bilingual teaching cases from the calculated outputs of build_demos."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def scope_summary(report):
    counts = report['scope_counts']
    return {'scope': 'selected_items', 'guideline': report['guideline_id'],
            'version': report['guideline_version'], 'structure': report['contract_status'],
            'covered': counts['COVERED'], 'partial': counts['PARTIAL'], 'missing': counts['MISSING'],
            'coverage_pct': report['scope_applicable_coverage_pct'], 'located_items': report['located_items'],
            'out_of_scope_items': report['out_of_scope_items'], 'human_review': report['human_review']}


def scope_note(report, label):
    row = scope_summary(report)
    coverage = '无适用项' if row['coverage_pct'] is None else f"{row['coverage_pct']:.1f}%"
    return (f"- **{row['guideline']} · {row['version']}**：仅结果摘录。结构校验：{row['structure']}。"
            f"范围内已填覆盖 {row['covered']}，部分 {row['partial']}，缺失 {row['missing']}（覆盖率 {coverage}）；"
            f"能定位 {row['located_items']}，范围外 {row['out_of_scope_items']}。人工未审，不代表全文合规。"
            f"[Selected items only](qc/{label}-audit-summary.json)\n")


def cohort(data):
    a, b = (data['groups'][key] for key in ('Exposed', 'Unexposed'))
    x, y = (f"{group['survival_at_ticks']['36.0']:.1%}" for group in (a, b))
    p = data['log_rank_test']['p_value']
    return {
        'title': 'Event-free survival by exposure in a synthetic observational cohort',
        'intro': 'An apparent separation of survival curves can reflect baseline differences or differential censoring. We asked how estimated event-free survival varied with exposure in a simulated cohort.',
        'methods': 'We grouped synthetic records by baseline exposure. Follow-up ended at the recorded event or censoring time. Kaplan–Meier curves describe event-free survival; a two-sided log-rank test compares the curves without covariate adjustment.',
        'zh': f"目的：比较模拟观察性队列的无事件生存。方法：按基线暴露分组，采用 Kaplan–Meier 法估计。结果：暴露组和未暴露组的 36 个月无事件生存率分别为 {x} 和 {y}。结论：未调整的组间关联不能证明暴露有保护作用。",
        'en': f"We compared event-free survival by baseline exposure in a synthetic cohort. At 36 months Kaplan–Meier estimates were {x} for exposed and {y} for unexposed participants. This unadjusted comparison cannot establish prevention.",
        'results': f"There were {a['events']} events among {a['n']} exposed participants and {b['events']} among {b['n']} unexposed participants. Estimated event-free survival at 36 months was {x} and {y}, respectively (log-rank P = {p:.4f}).",
        'discussion': 'The exposed group had higher estimated event-free survival. The log-rank test compares curves, not the causal effect of exposure. Differences in disease severity or loss to follow-up could contribute to this contrast. Review baseline balance, censoring and a prespecified adjustment plan before interpreting clinical relevance.',
        'limits': 'Synthetic records only. No clinical endpoint adjudication, adjusted estimate or human ethics decision is represented.',
        'locator': 'groups.Exposed / groups.Unexposed: n, events, survival_at_ticks[36.0]; log_rank_test.p_value',
        'finding': '原稿 results-v1.md 的 “which proves exposure prevented events” 把观察性关联写成预防效果。',
        'action': '保留组别、时间和曲线检验，删除疗效归因。若主张校正后仍有关联，请先提供获批方案及对应估计和区间。',
        'response': 'We now describe an unadjusted association. We have not fitted an adjusted model.',
        'exercise': '新材料：复诊组再入院比例较低，未校正基线严重程度。怎样表述结果？请指出一个可能的混杂因素。',
        'assets': '基线表 [Table 1](../results/table1.md)；[KM 曲线和风险表](../figures/figure1-km.svg)。',
    }


def cohort_review(folder, timestamp, diagnose, results, write_json, sha_file):
    """Keep initial triage separate from the later, authorized numerical comparison."""
    def ref(path):
        return {'path': path, 'sha256': sha_file(folder / path)}

    source = ref('results/km-results.json')
    finding = {'id': 'STROBE-01', 'severity': 'critical', 'location': 'Results · Baseline Characteristics and Follow-up',
               'quote': 'which proves exposure prevented events', 'source': source,
               'source_locator': '"log_rank_test": {', 'impact': '未调整的生存曲线比较无法证明预防效果。',
               'action': '请确认是否仅描述未调整关联。不要把曲线检验写成单个时间点的检验。',
               'owner_role': '作者和统计审阅者', 'recheck': '核对研究设计、调整情况和修改后原句。'}
    initial = {'manuscript': ref('manuscript/results-v1.md'), 'findings': [finding],
               'not_run': ['调整分析', '临床重要性判断', '独立复核']}
    write_json(folder / 'qc/first-look.json', initial)
    first = diagnose.summarize(folder, initial)
    issue = first['priority'][0]
    occurrence = issue['occurrences'][0]
    if issue['flags']:
        raise ValueError(issue['flags'])
    page = (f"# 先看，别改：队列结果摘录只读体检\n\n[初稿](../manuscript/results-v1.md) 第 {occurrence['line']} 行。"
            f"本次只查一处结论，未改稿。未执行：{'、'.join(first['not_run'])}。\n\n"
            f"## {issue['id']} · {issue['severity']}\n\n原文：{finding['quote']}。\n\n"
            f"证据：[生存结果](../results/km-results.json) 第 {occurrence['source_line']} 行的曲线比较。{finding['impact']}\n\n"
            f"{finding['owner_role']}：{finding['action']}\n\n复核条件：{finding['recheck']} 当前未关闭。仅暂停疗效结论。\n")
    (folder / 'qc/first-look.md').write_text(page, encoding='utf-8', newline='\n')

    data = json.loads((folder / source['path']).read_bytes())
    draft = (folder / 'manuscript/teaching-draft.md').read_text(encoding='utf-8')
    sections = {title: draft.split('## ' + title + '\n\n')[1].split('\n\n')[0] for title in ('摘要', 'Abstract', 'Results')}
    analyses, claims = [], []
    for index, group in enumerate(('Exposed', 'Unexposed')):
        context = {'population': 'synthetic cohort', 'outcome': 'event-free survival', 'timepoint': '36 months',
                   'groups': None, 'effect_scale': 'Kaplan-Meier probability', 'unit': 'percent'}
        context['population'] += ': ' + group
        row = data['groups'][group]
        analyses.append({'analysis_id': group, **context, 'estimate': str(results.number(row['survival_at_ticks']['36.0']) * 100),
                         'denominator': {'value': row['n'], 'kind': 'count', 'unit': 'baseline participants'},
                         'events': row['events'], 'ci': None, 'execution_status': 'completed',
                         'not_applicable': {'groups': 'Single stratum, not a between-group contrast',
                                            'ci': 'Point estimate only in this excerpt; intervals not checked'},
                         'source': {'artifact_id': 'km-output', 'locator': f'groups.{group}.survival_at_ticks[36.0]'}})
        for title, paragraph in sections.items():
            # The two teaching strata always appear in exposure order; never infer order for arbitrary prose.
            values = re.findall(r'(\d+(?:\.\d+)?)%', paragraph)
            if len(values) != 2:
                raise ValueError('Expected two survival estimates: ' + title)
            claims.append({'id': title + '-' + group, 'analysis_id': group, 'context': context,
                           'locator': {'artifact_id': 'manuscript', 'location': title},
                           'values': {'estimate': {'value': values[index], 'precision': {'places': 1, 'mode': 'half_even'}}}})
    write_json(folder / 'qc/analysis-results.json', {'schema_version': '1.0', 'results': analyses})
    write_json(folder / 'qc/reported-values.json', {'schema_version': '1.0', 'reported_values': claims})
    paths = {'analysis-results': 'qc/analysis-results.json', 'reported-values': 'qc/reported-values.json',
             'km-output': source['path'], 'manuscript': 'manuscript/teaching-draft.md'}
    manifest = write_json(folder / 'qc/result-artifacts.json', {
        'artifacts': [{'id': key, 'version': 'v1', **ref(path)} for key, path in paths.items()]})
    # The production CLI rejects overwrites. Stage the receipt before publishing a reproducible teaching copy.
    with TemporaryDirectory(dir=folder) as tmp:
        prefix = Path(tmp).name + '/'
        result, code = results.run(manifest, folder, prefix + 'result.json', prefix + 'record.json', 'km-36m')
        if code:
            raise ValueError(result)
        (folder / result['report']).replace(folder / 'qc/result-check.json')
        record = json.loads((folder / result['record']).read_bytes())
        record['checks'][0]['report']['path'] = 'qc/result-check.json'
        record['checks'][0]['checked_at'] = timestamp
        write_json(folder / 'qc/result-check.record.json', record)


def synthesis(data):
    row = data['overall']
    rr, k, i2 = f"{row['pooled_rr']:.2f}", row['k'], f"{row['i2_pct']:.1f}%"
    lo, hi = row['ci_95']
    pl, ph = row['prediction_interval_95']
    return {
        'title': 'BCG vaccination and tuberculosis risk: teaching reanalysis of published trial counts',
        'intro': 'A pooled estimate can conceal substantial variation across settings. We examined the size and dispersion of risk ratios in an existing collection of BCG trials.',
        'methods': 'We reused published aggregate trial counts from the Colditz dataset (metafor dat.bcg). We pooled log risk ratios using DerSimonian–Laird random effects, examined latitude strata descriptively and repeated pooling after omitting each trial. This was not a new systematic search.',
        'zh': f'目的：用已发表的 BCG 汇总数据演示合并效应与异质性。方法：随机效应再分析。结果：{k} 项试验合并风险比为 {rr}（95% CI {lo:.3f} 至 {hi:.3f}），I² 为 {i2}。结论：平均估计不能直接用于每个地区。',
        'en': f'We reanalysed aggregate data from {k} BCG trials. The random-effects risk ratio for tuberculosis was {rr} (95% CI {lo:.3f} to {hi:.3f}); I² was {i2}. The average estimate need not apply in each setting.',
        'results': f'Across {k} trials, the pooled risk ratio was {rr} (95% CI {lo:.3f} to {hi:.3f}). The 95% prediction interval was {pl:.3f} to {ph:.3f}, with I² = {i2}.',
        'discussion': 'The average estimate favored vaccination, but the prediction interval included the null. Trial-level latitude strata do not establish individual effect modification. No between-subgroup test or proportion of heterogeneity explained was calculated. Coverage of the literature and the risk of bias in each study remain unresolved.',
        'limits': 'Review reconstruction exercise: obtain the protocol, database strategies and dates, screening decisions with reasons, duplicate extraction and independent full-text bias assessments before describing a systematic review. The blank bias chart cannot support a judgment.',
        'locator': 'overall: k, pooled_rr, ci_95, prediction_interval_95, i2_pct',
        'finding': '分层估计不同不能证明纬度解释了多少异质性。现有试验清单也不能证明检索完整。',
        'action': '只报告探索性分层。请方法学审阅者核对方案、原始检索筛选记录及全文评价，再决定能否补写综述流程。',
        'response': 'We describe the strata as exploratory and make no claim about the proportion of heterogeneity explained. A new search and full-text bias judgments were not performed.',
        'exercise': '新材料：两个亚组中只有一个组的区间不跨无效值。能否据此断言两组疗效不同？还缺哪种比较？',
        'assets': '[纳入数据表](../results/study-results-table.md)；[森林图](../figures/figure1-bcg-forest.svg)；[偏倚空表](../results/rob2-spec.json)。',
    }


def diagnostic(data):
    cm = data['confusion_matrix']
    n, cut = data['input']['n'], data['prespecified_threshold']
    sens = f"{cm['tp'] / (cm['tp'] + cm['fn']):.1%}"
    spec = f"{cm['tn'] / (cm['tn'] + cm['fp']):.1%}"
    auc = data['roc_auc']
    low, high = data['roc_auc_delong_95ci']
    snl, snh = data['sensitivity_wilson_95ci']
    spl, sph = data['specificity_wilson_95ci']
    return {
        'title': 'Accuracy of an index score against simulated binary reference labels',
        'intro': 'Discrimination over a range of thresholds does not specify how many cases will be missed at a chosen cutoff. We examined both discrimination and errors at a fixed operating point.',
        'methods': 'We compared synthetic index scores with simulated binary reference labels. We used a fixed teaching threshold, Wilson intervals for sensitivity and specificity and a DeLong interval for the area under the ROC curve.',
        'zh': f'目的：评价模拟评分的判别能力。方法：以模拟二分类标签为参照。结果：{n} 例中，阈值为 {cut:.2f} 时，敏感度为 {sens}，特异度为 {spec}，AUC 为 {auc:.3f}。结论：模拟数据不能确定临床决策阈值。',
        'en': f'We compared an index score with binary reference labels in {n} synthetic cases. At a cutoff of {cut:.2f}, sensitivity was {sens} and specificity was {spec}. The AUC was {auc:.3f}. Clinical utility remains unknown.',
        'results': f"At the simulation cutoff of {cut:.2f}, there were {cm['tp']} true positives, {cm['fn']} false negatives, {cm['fp']} false positives and {cm['tn']} true negatives. Sensitivity was {sens} (95% CI {snl:.1%} to {snh:.1%}) and specificity was {spec} (95% CI {spl:.1%} to {sph:.1%}). The AUC was {auc:.3f} (95% CI {low:.3f} to {high:.3f}).",
        'discussion': 'False positives and false negatives occurred despite discrimination across thresholds. The simulated class distribution determines the predictive values in this example. Neither an optimal clinical threshold nor clinical benefit can be inferred without independent evaluation in the intended population.',
        'limits': 'No clinical recruitment, blinded reading or real reference-standard procedure is represented. The teaching threshold has no supplied clinical rationale.',
        'locator': 'input.n, prespecified_threshold, confusion_matrix, sensitivity_wilson_95ci, specificity_wilson_95ci, roc_auc, roc_auc_delong_95ci',
        'finding': '模拟预设阈值没有临床依据。AUC 不能代替特定阈值下漏诊与误报的权衡。',
        'action': '请临床与统计审阅者核对阈值依据、参考标准、阅片盲法与目标人群。材料不足时只讨论模拟结果。',
        'response': 'We distinguish the fixed simulation cutoff from clinical threshold selection. There was no clinical validation.',
        'exercise': '新材料：外院患病率更低。即使敏感度和特异度不变，阳性预测值还会相同吗？请解释分母变化。',
        'assets': '[四格表及区间](../results/confusion-and-metrics.md)；[ROC 曲线](../figures/figure1-roc.svg)。',
    }


def build(folder: Path, label: str, timestamp: str, audit, exporter):
    filename, describe = {'strobe': ('km-results.json', cohort), 'prisma': ('meta-analysis-results.json', synthesis),
                          'stard': ('diagnostic-metrics.json', diagnostic)}[label]
    source = 'results/' + filename
    data = json.loads((folder / source).read_bytes())
    case = describe(data)

    def ref(path):
        return {'path': path, 'sha256': audit.sha((folder / path).read_bytes())}

    def save(path, value):
        (folder / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')

    draft = 'manuscript/teaching-draft.md'
    registry = 'qc/teaching-registry.json'
    sections = ['# ' + case['title'], '教学稿 / Teaching draft. Not for submission.']
    claims = []
    for title, key in [('摘要', 'zh'), ('Abstract', 'en'), ('Introduction', 'intro'), ('Methods', 'methods'),
                       ('Results', 'results'), ('Discussion', 'discussion'), ('Scope and disclosures', 'limits')]:
        paragraph = case[key]
        if key in ('zh', 'en', 'results'):
            identity = f'C{len(claims) + 1:03}'
            paragraph += f' [claim:{identity}] [evidence:E001]'
            claims.append({'id': identity, 'text_sha256': audit.sha(audit.plain(paragraph).encode('utf-8')),
                           'evidence_ids': ['E001'], 'source_locators': {'E001': case['locator']},
                           'support_status': 'SUPPORTED', 'reason': 'Numerical fields rendered from the named teaching output only; interpretation not reviewed.'})
        sections.extend(['## ' + title, paragraph])
    (folder / draft).write_text('\n\n'.join(sections) + '\n', encoding='utf-8', newline='\n')
    save(registry, {'schema_version': '1.0', 'sources': [{'id': 'E001', **ref(source)}], 'claims': claims})
    manifest = {'schema_version': '1.0', 'manuscript': ref(draft), 'registry': ref(registry)}
    save('qc/teaching-manifest.json', manifest)
    report = audit.audit(folder, manifest)
    report['checked_at'] = timestamp
    save('qc/teaching-evidence.json', report)
    if report['status'] != 'consistent':
        raise ValueError(f"{label}: {report['issues']}")
    summary = json.loads((folder / f'qc/{label}-audit-summary.json').read_bytes())
    note = (f"# 导师讨论单 · {label.upper()}（模拟，未独立复核）\n\n"
            f"## 先看：只读体检\n\n{label.upper()}-01 · {'critical' if label == 'strobe' else 'major'} · 结论与讨论。{case['finding']}\n\n"
            f"依据：[{filename}](../{source})，`{case['locator']}`。{case['assets']}\n\n"
            f"影响：超出资料支持范围。责任人：作者与方法学审阅者。{case['action']}\n\n"
            + scope_note(summary, label).replace('(qc/', '(')
            + "\n## 请改：单独授权后的示范\n\n" + case['discussion']
            + "\n\n回复示范：" + case['response'] + "\n\n复核位置：[教学稿](../manuscript/teaching-draft.md) 的 Discussion。"
            "状态：有建议稿，未获作者确认，未关闭。请对照来源和上下文独立复查。\n\n"
            "[三处数字绑定](teaching-registry.json)只核对本教学输出。其余文字、伦理、披露及临床适用性未审。\n\n"
            "## 迁移练习\n\n" + case['exercise'] + '\n')
    (folder / 'qc/mentor-review.md').write_text(note, encoding='utf-8', newline='\n')
    export = 'qc/teaching-export.json'
    save(export, {'schema_version': '1.0', 'title': case['title'], 'sections': [ref(draft)]})
    delivery = folder / 'delivery'
    delivery.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / 'review'
        receipt = exporter.build(folder, folder / export, stage)
        dest = delivery / 'teaching-review.docx'
        # Archive timestamps must not make a rebuild look like a changed manuscript.
        dt = datetime.fromisoformat(timestamp).timetuple()[:6]
        with ZipFile(stage / receipt['output']['path']) as src, ZipFile(dest, 'w') as target:
            for name in src.namelist():
                target.writestr(ZipInfo(name, dt), src.read(name), compress_type=ZIP_DEFLATED)
        receipt['created_at'] = timestamp
        receipt['inputs'][0]['path'] = export
        receipt['output'] = {'path': dest.name, 'sha256': audit.sha(dest.read_bytes()), 'bytes': dest.stat().st_size}
        save('delivery/export-check-report.json', receipt)
