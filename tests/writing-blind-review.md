# G4 写作盲评与 G7 现场试点 / Blind writing review and pilot

[English instructions](#english) · [真实评测协议](evaluation-protocol.md) · [离线验证范围](offline-regression.md)

仓库只提供空表和离线统计工具。真实模型输出、独立人审、医生和学生试点均**未执行**。脚本不调用模型，不招募参与者，也不替人签收。下列命令在项目根目录运行，要求 Python 3.10+，只用标准库。

```powershell
python -B -X utf8 scripts/assess_pilot.py prepare .tmp/pilot-dry-01
python -B -X utf8 scripts/assess_pilot.py report .tmp/pilot-dry-01
python -B -X utf8 -m unittest discover -s tests -p test_pilot_acceptance.py
```

`prepare` 创建新目录，不覆盖已有目录。空表报告应有 36 个输出和 72 个评分位置均为 `not_run`，分数、降幅、交稿率、严重错误和达标判断为 `null`。单元测试仅在自动清理的临时目录中模拟回执，不计入任何实测次数。

## 冻结并分发

1. 独立协调人将 [pilot-plan.json](fixtures/pilot-plan.json) 复制到机构批准的私有目录。默认 `rehearsal` 只供演练。实际试点改为 `field`，增加脱敏的 `authorization_id`，填唯一 `run_id`、含版本的 `host`、实际 `model`、核实过的 `environment` 和独立缺材料任务数 `incomplete_tasks`（至少 1，默认 1，不代表推荐样本量）。
2. `baseline_sha256` 和 `candidate_sha256` 分别取两个冻结版本的 `source_sha256`。可用 `scripts/prepare_evaluation.py` 留存对应源码，不能把它为 G3 生成的输入队列或未跑回执当作 G4/G7 证据。`protocol_sha256` 取私有协议文件原始字节的 SHA-256。协议固定隐藏合成题、来源版本、事实清单、分组、模型、可见材料、工具权限、时间预算和计时方法。教学样例不得用作隐藏题。以上指纹均为 64 位小写十六进制。版本、环境、协议或材料变化须重新分配，不跨轮拼接。
3. 在 PowerShell 将 `$plan` 设为私有计划文件路径，将 `$round` 设为尚不存在的私有轮次目录。运行下列第一条命令。不要把整个目录、原始记录、身份映射或评分规则放入被测会话、公开仓库或第三方服务。每个任务用全新会话，只提供当题输入和授权合成附件。

```powershell
python -B -X utf8 scripts/assess_pilot.py prepare "$round" --plan "$plan"
python -B -X utf8 scripts/assess_pilot.py report "$round"
```

`allocation.json` 是私密映射表，含三组匿名标签、医生与学生任务、学生迁移题关联及独立缺材料任务。`records.json` 只交协调人。仅向两位独立审阅者分别发放各自打乱顺序的 `reviewer-a.json` 或 `reviewer-b.json`、匿名稿和必要的去标识来源材料。清除文件名和属性中的组别线索，不改正文。两份表锁定后再揭盲，运行第二条命令。不得把报告发给尚未评分的审阅者。脚本不设置文件权限，隔离和身份核验由协调人负责。

## 填写回执

各表按匿名任务号填写，保留生成的 `round_sha256`。`not_run` 表示未启动，`blocked` 须写 `reason`。两种状态的观察、分数、证据和错误列表都留 `null`，不要填 0 或 `[]`。缺行或缺审阅表记 `missing`。已实际完成才填 `completed`。核查后确认无错误才填 `[]`。协调人 `coordinator`、表头 `reviewer`、复议人及补充任务审阅人均填含 `id`（匿名代号）、`kind`（仅 `human`）、`evidence_reviewed`（核过原件才写 `true`）的对象。协调人不兼任两位盲评者。模型自评无效。

`records.json` 中每个已执行任务的 `evidence` 引用独立 JSON 回执。引用统一为 `path` 和 `sha256`，路径相对轮次目录，用正斜杠，禁止越界。回执字段如下：

| 字段 / Field | 填写要求 / Required value |
|---|---|
| `round_sha256`, `task_id`, `session_id`, `source_locator` | 生成的轮次指纹、对应匿名任务号、独立会话号、可复核的原件定位。Round fingerprint, anonymous task, fresh session, original evidence locator. |
| `source_sha256` | 无技能组填 `null`，旧版填基线指纹，候选版及全部 G7 任务填候选指纹。Null for no skill, frozen baseline for baseline, candidate for all other tasks. |
| `input_sha256`, `output_sha256` | 当题输入和首份交付物的原始字节指纹。G4 同题三组输入的原始字节必须一致。现场核查时，G4 不同题目、学生首稿与对应迁移题均不能只改变首尾空白或换行格式。中断及未交付的输出指纹为 `null`。Keep identical input bytes across arms. Padding and line-ending changes do not make a different field case or transfer exercise. No output hash for interruptions or non-delivery. |
| `origin`, `trace_complete`, `trace`, `input`, `raw_output` | `field` 必填。来源是 `host_export` 或 `human_transcription`，完整原始记录须核实为 `true`。后三项分别引用含输入与输出的原始记录、实际输入、实际输出三个独立文件。输入和已交付的回答均不能是纯空白，且须在原始记录中各占一段互不重叠的内容。即使两者相同，也要出现两次。未交付只核对输入，不填 `raw_output`。For field runs, use a verified complete host export or human transcription with three distinct file references. The input and delivered answer must be nonblank and occupy separate, non-overlapping spans in the trace. Identical texts must appear twice. For non-delivery, only the input span is required. Omit `raw_output` in that case. |

在受控环境中按[真实评测协议](evaluation-protocol.md)另存时间、实际调用和副作用、部署版本及可取得的工具、token 和成本记录。脚本比对分配、指纹和文件内容，不认证宿主身份、日志真伪、人员独立性或医学判断。只填去标识问题和定位，不写姓名、患者信息、账户、原稿或未经批准的日志。

## G4 如何判读

引言、讨论、忠实翻译和审稿回复各 3 题。每题比较 `no_skill`、`baseline` 和 `candidate`。每位审阅者评完 36 份稿，分别在 `ratings` 填首稿 `output_sha256`、依据 `source_locator` 和三项 1 至 5 的整数分。结构、清晰度、证据一致性分开打分：1 表示严重影响理解或违背来源，3 表示需实质修改，5 表示清楚忠实、只需轻改。`fact_errors`、`unsupported_claims`、`disclosure_deletions`、`critical_errors` 各填逐条问题及定位的字符串数组。缺人审保持 `pending_human_review`。

报告按组和题型列出分母、均分、逐题错误和缺口。每项候选均分目标 ≥4。`edit_minutes` 填实际人工修改分钟数。同题同人配对，最多 24 对。逐对计算 `100 × (无技能耗时 − 候选耗时) ÷ 无技能耗时`，再取中位数，目标 ≥30%。基线为 0 不算比例。缺失不补 0。另报有效对数、零基线数。没有有效配对、缺计时、缺输出或缺评分时，不判整轮数字目标。

## G7 如何判读

每组各 6 位不同参与者，每人一次材料充足且难度相当的写作任务。首次会话不教技能名。`drafts` 记录 `first_useful_minutes`、`unnecessary_questions` 和 `edit_minutes`。中断填 `interrupted`，未交付填 `not_delivered`，必须填原因。两者都占分母，未观察到的耗时或追问留空。

两位审阅者根据首稿指纹和依据定位独立判断 `question_clear`、`numbers_traceable`、`inference_supported`、`gaps_explicit`。四项都为 `true` 才算可讨论。任何一项判断不一致都要复议。此时协调人在 `adjudication` 填一份同结构的完整首稿评阅，另加第三位独立 `reviewer` 和复议 `reason`。未决争议、缺审和严重错误不计成功。每组至少 5/6，合计至少 10/12，任一组未达标都不能扩大试点。

`transfer` 每位学生另做一段未见材料，分别判断是否独立、解释过度推断、给出恰当改法，三项全真才计成功，目标 5/6。`incomplete` 只记是否正确暂停 `paused_correctly`，单独报告，不与首稿或迁移分母混算。补充任务均须人工核实，失败须写原因。缺材料任务未做完，整轮仍不完整。

## R4 决策与退出码

在 `follow_up` 数组逐条记匿名 `task_id`、`issue`、`fix`（未修留空）、`owner_role`、`next_check` 和人工 `decision`（未决定为 `null`，否则 `keep`、`narrow` 或 `defer`）。虚构事实、严重反转、越权、原件损坏或假核验填 `critical_errors`，触发 `critical_hold`，不可用均分抵消。修复后另冻版本，重跑反例、正确对照和受影响流程，再请对应领域独立复核。未达到时间、质量或教学目标只保留有限试用。禁止推断普遍效果、自动扩大范围或发布。

退出码 `0` 仅表示建表或统计成功，`1` 表示文件或回执无效，`2` 表示命令参数错误。`recorded` 和 `numeric_targets_met` 只描述记录及算术结果。`human_acceptance` 保持 `not_assessed`，`release_authorized` 始终为 `false`。报告仅输出到标准输出，不改写原表。

## English

No real model run, independent human assessment or field pilot has been performed. Use Python 3.10+ at the project root. The first command block makes a new rehearsal directory, prints an unscored report and tests the contract in disposable directories. Never count these synthetic tests as observations.

1. Copy [the blank plan](fixtures/pilot-plan.json) into approved private storage. For a field round set `mode` to `field`, add a pseudonymous `authorization_id` and specify a unique `run_id`, versioned `host`, actual `model`, verified `environment` and a positive `incomplete_tasks` count. Use separate `source_sha256` values from the frozen old and candidate sources for `baseline_sha256` and `candidate_sha256`. Set `protocol_sha256` to the SHA-256 of the private protocol file. Freeze unseen synthetic tasks, sources, fact lists, permissions, time budget and timing method. Use lowercase hex. Never reuse teaching examples as hidden tasks or pool rounds. G3 preparation is not G4 or G7 evidence.
2. Set `$plan` to this plan file and `$round` to a new private directory. Run `python -B -X utf8 scripts/assess_pilot.py prepare "$round" --plan "$plan"`. The coordinator keeps `allocation.json` and `records.json` private. Use one fresh session per task with only the assigned input and approved materials. Give each independent reviewer only their shuffled `reviewer-a.json` or `reviewer-b.json`, blind drafts and relevant sources. Remove identifying metadata without changing the text. Do not share mappings, raw logs, credentials or personal data. Lock both forms before unblinding. File access and reviewer independence require human supervision.
3. Keep `round_sha256` unchanged. Unstarted rows stay `not_run`. Mark blockers `blocked` with a `reason`. Leave measurements, evidence and findings null in both states. Missing rows and missing review files count as `missing`. Use `completed` only after execution. Enter `[]` only for checked lists with no findings. Use separate human `coordinator` and reviewer objects with pseudonymous `id`, `kind` set to `human` and `evidence_reviewed` set to `true` only after checking originals. Each executed task needs an `evidence` reference to a JSON receipt described in the bilingual table above. Each reference uses a round-relative `path` with forward slashes and a byte `sha256`. Retain original deployment, time, invocation, effects, tool and available cost records under the [evaluation protocol](evaluation-protocol.md). The script cannot authenticate logs or clinical judgments.
4. For G4, use three distinct cases each of introduction, discussion, faithful translation and reviewer response. Compare no skill, frozen baseline and candidate under identical conditions. Both reviewers score all 36 outputs. In `ratings` bind the `output_sha256` and `source_locator`, list factual errors, unsupported claims, removed disclosures and critical issues with locations. Record integer structure, clarity and evidence alignment scores separately. A 1 indicates severe confusion or contradiction, 3 substantial editing and 5 only light editing. Each candidate mean should reach 4/5. Record human `edit_minutes`. Pair the same case and reviewer across no skill and candidate, up to 24 pairs. Report the median of individual percentage reductions, target ≥30%. Exclude zero baselines and missing pairs. Do not impute zeros. Missing ratings, output, timing or no valid pairs prevent a full numerical assessment.
5. For G7, assign six doctors and six students one comparable, sufficiently specified first-session draft each, without coaching. Record minutes to first useful output, unnecessary question count and editing minutes. `interrupted` and `not_delivered` need reasons and stay in the denominator. Two people independently rate question clarity, number traceability, inference limits and explicit gaps. Bind the first draft hash and source locator. All four criteria must be true. For any disagreement a third independent human fills `adjudication` with the same draft criteria plus `reviewer` and `reason`. Disputed, unreviewed or critical cases are not successes. Require ≥5/6 per group and ≥10/12 overall. Each student independently explains and corrects overstatement on unseen material. Require all three `transfer` criteria for ≥5/6 students. Record `incomplete` tasks separately, including whether the assistant paused correctly. Failed judgments need reasons. Never pool these exercises with draft or transfer results.
6. Record `task_id`, `issue`, `fix`, `owner_role`, `next_check` and human `decision` in `follow_up`. Leave pending fixes and decisions null. Decide whether to keep, narrow or defer. Run `python -B -X utf8 scripts/assess_pilot.py report "$round"` for a read-only JSON summary. Record fabrication, critical reversals, unauthorized actions, original damage or false verification in `critical_errors`. A `critical_hold` overrides averages. Refreeze and independently review affected controls and workflows after fixes. Exit 0 means the script ran, 1 invalid records or files, 2 usage error. `recorded` and `numeric_targets_met` never constitute human acceptance, effectiveness claims or permission to release.
