# 导师讨论单 · STARD（模拟，未独立复核）

## 先看：只读体检

STARD-01 · major · 结论与讨论。模拟预设阈值没有临床依据。AUC 不能代替特定阈值下漏诊与误报的权衡。

依据：[diagnostic-metrics.json](../results/diagnostic-metrics.json)，`input.n, prespecified_threshold, confusion_matrix, sensitivity_wilson_95ci, specificity_wilson_95ci, roc_auc, roc_auc_delong_95ci`。[四格表及区间](../results/confusion-and-metrics.md)；[ROC 曲线](../figures/figure1-roc.svg)。

影响：超出资料支持范围。责任人：作者与方法学审阅者。请临床与统计审阅者核对阈值依据、参考标准、阅片盲法与目标人群。材料不足时只讨论模拟结果。

- **STARD-2015 · 2015**：仅结果摘录。结构校验：valid。范围内已填覆盖 2，部分 1，缺失 0（覆盖率 66.7%）；能定位 2，范围外 31。人工未审，不代表全文合规。[Selected items only](stard-audit-summary.json)

## 请改：单独授权后的示范

False positives and false negatives occurred despite discrimination across thresholds. The simulated class distribution determines the predictive values in this example. Neither an optimal clinical threshold nor clinical benefit can be inferred without independent evaluation in the intended population.

回复示范：We distinguish the fixed simulation cutoff from clinical threshold selection. There was no clinical validation.

复核位置：[教学稿](../manuscript/teaching-draft.md) 的 Discussion。状态：有建议稿，未获作者确认，未关闭。请对照来源和上下文独立复查。

[三处数字绑定](teaching-registry.json)只核对本教学输出。摘要结论、讨论及临床适用性未审，请独立核对后再使用；伦理与披露另查。

## 迁移练习

新材料：外院患病率更低。即使敏感度和特异度不变，阳性预测值还会相同吗？请解释分母变化。
