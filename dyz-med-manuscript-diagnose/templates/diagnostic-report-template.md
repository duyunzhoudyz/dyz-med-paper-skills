# 稿件诊断报告骨架（模板）

用途：`/dyz-med-manuscript-diagnose` Phase 6 输出的诊断报告可直接照此骨架填写。本模板只做骨架陈列，不
包含任何真实稿件的内容——所有方括号占位符需要根据实际稿件填写。

## Manuscript Diagnostic Report

### 先看这一页

本次只读：[版本、实际读取的章节与附件、稿件指纹]。未执行：[专项检查及原因]。过期：[输入变化及待重核项]。

按严重度列最多三项：[问题编号、原句及位置、来源位置、影响、建议动作、负责人、复核条件与状态]。其余 [数量] 项，其中 critical [数量] 项。完整记录见下文。

### 1. 稿件身份
- 稿件类型：[原创研究 / 综述 / 系统综述 / meta分析 / 病例报告 / 病例系列 / 诊断性研究 / 预后研究 /
  预测模型研究 / 定性研究 / QI研究 / 卫生经济学研究]
- 目标期刊：[已知期刊名 / NOT SPECIFIED]
- 当前阶段：[IDEA_ONLY / OUTLINE / PARTIAL_DRAFT / FULL_DRAFT_V0 / FULL_DRAFT_V1 / REJECTED /
  REVISION_AFTER_REVIEW / READY_FOR_FORMATTING / FORMATTED]
- 语言：[中文 / 英文 / 混合]

### 2. 资产清单
| 章节 | 状态 | 备注 |
|------|------|------|
| 标题 | PRESENT / MISSING / NEEDS WORK | |
| 摘要 | PRESENT / MISSING / NEEDS WORK | |
| 引言 | PRESENT / MISSING / NEEDS WORK | |
| 方法 | PRESENT / MISSING / NEEDS WORK | |
| 结果 | PRESENT / MISSING / NEEDS WORK | |
| 讨论 | PRESENT / MISSING / NEEDS WORK | |
| 表格（数量） | PRESENT (N=?) / MISSING | |
| 图片（数量） | PRESENT (N=?) / MISSING | |
| 参考文献（数量） | PRESENT (N=?) / MISSING | |
| 伦理声明 | PRESENT / MISSING | |
| 数据共享声明 | PRESENT / MISSING / GENERIC | |
| AI使用披露 | PRESENT / ABSENT / NOT ASSESSED / NOT APPLICABLE | 仅依据作者说明和实际声明，不凭文风推断 |
| CRediT作者贡献 | PRESENT / MISSING | |
| 利益冲突声明 | PRESENT / MISSING | |
| 基金资助声明 | PRESENT / MISSING | |

分别列出已见、部分、缺失、不适用、范围外和不可读的材料。只针对约定范围判断缺项，不使用固定总分。

### 3. 科学与方法学风险（分级问题清单）
| 编号 | 分级 | 原句与全部定位 | 来源及版本 | 影响 | 动作与责任人 | 复核条件和状态 |
|---|---|---|---|---|---|---|
| [沿用原编号] | critical / major / minor / suggestion | [章节与段落] | [表格行列或原文] | [影响的结论] | [谁补什么] | [执行、适用、时效、支持判断及复核证据] |

同一冲突保留全部位置，不重复计数。严重问题只暂停相应结论的确认。

### 4. 写作与结构问题
- 结构：[IMRaD顺序是否正确？是否有缺失章节？]
- 统计报告：[是否有裸P值？是否缺置信区间？观察性研究是否有因果语言？]
- 字数/密度：[是否在常见期刊限制范围内？]
- 语言质量：[语法、时态、语态问题记录]

### 5. 报告规范差距（快速扫描，非逐条核对）
- 适用规范：[CONSORT 2025 / STROBE / PRISMA 2020 / STARD / CARE / TRIPOD+AI / ARRIVE / SPIRIT / MOOSE / 无]
- 关键缺失条目速览：[列出明显缺失的必需条目；完整逐条核对建议使用 `/dyz-med-guideline`]

### 6. 期刊就绪度估计
- 就绪度：**NOT READY** / **NEEDS MAJOR REVISION** / **NEEDS MINOR REVISION** / **READY**
- 若已知目标期刊：与期刊要求（摘要格式、字数限制、引用格式）的匹配情况

### 7. 优先级清单
按 critical、major、minor、suggestion 汇总尚未关闭的问题编号。单列已回复、已修改及有独立证据的有效关闭数；回复不等于修改。

### 8. 建议下一步技能
→ `/dyz-med-revision`（内容需要修改时，最常见）
→ `/dyz-med-methods` / `/dyz-med-results` / `/dyz-med-discussion`（具体章节不完整时）
→ `/dyz-med-review`（草稿已准备好接受全面审阅时）
→ `/dyz-med-journal-finder`（怀疑期刊不匹配时）
→ `/dyz-med-export`（仅需格式化时）
→ `/dyz-med-ideate`（研究问题需要根本性重新考虑时）
