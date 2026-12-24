<!-- README_SYNC: source=working-tree; updated=2026-12-24 -->

<p align="center">
  <strong>简体中文</strong> · <a href="README_EN.md">English</a>
</p>

<h1 align="center">DYZ MedPaper</h1>

<p align="center">
  <strong>为中国医生和医学研究生设计的 32 个医学论文写作与科研 Agent Skills</strong><br>
  在 Claude Code 或 Codex 里用中文讨论研究，写中英文稿件。对照结果表核对摘要里的数字，逐条检查审稿回复是否落实到了正文。
</p>

<p align="center">
  <a href="https://github.com/duyunzhoudyz/dyz-med-paper-skills"><strong>在 GitHub 点亮 Star</strong></a>，写下一稿或收到审稿意见时，方便回来查用。
</p>

<p align="center">
  <a href="https://github.com/duyunzhoudyz/dyz-med-paper-skills/stargazers"><img src="https://img.shields.io/github/stars/duyunzhoudyz/dyz-med-paper-skills?style=flat-square" alt="GitHub Stars"></a>
  <a href="https://github.com/duyunzhoudyz/dyz-med-paper-skills/releases"><img src="https://img.shields.io/badge/version-0.3.0--stable-16756B?style=flat-square" alt="Version: 0.3.0-stable"></a>
  <a href="#skills"><img src="https://img.shields.io/badge/Agent_Skills-32-16756B?style=flat-square" alt="32 Agent Skills"></a>
  <a href="https://github.com/duyunzhoudyz/dyz-med-paper-skills/actions/workflows/check.yml"><img src="https://img.shields.io/github/actions/workflow/status/duyunzhoudyz/dyz-med-paper-skills/check.yml?branch=main&amp;label=offline%20checks&amp;style=flat-square" alt="Offline checks on main"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm_Noncommercial_1.0.0-555555?style=flat-square" alt="PolyForm Noncommercial License 1.0.0"></a>
</p>

<p align="center">
  <a href="#quick-start"><strong>快速开始</strong></a> · <a href="#skills">按任务找技能</a> · <a href="demos/README.md">三套教学案例</a> · <a href="https://duyunzhoudyz.github.io/dyz-med-paper-skills/">中文文档</a> · <a href="https://duyunzhoudyz.github.io/dyz-med-paper-skills/en/">English docs</a>
</p>

<p align="center">
  <a href="docs/assets/medpaper-scan.mp4"><img src="docs/assets/medpaper-scan.gif" width="704" alt="给论文做一次 CT：从一句结论追到 240 条合成随访记录，再看中英摘要和 Word 修订稿"></a><br>
  <a href="docs/assets/medpaper-scan.mp4"><strong>给论文做一次 CT</strong> · 42 秒无声演示（MP4）</a> · <a href="demos/01_cohort_strobe/delivery/results-tracked-v1-to-v2.docx">下载 Word 修订示例</a>
</p>

<a id="examples"></a>

## 88.7% 对 68.2%，能写成「证明有预防作用」吗？

[视频里的队列](demos/01_cohort_strobe/README.md)有 240 条合成随访记录。36 个月时，暴露组和未暴露组的无事件生存率估计值分别是 **88.7% 和 68.2%**。[初稿](demos/01_cohort_strobe/manuscript/results-v1.md)把数字写对了，却在句尾加了 *which proves exposure prevented events*。

[只读检查](demos/01_cohort_strobe/qc/first-look.md)把这半句话标了出来。[统计结果](demos/01_cohort_strobe/results/km-results.json)比较的是[两组生存曲线](demos/01_cohort_strobe/figures/figure1-km.svg)，没有调整基线差异。仅凭这次观察，不能断定暴露预防了事件。

在模拟的授权改稿环节，[修改稿](demos/01_cohort_strobe/manuscript/results-v2.md)保留了两组数字，把结论收回到未经调整的关联。[中英文摘要](demos/01_cohort_strobe/manuscript/teaching-draft.md)也保留了同一条限制：

> 未调整的组间关联不能证明暴露有保护作用。
>
> This unadjusted comparison cannot establish prevention.

[看导师怎么解释这处修改](demos/01_cohort_strobe/qc/mentor-review.md) · [对照中英文摘要和正文里的数字](demos/01_cohort_strobe/qc/result-check.json) · [下载教学审阅稿](demos/01_cohort_strobe/delivery/teaching-review.docx)

<a id="quick-start"></a>

## 快速开始

### 1. 下载项目

