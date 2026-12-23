# Demo 03: Diagnostic Accuracy Workflow (STARD-2015)

- **Data note**: Deterministic synthetic diagnostic cohort (seed=20261123, N=300, realistic overlapping biomarker scores), zero real patient data.
- **Confusion matrix**: TP=94, FN=16, FP=47, TN=143
- **Accuracy metrics**: Sens=85.5%, Spec=75.3%, PPV=66.7%, NPV=89.9%, AUC=0.873 (95% CI 0.833–0.912)
- **ROC SVG provenance**: `consistent` (`figures/figure1-roc.svg`, scope=`hash_and_computation_bound`)
- **Evidence audit**: `consistent` (`qc/evidence-audit-report.json`)
- **STARD-2015 · 2015**：仅结果摘录。结构校验：valid。范围内已填覆盖 2，部分 1，缺失 0（覆盖率 66.7%）；能定位 2，范围外 31。人工未审，不代表全文合规。[Selected items only](qc/stard-audit-summary.json)
- [阈值和分母练习：漏诊、误报及预测值](qc/threshold-exercise.md)
- [双语教学稿](manuscript/teaching-draft.md) · [导师体检与修回](qc/mentor-review.md) · [Word 审阅稿](delivery/teaching-review.docx)
