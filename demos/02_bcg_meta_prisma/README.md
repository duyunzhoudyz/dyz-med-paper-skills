# Demo 02: BCG Meta-Analysis Workflow (PRISMA-2020)

- **Data source**: Colditz et al., *JAMA* 1994 (13 trials, `metafor::dat.bcg` 2×2 counts, latitude `ablat`, and `alloc`). Existing dataset only; no new search or full-text review. No test of subgroup differences.
- **Pooled RR (DL)**: 0.490 (95% CI 0.345–0.695; 95% PI 0.14–1.77), I²=92.1%
- **Latitude subgroups**: ≥35° RR=0.30 (I²=75.4%) vs <35° RR=0.76 (I²=72.0%)
- **Leave-one-out range**: RR 0.45–0.54
- **Forest SVG provenance**: `consistent` (`figures/figure1-bcg-forest.svg`, scope=`hash_and_computation_bound`)
- **Risk of bias**: unassessed in every domain. The figure is a blank teaching template.
- **PRISMA-2020 · 2020**：仅结果摘录。结构校验：valid。范围内已填覆盖 5，部分 0，缺失 1（覆盖率 83.3%）；能定位 5，范围外 36。人工未审，不代表全文合规。[Selected items only](qc/prisma-audit-summary.json)
- [系统综述练习：从方案到筛选、提取和合成](review-exercise/protocol.md)。单独的合成数据，与 BCG 研究没有对应关系。
- [双语教学稿](manuscript/teaching-draft.md) · [导师体检与修回](qc/mentor-review.md) · [Word 审阅稿](delivery/teaching-review.docx)
