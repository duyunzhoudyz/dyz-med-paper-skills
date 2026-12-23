# 导师讨论单 · STROBE（模拟，未独立复核）

## 先看：只读体检

STROBE-01 · critical · 结论与讨论。原稿 results-v1.md 的 “which proves exposure prevented events” 把观察性关联写成预防效果。

依据：[km-results.json](../results/km-results.json)，`groups.Exposed / groups.Unexposed: n, events, survival_at_ticks[36.0]; log_rank_test.p_value`。基线表 [Table 1](../results/table1.md)；[KM 曲线和风险表](../figures/figure1-km.svg)。

影响：超出资料支持范围。责任人：作者与方法学审阅者。保留组别、时间和曲线检验，删除疗效归因。若主张校正后仍有关联，请先提供获批方案及对应估计和区间。

- **STROBE-Cohort · 2007 (v4, Cohort)**：仅结果摘录。结构校验：valid。范围内已填覆盖 1，部分 4，缺失 0（覆盖率 20.0%）；能定位 1，范围外 29。人工未审，不代表全文合规。[Selected items only](strobe-audit-summary.json)

## 请改：单独授权后的示范

The exposed group had higher estimated event-free survival. The log-rank test compares curves, not the causal effect of exposure. Differences in disease severity or loss to follow-up could contribute to this contrast. Review baseline balance, censoring and a prespecified adjustment plan before interpreting clinical relevance.

回复示范：We now describe an unadjusted association. We have not fitted an adjusted model.

复核位置：[教学稿](../manuscript/teaching-draft.md) 的 Discussion。状态：有建议稿，未获作者确认，未关闭。请对照来源和上下文独立复查。

[三处数字绑定](teaching-registry.json)只核对本教学输出。摘要结论、讨论及临床适用性未审，请独立核对后再使用；伦理与披露另查。

## 迁移练习

新材料：复诊组再入院比例较低，未校正基线严重程度。怎样表述结果？请指出一个可能的混杂因素。
