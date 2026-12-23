# 可复现教学案例 / Reproducible teaching cases

在新的空目录运行 `python -B scripts/build_demos.py --out-dir .tmp/my-demos`。点击案例打开双语摘要、英文教学全文、导师意见、来源记录及 Word 审阅稿。

以下规范仅核对结果摘录中的选定条目，不代表全文合规或完成专家审阅。BCG 是既有汇总数据再分析，不是新完成的系统综述。

Selected reporting items only. No clinical certification, Word visual review or new systematic search.

| Demo | 研究类型 | 数据来源说明 | 覆盖工具链 |
|---|---|---|---|
| [01_cohort_strobe](01_cohort_strobe/README.md) | 观察性队列（STROBE-Cohort 34 子项） | 固定随机种子合成生存队列（N=240，无真实患者） | PHI 扫描 → 纯基线 Table 1 (多分类 SMD) → 真实 KM+Log-rank+风险表 SVG → 风格检查 → 保护数一致校验 → 证据审计 → STROBE-Cohort → Word 原生修订稿 |
| [02_bcg_meta_prisma](02_bcg_meta_prisma/README.md) | 系统综述/Meta（PRISMA-2020 42 子项） | Colditz et al., *JAMA* 1994 公开 13 项 BCG 试验数据（含真实纬度与分配方式） | DL 合并+95% PI+纬度亚组+留一法 → 发表级森林图 SVG → 13 项偏倚未评价示意图 → PRISMA-2020 |
| [03_diagnostic_stard](03_diagnostic_stard/README.md) | 诊断准确性（STARD-2015 34 子项） | 固定随机种子合成诊断队列（N=300，无真实患者） | 2×2 表 + Wilson 95% CI + PPV/NPV/LR + DeLong AUC 95% CI → ROC 曲线 SVG → 证据审计 → STARD-2015 |
