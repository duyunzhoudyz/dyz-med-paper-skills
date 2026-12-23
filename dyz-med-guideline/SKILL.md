---
name: dyz-med-guideline
description: >-
  按当前适用的医学研究报告规范逐条核对稿件，标记 COVERED、PARTIAL、MISSING、NOT_APPLICABLE，并给出
  可定位的修改建议。当用户明确要检查 CONSORT、STROBE、PRISMA、STARD、CARE、TRIPOD、ARRIVE、SPIRIT
  等规范符合性时使用；笼统稿件诊断、论断证据核查和模拟审稿分别交给相应技能，本技能不出具合规认证。
  Use to check applicable medical reporting guidelines including STROBE, CONSORT and PRISMA.
---

# 医学报告规范逐条核查

## 核心原则

- 先确认研究设计、稿件类型、规范版本和适用扩展，再开始计数。
- 使用官方完整核对表，不凭记忆重建条目。
- 只在稿件中找到可定位证据时标为 `COVERED`。
- `NOT_APPLICABLE` 必须写明理由，不能用于隐藏缺失。
- 报告规范检查评价透明度，不证明研究设计正确、证据可靠或稿件必然可发表。

## 工作流程

### 1. 确认规范

从研究设计、稿件类型和目标期刊要求确定：

- 主规范；
- 版本；
- 适用扩展；
- 期刊自有清单。

优先通过 EQUATOR、规范官网或目标期刊作者指南核实当前版本。当前随机试验结果应使用 CONSORT 2025，试验方案应使用 SPIRIT 2025；不要继续把 CONSORT 2010 或 SPIRIT 2013 当成默认现行版本。

若无法访问当前官方核对表：

1. 使用用户提供的正式清单；或
2. 明确标记为“版本未核实的有限检查”；
3. 不把本地旧版模板的通过结果描述为当前规范完全合规。

### 2. 准备稿件

确认：

- 全文或待检查分节；
- 表格、图、补充材料、方案和注册记录是否纳入检查；
- 稿件版本；
- 目标输出是完整逐条表，还是只列缺失项。

没有全文时，只检查已提供部分，并明确未检查范围。

### 3. 逐条核对

针对 STROBE（`STROBE-Cohort` 34 子项 / `STROBE-CaseControl` 33 子项 / `STROBE-CrossSectional` 32 子项）、`PRISMA-2020`（42 子项）、`CONSORT-2025`（30 主条 / 42 子项）、`STARD-2015`（30 主条 / 34 子项）、`CARE`（13 主条 / 30 子项）、`TRIPOD+AI`（27 主条 / 52 子项），先用随包脚本 `scripts/audit_guideline.py init` 生成绑定当前稿件 SHA-256 的全子项骨架，逐条填写后再运行 `scripts/audit_guideline.py check --manuscript <file>` 强制校验：`COVERED` 必填可定位证据、`PARTIAL` 必填缺失说明、`NOT_APPLICABLE` 必填理由、拒绝漏条/重条/未知编号并核验稿件哈希新鲜度。对官方清单的每个条目记录：

| 字段 | 要求 |
|---|---|
| Item ID | 官方条目号 |
| Requirement | 条目要求的简要转述 |
| Status | COVERED / PARTIAL / MISSING / NOT_APPLICABLE |
| Evidence | 稿件章节、段落、页码、表图或补充材料 |
| Comment | 缺口、冲突或不适用理由 |
| Suggested fix | 需要补什么、放在哪里 |

状态规则：

- `COVERED`：要求被清楚、完整地报告；
- `PARTIAL`：有相关文字，但缺少条目要求的重要组成；
- `MISSING`：在已检查材料中没有找到；
- `NOT_APPLICABLE`：确实不适用，并有研究设计理由。

不要因为稿件“看起来提过”就标为完整覆盖。局部稿件在顶层填写 `scope_item_ids`，例如 `"scope_item_ids": ["13a", "14a", "15"]`。保留骨架的其他行供结构校验，范围外的默认 `MISSING` 不是稿件缺失。不得改成 `NOT_APPLICABLE` 凑分。没有声明范围时，不输出局部覆盖率，也不把整张表视为全文核查。

`evidence` 每项填一个定位。机械定位支持 UTF-8 的 `.md`、`.markdown`、`.txt` 文本。`section:Results` 匹配 Markdown 标题或常用独立章节名；`paragraph:2` 指全文件从 1 开始、按空行或标题分隔的第 2 个正文段落，跳过标题、表题和竖线开头的表格行；`table:S1` 查找独立表题，例如「表 S1：随访」。无标点表题只识别空格后以汉字或大写英文字母开头、且不含句末标点的形式。不能据表题推定表内数值；`quote:纳入 40 人。` 查找唯一的原样短引文。回执只记录来源和行号。重名、重复、旧版、未提供或无法解析都不计已定位。页码与自由描述应按对应排版文件人工复查。