在[仓库首页](https://github.com/duyunzhoudyz/dyz-med-paper-skills)选择「Code」里的「Download ZIP」并解压，或用 Git 下载：

```bash
git clone https://github.com/duyunzhoudyz/dyz-med-paper-skills.git
cd dyz-med-paper-skills
```

**只想复现视频里的案例？** 准备好 [Python 3.10+](https://www.python.org/downloads/)，在仓库根目录运行下面的命令。输出请用新目录，无需安装技能或登录模型服务。Windows 可用 `py -3`，macOS 和 Linux 可用 `python3` 替换 `python`。

```bash
python -B scripts/build_demos.py --out-dir .tmp/my-demos
```

打开 `.tmp/my-demos/01_cohort_strobe/qc/first-look.md`，找到 `STROBE-01`，再和[仓库里的检查结果](demos/01_cohort_strobe/qc/first-look.md)对照。脚本还会生成 [13 项 BCG 试验的公开汇总数据再分析](demos/02_bcg_meta_prisma/README.md)和 [300 条合成记录的诊断研究](demos/03_diagnostic_stard/README.md)。前者没有重新做系统检索。

<a id="agents"></a>

### 2. 把技能装进常用的智能体

先准备好能正常使用的 Claude Code 或 Codex，以及 Python 3.10+。解压后，Windows 双击 [install-windows.bat](installers/install-windows.bat)，macOS 双击 [install-macos.command](installers/install-macos.command)，按提示选择智能体。也可以在仓库根目录选下面一种方式安装。

<details>
<summary>Claude Code：安装全部 32 个技能并检查</summary>

```bash
python scripts/install_codex.py --target "~/.claude/skills"
python scripts/install_codex.py --target "~/.claude/skills" --check
```

个人目录为 `~/.claude/skills/`。只给一个项目安装时，两条命令都用 `--target` 指向该项目下的 `.claude/skills/`。

</details>

<details>
<summary>Codex：安装全部 32 个技能并检查</summary>

```bash
python scripts/install_codex.py
python scripts/install_codex.py --check
```

默认目录为 `~/.agents/skills/`。只给一个项目安装时，两条命令都加上 `--project` 和已有的论文项目路径，技能会放入项目下的 `.agents/skills/`。

</details>

看到 `PASS: 32 skills` 表示安装文件核对通过。重新打开智能体，确认实际加载了技能。想只装写作包，可在安装和检查命令里都加 `--pack writing`。Claude Code 插件、五个阶段包和其他智能体请看[安装说明](docs/host-compatibility.md)。

### 3. 让它先看一句话

> **使用研究材料前**，请确认已获准处理并完成脱敏。本地脚本不代表整个会话离线，模型服务可能收到你提供的内容。不要输入患者身份信息、医院账号或未获授权的稿件。

在智能体中打开 `demos/01_cohort_strobe/`，直接试这句：

> 只读 `manuscript/results-v1.md` 和 `results/km-results.json`。结尾的预防结论有依据吗？请标出原句、对应的统计结果和还缺的证据。先别改稿。

先看回答有没有区分**两组存在差异**和**暴露产生了保护作用**。确认后，再请它只改这一句，保留组别、时间点和数字。

<a id="skills"></a>
<a id="for-clinicians"></a>

## 从手头的材料选任务

大部分技能说明用中文写成。你不用记住 32 个名字，有一张表就从结果开始，有一段初稿就从那一段开始。

| 你手上有 | 可以直接这样问 | 交给你复核的内容 |
| --- | --- | --- |
| 科室变量表、随访范围 | 这些资料能回答哪个临床问题？ | [候选选题](dyz-med-ideate/SKILL.md)、缺失变量和可行性判断 |
| 检索词或导出的题录 | 帮我查 PubMed，标出题录冲突和待核实的撤稿通知。 | [检索与题录记录](dyz-med-cnki/references/literature-cli.md)，区分候选通知和已确认撤稿 |
| 结果表、分析输出 | 照表写结果，把临床意义另列。 | [结果段](dyz-med-results/SKILL.md)和[单独的解读](dyz-med-interpret/SKILL.md)，可回查组别和随访时点 |
| 讨论初稿、导师意见 | 只改这一段，告诉我推论从哪里开始超出了证据。 | [逐句修改与理由](dyz-med-discussion/SKILL.md)，以及仍需补充的依据 |
| 中文稿、英文摘要 | 换成英文以后，剂量、分母和结论的语气变了吗？ | [原文与译文对照](dyz-med-translate/examples/worked-example-cn2en.md)、待核对的数字和措辞 |
| 审稿意见、修订稿 | 逐条对照正文，哪些回复还没有落实？ | [逐条回复示例](dyz-med-revision/examples/worked-example-reviewer-response.md)、修改位置和未完成的分析 |

[全部 32 个技能](docs/skills.md) · [English catalog](docs/skills.en.md) · [更多提问示例](docs/task-cards.md) · [拒稿后如何安排修改](dyz-med-manuscript-diagnose/examples/worked-example-rejected-manuscript.md)

<a id="workflow"></a>

### 写到一半，下次怎么接着做？

把稿件和输出放在独立的论文项目里。明确的任务交给相应技能。只想看进度时，在 Claude Code 输入 `/dyz-med-orchestrator`，在 Codex 输入 `$dyz-med-orchestrator`。它会读取现有文件和项目记录，指出缺项，建议下一步。查进度不会启动分析或改写全文。

<a id="maintenance"></a>

<details>
<summary>项目结构、安装维护与排查</summary>

每个技能都是一个完整的 [Agent Skills](https://agentskills.io/specification) 目录，`SKILL.md` 说明什么时候用，模板和本地脚本负责整理文件、核对结果或导出。智能体负责加载技能和提供工具权限。[项目记录](dyz-med-passport/SKILL.md)保留材料版本与核对状态。结果表换版后，依赖旧表的结论需要重新核对。详见[工具衔接说明](docs/executable-workflow.md)。

**没有找到技能时**，沿用安装时的 `--target`、`--project` 或 `--pack` 参数运行 `--check`，核对实际目录，再查看 [Claude Code](https://code.claude.com/docs/en/skills) 或 [Codex](https://developers.openai.com/codex/skills) 的技能列表。文件一致不等于智能体已加载对应的 `SKILL.md`。

**升级前**，核对本地改动。遇到同名文件内容不同时，安装器会停止。确认可以替换后，在新源码目录运行以下命令，备份路径必须尚不存在，且位于源码和安装目录之外。下面以 Codex 默认目录为例，其他安装方式须保留原参数。

```bash
python scripts/install_codex.py --upgrade --backup "../dyz-med-backup"
python scripts/install_codex.py --check
```

手动安装时，复制完整的 `dyz-med-*` 目录，并在每个目录保留 `LICENSE`、`NOTICE` 和 `COMMERCIAL-LICENSE.md`。不要只复制 `SKILL.md`。卸载前备份个人修改，只移除本项目安装的技能目录。

</details>

<a id="status"></a>
<a id="validation"></a>

## 0.3.0-stable 的验证范围

[离线检查](tests/offline-regression.md)覆盖文件安装、本地工具和指定案例。教学案例只核对结果摘录中的部分报告条目。真实智能体的技能选择、连续多轮写作和独立医学质量评估尚未全部完成。

- 内置在线文献检索只覆盖 PubMed。知网、万方等数据库可先设计检索式，再导入获准导出的记录。安装技能不提供数据库或全文权限。
- 正式统计分析需要你批准具体方案，并准备好数据和运行环境。研究判断、伦理、披露和定稿由作者与专业人员复核。准备投稿材料不会代替你上传或提交，外发须另行授权并最终确认。
- 可以导出 Word 审阅稿和带修订标记的新稿。处理已有 DOCX 批注时，先给出定位表，不改原件。[按批注改写副本](dyz-med-export/references/local-docx-cli.md)仍限内部试验，遇到不能可靠定位的选区会停止写入。Microsoft Word 实机验收尚未完成。

[开发与验证说明](docs/readme-reference.md) · [更新记录](CHANGELOG.md) · [文档构建](https://github.com/duyunzhoudyz/dyz-med-paper-skills/actions/workflows/docs.yml) · [skills.json](https://duyunzhoudyz.github.io/dyz-med-paper-skills/skills.json) · [llms.txt](https://duyunzhoudyz.github.io/dyz-med-paper-skills/llms.txt) · [llms-full.txt](https://duyunzhoudyz.github.io/dyz-med-paper-skills/llms-full.txt)

<a id="license"></a>

## 许可、引用与参与

本项目源码公开，采用 [PolyForm Noncommercial License 1.0.0](LICENSE)。许可范围内的非商业研究和教学可免费使用。超出许可范围须事先取得[单独书面商业授权](COMMERCIAL-LICENSE.md)。第三方材料仍按各自条款使用。论文中引用本项目时，请按 [CITATION.cff](CITATION.cff) 注明实际使用的版本或提交。

发现漏掉的数字、误判的结论或不准确的术语？欢迎用合成材料[提交 Issue](https://github.com/duyunzhoudyz/dyz-med-paper-skills/issues)，附上系统、Python 版本、智能体、复现步骤和预期结果。请勿上传患者资料、未公开稿件或凭据。[贡献指南](CONTRIBUTING.md)说明了如何补充案例和测试。

如果这套方法帮你发现了一句写过头的结论，欢迎[给项目点个 Star](https://github.com/duyunzhoudyz/dyz-med-paper-skills)，让更多写论文的同行找到它。
