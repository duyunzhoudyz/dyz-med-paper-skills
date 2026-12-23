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
        'zh': f"目的：比较模拟观察性队列的无事件生存。方法：按基线暴露分组，采用 Kaplan–Meier 法估计。结果：暴露组和未暴露组的 36 个月无事件生存率分别为 {x} 和 {y}。",
        'zh_limit': '结论：未调整的组间关联不能证明暴露有保护作用。',
        'en': f"We compared event-free survival by baseline exposure in a synthetic cohort. At 36 months Kaplan–Meier estimates were {x} for exposed and {y} for unexposed participants.",
        'en_limit': 'This unadjusted comparison cannot establish prevention.',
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
            f"{finding['owner_role']}：{finding['action']}\n\n复核条件：{finding['recheck']}当前未关闭。仅暂停疗效结论。\n")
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
        'zh': f'目的：用已发表的 BCG 汇总数据演示合并效应与异质性。方法：随机效应再分析。结果：{k} 项试验合并风险比为 {rr}（95% CI {lo:.3f} 至 {hi:.3f}），I² 为 {i2}。',
        'zh_limit': '结论：平均估计不能直接用于每个地区。',
        'en': f'We reanalysed aggregate data from {k} BCG trials. The random-effects risk ratio for tuberculosis was {rr} (95% CI {lo:.3f} to {hi:.3f}); I² was {i2}.',
        'en_limit': 'The average estimate need not apply in each setting.',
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


def review_exercise(folder, timestamp, counter, meta, write_json):
    """Keep the synthetic screening log separate from the historical BCG trial counts."""
    dest = folder / 'review-exercise'
    dest.mkdir(exist_ok=True)
    data = {'schema_version': '1.0', 'protocol_version': 'synthetic-visit-v1', 'data_origin': 'synthetic_only',
            'exclusion_reasons': ['wrong_design'], 'records': [], 'reports': [], 'studies': [],
            'record_reports': [], 'report_studies': []}
    for n in range(1, 9):
        decision = {7: 'exclude', 8: 'not_applicable'}.get(n, 'include')
        data['records'].append({'record_id': f'r{n}', 'source_id': 'synthetic-A' if n <= 4 else 'synthetic-B',
                                'source_type': 'database', 'source_record_id': f'sim-{n}',
                                'decision_source': 'synthetic-exercise', 'decision': decision,
                                'pre_screen_decision': 'duplicate' if n == 8 else 'retain',
                                **({'duplicate_of': 'r1'} if n == 8 else {})})
        if decision != 'include':
            continue
        data['record_reports'].append({'record_id': f'r{n}', 'report_id': f'p{n}', 'basis': 'simulated record link'})
        data['reports'].append({'report_id': f'p{n}', 'source_id': 'synthetic-library', 'source_report_id': f'doc-{n}',
                                'branch': 'database_register', 'decision_source': 'synthetic-exercise',
                                'retrieval_status': 'not_retrieved' if n == 6 else 'retrieved',
                                'decision': {5: 'exclude', 6: 'not_applicable'}.get(n, 'include'),
                                **({'primary_exclusion_reason': 'wrong_design'} if n == 5 else {})})
    extraction = ['study,tpos,tneg,cpos,cneg']
    for sid, reports, events in [('s1', ('p1', 'p2'), (9, 91, 14, 86)), ('s2', ('p3',), (7, 73, 11, 69)),
                                 ('s3', ('p4',), (15, 105, 13, 107))]:
        data['studies'].append({'study_id': sid, 'basis': 'synthetic trial ID', 'primary_report': reports[0],
                                'event_counts': dict(zip(('tpos', 'tneg', 'cpos', 'cneg'), events)),
                                'bias_review': 'not_run'})
        for report_id in reports:
            data['report_studies'].append({'report_id': report_id, 'study_id': sid, 'basis': 'same synthetic trial ID'})
        extraction.append(','.join([sid, *map(str, events)]))
    write_json(dest / 'screening.json', data)
    flow = counter.compute(data, 'exercise-screening')
    if flow['status'] != 'reconciled':
        raise ValueError(flow['errors'] + flow['unresolved'])
    write_json(dest / 'flow.json', flow)
    table = dest / 'extraction.csv'
    table.write_text('\n'.join(extraction) + '\n', encoding='utf-8', newline='\n')
    estimates, _, _ = meta.analyze_meta(table, timestamp=timestamp)
    write_json(dest / 'synthesis.json', estimates)
    summary = estimates['overall']
    low, high = summary['ci_95']
    counts = {k: v['count'] for k, v in flow['counts'].items()}
    protocol = ("# 独立合成综述练习 / Synthetic systematic review exercise\n\n"
                "仅练习方案、筛选流转和二分类合成。下列记录均为虚构，不能用于补写 BCG 数据集的 PRISMA 流程。没有检索数据库、注册、调阅全文或开展真人双人筛选。\n\n"
                "## 问题与方案 synthetic-visit-v1\n\n"
                "成人出院后，预约提醒相对常规安排是否减少 30 日内首次失约？限平行随机试验，按随机组计每人至多一次失约。预定用 log RR 的 DerSimonian–Laird 随机效应模型，按研究而非报告计权。\n\n"
                "检索练习：在两个模拟来源分别用 `(appointment OR visit) AND reminder AND (missed OR nonattendance)` 起草检索式。真正检索时要另存各库完整策略、日期、限制、原始导出与去重理由。两位筛选者独立判定，分歧交第三人；未取得全文与全文排除分开。\n\n"
                "## 核对记录、报告和研究\n\n"
                f"[逐行记录](screening.json)中 {counts['database_register.records_identified']} 条题录，去重 {counts['database_register.duplicates_removed']} 条。筛选 {counts['database_register.records_screened']} 条，排除 {counts['database_register.records_excluded']} 条。"
                f"寻求报告 {counts['database_register.reports_sought']} 份，未取回 {counts['database_register.reports_not_retrieved']} 份，因设计不符排除 {counts['database_register.reports_excluded']} 份。"
                f"最后 {counts['included.reports']} 份报告对应 {counts['included.studies']} 项研究。对照[计算明细](flow.json)，p1 和 p2 属于同一试验，只从 p1 提取一次。\n\n"
                "[提取表](extraction.csv)中 tpos、tneg 是提醒组失约和未失约人数，cpos、cneg 对应常规组。核对研究编号、主要报告与事件方向后，再看[模型结果](synthesis.json)。\n\n"
                "## 写作示范 / Teaching results\n\n"
                f"In this simulated review, {counts['included.reports']} reports described {summary['k']} distinct trials. The pooled risk ratio for a missed appointment within 30 days was {summary['pooled_rr']:.3f} (95% CI {low:.3f} to {high:.3f}).\n\n"
                "练习：如果将 p2 当成另一项试验，合并权重会怎样改变？如果 p6 后续取回，应先复核哪一步？\n\n"
                "复核提示：先核对试验身份，再更新检索与全文决策。不能因为区间跨 1 就判定两种安排等效。研究少、偏倚和证据确定性均未独立评价，不给临床建议。\n")
    (dest / 'protocol.md').write_text(protocol, encoding='utf-8', newline='\n')


