---
name: dyz-med-manuscript-diagnose
description: >-
  对用户已有的医学稿件、部分草稿、摘要、表格、拒稿信或审稿意见做只读现状诊断，给出材料清单、当前阶段、
  主要科学与写作风险、投稿准备度和优先级。当用户想先知道“这篇稿子现在有什么问题、下一步怎么走”时使用；
  本 Skill 不直接改写稿件，具体修订交给 dyz-med-revision 或分节 Skill。
  Use for read-only manuscript assessment and revision priorities.
---

# 现有医学稿件诊断

## 入口边界

适用于已有材料的整体体检。只核查引用用 `dyz-med-evidence-audit`；只核对报告规范用 `dyz-med-guideline`；
需要全面模拟审稿用 `dyz-med-review`；明确要求修改则在诊断后转 `dyz-med-revision`。

## 核心原则

1. 原稿和原始附件只读。默认在对话中回答；请求保存报告时才另存，不覆盖已有文件，不写回项目状态。
2. 诊断是快速分诊，不冒充完整统计复核、证据审计、报告规范认证或真实同行评议。
3. 不根据“像 AI 的文风”推断作者是否使用 AI；披露状态只依据作者说明和稿件中实际声明。
4. 不把缺少某个常见附件自动判为错误；先核对稿件类型和目标期刊。
5. 任何“可投稿”判断都附范围与限制，不保证接收。

## 输入处理

接受粘贴文本或常见文档格式。优先使用当前环境可用的文档/PDF解析能力，按章节读取，并在需要时提取表格和
图题；工具不可用时采用本地只读转换或要求用户提供可读版本。记录：

- 原始文件名、格式和版本；
- 实际读取到的页码或章节；
- 表格、图片、批注和修订痕迹是否完整；
- 解析失败、乱码或可能丢失的内容。

不要把图片中的表格当作可靠数据，除非 OCR 或人工转录已经核对。

## 工作流

### 1. 建立材料清单

盘点标题、摘要、引言、方法、结果、讨论/结论、表格、图片、补充材料、参考文献、伦理与注册说明、
数据可用性、作者贡献、利益冲突、资助和投稿信。状态使用 `present`、`partial`、`missing`、
`not_applicable` 或 `unreadable`。

### 2. 判断稿件类型与阶段

识别原创研究、随机试验、观察性研究、诊断研究、预测模型、系统综述、范围综述、病例报告、定性研究等，
并判断为提纲、部分草稿、完整初稿、修回、拒稿后恢复或仅待格式化。无法确认时说明依据和不确定性。

### 3. 做快速质量扫描

检查但不限于：

- 研究问题、设计、主要结局与结论是否对齐；
- 方法是否足以理解样本来源、变量、偏倚控制和分析；
- 样本量、事件数、效应量与置信区间是否跨节一致；
- 结果是否混入解释，观察性研究是否出现因果泄漏；
- 摘要是否与正文一致；
- 表图是否被正文引用、编号是否完整；
- 引用、伦理、注册、作者与数据共享是否存在明显缺口；
- 审稿意见或拒稿决定是否已经得到逐条回应。

### 4. 快速映射报告规范

指出可能适用的当前报告规范，并列出最明显的缺项。这里只做粗筛；具体条目、版本和合规结论交给
`dyz-med-guideline`。

### 5. 分级风险

使用：

- `critical`：可能改变结论可信度、涉及数据/伦理/注册真实性或明显数值冲突；
- `major`：投稿前通常需要实质修订；
- `minor`：局部文字、结构或格式问题；
- `suggestion`：可选优化。

优先使用同一版本现有的结果、证据、规范、注册与修回记录。按稿件版本和来源哈希核对，旧版保留历史但标为待重核。未运行、缺附件及范围外分开列出，不把未提供的章节算作缺失。只在明确请求综合核查时执行可用的只读专项步骤，不重算统计或代做专业判断。

沿用问题编号，跨章节同一冲突列一次，保留每处原句、定位、证据位置和版本。逐项说明影响、动作、责任人、复核条件和状态。只暂停相关结论的确认，不影响其他章节。不能确认来源时并列候选，不替作者选数。

### 6. 给出优先顺序

先处理源事实和方法问题，再处理结果一致性、证据、结构语言和格式。推荐一个最合适的下一 Skill，并说明
为什么；不自动调用后续 Skill。

## 输出

首屏最多列三项，按严重度排序，注明其余数量及其中的严重问题数，完整清单附后。只问「先看」不生成改稿、回复信或新分析。只有用户要文件时，另存以下材料：

- `paper/diagnostics/manuscript-diagnostic-report.md`
- `paper/runtime/asset-inventory.yaml`
- `paper/runtime/extraction-warnings.md`（如有解析问题）

已有结构化发现时，可用 [只读汇总器](scripts/review_findings.py) 核实版本、合并同一编号和统计有效关闭。脚本不搜索新的医学问题。

### 本地只读汇总 / Read-only triage

```text
python -B <本技能目录>/scripts/review_findings.py qc/first-look.json --root .
```

在论文项目目录执行。由助手从已有检查整理输入，不要求作者填写。`manuscript` 是项目内 UTF-8 原稿的 `{path, sha256}`，`not_run` 是未执行的检查名数组。`findings` 的每一行提供 `id`、`severity`、`location`、`quote`（唯一原文）、`source`（同形文件绑定）、`source_locator`（来源原文唯一短引文）、`impact`、`action`、`owner_role`、`recheck`。同一编号按出现位置各填一行。无来源时 `source` 为 null，说明缺什么，不能关闭。表格或报告无法定位时保留原始报告并转人工，不伪造短引文。

`status` 默认 `open`。已明确复核的行另填 `verified_closed`、`verification_check_id` 和独立 `evidence:{path,sha256}`。该 UTF-8 JSON 记录的 `id` 对应复核编号、`issue_id` 对应问题编号，保留 `manuscript`、`source`、`quote`、`source_locator`、`reviewer_role`。只有 `execution_status: completed`、`applicability: applicable`、`domain_result: {namespace: issue_review, value: supports_closure}` 且全部定位和字节匹配，才计入有效关闭。输入变化后保留历史，逐条重核。脚本不能识别虚假签名，也不从数值对账推断医学正确性。

Output goes to stdout only. Exit 0 means no open items in the supplied list, 1 means pending findings or unverified manuscript, 2 means blocked input. Review `not_run` separately. This does not inspect unlisted risks or authenticate reviewers.

## 验收标准

- 已读材料与未读材料边界清楚；
- 稿件类型、阶段和适用规范有依据；
- 每条高优先级问题有准确位置和下一动作；
- 未改写原稿、未编造缺失事实、未凭文风推断 AI 使用；
- 推荐下一步与诊断结果一致。

## 配套资源

- [诊断报告模板](templates/diagnostic-report-template.md)
- [虚构拒稿示例](examples/worked-example-rejected-manuscript.md)
- [参考规范](references/references.md)