附表在 `init` 与 `check` 都要用 `--attachment <文件>` 显式传入，多个文件重复此参数。条目另填 `"attachment": "supplement.md"` 指定文件名，不填则查正文。脚本只读取显式传入的文件，不按审计表里的路径打开文件。核查时必须同时提供原版本正文。附件缺失或变更只影响引用它的条目，不能拿正文替代。

### 4. 做一致性检查

必要时读取 `templates/data/cross-reference-map.yaml`。该文件只是示例骨架，只有项目中存在对应风险项、GRADE 记录或偏倚工具结果时才交叉核对。

检查：

- 注册记录与稿件结局是否一致；
- 方案、统计分析计划和结果报告是否一致；
- 文中称已完成的偏倚评估、GRADE 或敏感性分析是否有实际产物；
- 表图、补充材料和正文是否互相支持；
- 清单标为 `COVERED` 的条目是否与其他风险记录冲突。

不存在对应项目记录时标为 `UNVERIFIED`，不要编造交叉引用。

### 5. 汇总

分开报告以下结果：

- `contract_status` 及 `check` 退出码只反映表单和版本校验，`valid` 不表示证据已定位。
- `counts` 是原始整张表的填写分布。`applicable_coverage_pct` 是填写覆盖率，即 `COVERED ÷ (COVERED + PARTIAL + MISSING)`。不含 `NOT_APPLICABLE`，分母为 0 时百分比为 `null`，明示「无适用项」。
- `scope_counts` 和 `scope_applicable_coverage_pct` 只统计声明范围。局部稿仅用这组数字说明检查结果，另列 `out_of_scope_items`，不据原表的空行下缺失结论。
- `located_items` 只计能在当前材料中唯一定位的范围内 `COVERED` 项。逐项见 `locations`。未声明范围时只能核查所填位置，不据此判断检查范围。位置存在不说明内容充分。`human_review` 为 `not_run`，须由合适的专业人员另行复核。

将 `MISSING` 和 `PARTIAL` 按以下优先级排列：

1. 会影响读者理解、复现或主要结论解释；
2. 目标期刊明确要求；
3. 重要但不影响核心解释；
4. 编辑性改进。

### 6. 提出修改建议

每条建议说明：

- 要补充的事实或说明；
- 建议章节；
- 需要哪个原始材料核实；
- 若信息不存在，应如何如实披露。

不得为满足清单而虚构随机化、盲法、注册、伦理、样本量计算、分析或数据共享信息。

## 标准输出

```markdown
## 报告规范核查

- 主规范及版本：
- 适用扩展：
- 稿件版本：
- 已检查范围：

### 汇总
- COVERED：
- PARTIAL：
- MISSING：
- NOT_APPLICABLE：
- 结构校验及版本状态：
- 原表填写覆盖率（分子、分母）：
- 声明范围内填写覆盖率（分子、分母）：
- 范围外项数、已定位项数、未定位项及原因：
- 人工审阅状态和待复核事项：

### 逐条核对
| Item | Requirement | Status | Evidence | Comment | Suggested fix |
|---|---|---|---|---|---|

### 优先修复
1.
2.

### 未核实范围
- 
```

## 完成检查

- 研究设计、规范版本和扩展已核实；
- 使用官方完整清单或明确披露有限检查；
- 每个条目只有一个状态；
- `COVERED` 有可定位的稿件证据；
- `NOT_APPLICABLE` 有明确理由；
- 百分比分母已说明；
- 所有缺失项有可执行且不虚构事实的建议；
- 结果没有被描述为合规认证或录用保证。

## 结构化清单与机械核对边界

`data/structured-checklists.json` 收录 6 类规范的 8 套清单，共 299 个本地子项。执行 `python -B scripts/audit_guideline.py review --guideline STROBE-Cohort` 查看队列 34 项的来源、原编号、版本、适用条件和差异。省略 `--guideline` 可导出全部记录。以[版本索引](references/versioned-guidelines.md)所列的官方清单为准，AI 对照、表单有效和文本定位均不构成合规认证。

## 版本记录

按[版本索引](references/versioned-guidelines.md)定位官方来源并保存实际取得的版本、日期、文件哈希和扩展适用性；索引不能代替完整官方清单。

## 配套资源

- `templates/checklists/consort-2010-legacy.md`：历史版 CONSORT 2010 骨架，仅用于旧版对照，不用于当前 RCT 默认检查。
- `templates/data/cross-reference-map.yaml`：项目交叉核对示例骨架。
- `examples/worked-example-consort.md`：基于历史版清单的虚构教学示例。
- `references/references.md`：报告规范版本与官方来源。