def threshold_exercise(folder):
    data = json.loads((folder / 'results/diagnostic-metrics.json').read_bytes())
    cm = data['confusion_matrix']
    tp, fp, tn, fn = (cm[key] for key in ('tp', 'fp', 'tn', 'fn'))
    exercise = ("# 诊断阈值与分母 / Diagnostic thresholds and denominators\n\n"
                f"模拟数据，非诊疗规则。预设评分 ≥ {data['prespecified_threshold']:.2f} 判阳性，低于阈值判阴性。先按模拟参考标签拆分分母，再核对[四格表](../results/confusion-and-metrics.md)。\n\n"
                f"- 参考阳性 {tp + fn} 例：敏感度 {tp}/{tp + fn}，漏诊比例 {fn}/{tp + fn}。\n"
                f"- 参考阴性 {tn + fp} 例：特异度 {tn}/{tn + fp}，误报比例 {fp}/{tn + fp}。\n"
                f"- 评分阳性中的参考阳性比例为 {tp}/{tp + fp}，不是敏感度；评分阴性中的参考阴性比例为 {tn}/{tn + fn}。\n\n"
                "## 交给导师的问题\n\n"
                "若另一个门诊患病率降低，而敏感度和特异度保持不变，阳性预测值如何变化？请用参考阴性者增加对误报人数的影响解释。抬高阈值时，应一起检查哪些错误？\n\n"
                "## 复核提示\n\n"
                "在上述假设下，阳性预测值降低。对同一评分序列抬高阈值，误报数不会增加，漏诊数不会减少。AUC 描述排序能力，不能代替阈值选择。核实人群、取样过程、参考标准、盲法和排除原因后才能讨论实际场景。\n\n"
                "The cutoff is a simulation input, not an optimized clinical threshold. Compare false negatives and false positives at the intended operating point. Predictive values depend on prevalence.\n")
    (folder / 'qc/threshold-exercise.md').write_text(exercise, encoding='utf-8', newline='\n')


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
        'zh': f'目的：评价模拟评分的判别能力。方法：以模拟二分类标签为参照。结果：{n} 例中，阈值为 {cut:.2f} 时，敏感度为 {sens}，特异度为 {spec}，AUC 为 {auc:.3f}。',
        'zh_limit': '结论：模拟数据不能确定临床决策阈值。',
        'en': f'We compared an index score with binary reference labels in {n} synthetic cases. At a cutoff of {cut:.2f}, sensitivity was {sens} and specificity was {spec}. The AUC was {auc:.3f}.',
        'en_limit': 'Clinical utility remains unknown.',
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
        if key in ('zh', 'en'):
            sections.append(case[key + '_limit'])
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
            "[三处数字绑定](teaching-registry.json)只核对本教学输出。摘要结论、讨论及临床适用性未审，请独立核对后再使用；伦理与披露另查。\n\n"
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
