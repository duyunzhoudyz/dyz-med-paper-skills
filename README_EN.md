<!-- README_SYNC: source=working-tree; updated=2026-12-24 -->

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
</p>

<h1 align="center">DYZ MedPaper</h1>

<p align="center">
  <strong>32 medical writing and research skills for clinicians and medical graduate students in China</strong><br>
  Discuss your study in Chinese and draft in Chinese or English with Claude Code or Codex. Check abstract numbers against the tables and reviewer replies against the revised text.
</p>

<p align="center">
  <a href="https://github.com/duyunzhoudyz/dyz-med-paper-skills"><strong>Star the repository</strong></a> to find it again when your next draft or round of reviews arrives.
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
  <a href="#quick-start"><strong>Quick start</strong></a> · <a href="#skills">Find a skill</a> · <a href="demos/README.md">Three teaching cases</a> · <a href="https://duyunzhoudyz.github.io/dyz-med-paper-skills/en/">English docs</a> · <a href="https://duyunzhoudyz.github.io/dyz-med-paper-skills/">中文文档</a>
</p>

<p align="center">
  <a href="docs/assets/medpaper-scan.mp4"><img src="docs/assets/medpaper-scan.gif" width="704" alt="Trace a claim to 240 synthetic follow-up records, compare the Chinese and English abstracts, and inspect the tracked changes in Word"></a><br>
  <a href="docs/assets/medpaper-scan.mp4"><strong>A CT scan for your paper</strong> · 42 seconds (MP4, Chinese, silent)</a> · <a href="demos/01_cohort_strobe/delivery/results-tracked-v1-to-v2.docx">Download the tracked changes</a>
</p>

<a id="examples"></a>

## Does 88.7% vs. 68.2% prove prevention?

In the [synthetic cohort from the video](demos/01_cohort_strobe/README.md), 240 participants were followed for up to 36 months. Estimated event-free survival at 36 months was **88.7% in the exposed group and 68.2% in the unexposed group**. The [first draft](demos/01_cohort_strobe/manuscript/results-v1.md) got both numbers right, then added *which proves exposure prevented events*.

The [read-only review](demos/01_cohort_strobe/qc/first-look.md) flags that clause. The [analysis](demos/01_cohort_strobe/results/km-results.json) compares [survival curves](demos/01_cohort_strobe/figures/figure1-km.svg) without adjusting for baseline differences. That comparison alone cannot establish a preventive effect.

The [sample revision](demos/01_cohort_strobe/manuscript/results-v2.md) shows what changes after author approval. Both estimates stay. The conclusion now describes an unadjusted association. The [two abstracts](demos/01_cohort_strobe/manuscript/teaching-draft.md) carry the same caution:

> This unadjusted comparison cannot establish prevention.
>
> 未调整的组间关联不能证明暴露有保护作用。

[Read the supervisor exercise](demos/01_cohort_strobe/qc/mentor-review.md) · [Compare numbers across both abstracts and the Results](demos/01_cohort_strobe/qc/result-check.json) · [Download the teaching draft](demos/01_cohort_strobe/delivery/teaching-review.docx)

<a id="quick-start"></a>

## Quick start with the teaching case

### 1. Get the files

Choose “Code” and then “Download ZIP” on [GitHub](https://github.com/duyunzhoudyz/dyz-med-paper-skills) and extract the archive, or clone the repository:

```bash
git clone https://github.com/duyunzhoudyz/dyz-med-paper-skills.git
cd dyz-med-paper-skills
```

**To reproduce the example without an agent**, run this command from the repository root with [Python 3.10+](https://www.python.org/downloads/). Choose a fresh output directory. You do not need to install the skills or sign in to a model service. Substitute `py -3` on Windows or `python3` on macOS and Linux if needed.

```bash
python -B scripts/build_demos.py --out-dir .tmp/my-demos
```

Open `.tmp/my-demos/01_cohort_strobe/qc/first-look.md` and compare finding `STROBE-01` with the [checked-in review](demos/01_cohort_strobe/qc/first-look.md). The command also rebuilds a [reanalysis of published aggregate data from 13 BCG trials](demos/02_bcg_meta_prisma/README.md) and a [diagnostic accuracy study with 300 synthetic records](demos/03_diagnostic_stard/README.md). The BCG example does not include a new systematic search.

<a id="agents"></a>

### 2. Install the skills in your agent

Start with a working Claude Code or Codex setup and Python 3.10+. Double-click [install-windows.bat](installers/install-windows.bat) on Windows or [install-macos.command](installers/install-macos.command) on macOS and select your agent. Alternatively, run one of the following from the repository root.

<details>
<summary>Claude Code: install and check all 32 skills</summary>

```bash
python scripts/install_codex.py --target "~/.claude/skills"
python scripts/install_codex.py --target "~/.claude/skills" --check
```

The personal directory is `~/.claude/skills/`. To limit installation to one project, point `--target` at that project's `.claude/skills/` directory in both commands.

</details>

<details>
<summary>Codex: install and check all 32 skills</summary>

```bash
python scripts/install_codex.py
python scripts/install_codex.py --check
```

The default is `~/.agents/skills/`. For a single project, add `--project` followed by an existing project path to both commands. The installer uses `.agents/skills/` inside that project.

</details>

`PASS: 32 skills` means the installed files match. Reopen your agent and verify that it loaded the skills. To install only the writing pack, add `--pack writing` to both commands. See the [installation guide](docs/host-compatibility.md) for the Claude Code plugin, all five stage packs and other hosts.

### 3. Try a read-only review

> **Before using research materials**, obtain permission and de-identify them. Local scripts do not make the whole session offline. Your model provider may receive content you supply. Do not share patient identifiers, hospital credentials or manuscripts you lack permission to process.

Open `demos/01_cohort_strobe/` in your agent and ask:

> Read only `manuscript/results-v1.md` and `results/km-results.json`. Does the evidence support the claim about prevention? Quote the clause, locate the relevant statistical result and explain what evidence is missing. Don't edit the draft yet.

Check whether the response distinguishes **a difference between groups** from **a protective effect of exposure**. Once satisfied, ask for a revision of that sentence alone, preserving the groups, time point and estimates.

<a id="skills"></a>
<a id="for-clinicians"></a>

## Start with the material you have

You can ask for one paragraph or one check without naming a skill. Most skill instructions are written in Chinese.

| What you have | What to ask | What to review |
| --- | --- | --- |
| A variable list and follow-up window | Which clinical question can these records answer? | [Candidate questions](dyz-med-ideate/SKILL.md), feasibility and missing variables |
| Search terms or exported references | Search PubMed and flag conflicting records or possible retraction notices. | [Search and reference records](dyz-med-cnki/references/literature-cli.md) separating potential notices from confirmed retractions |
| Tables and analysis output | Write the Results and explain clinical relevance separately. | A [Results section](dyz-med-results/SKILL.md) and [interpretation](dyz-med-interpret/SKILL.md) tied to groups and follow-up times |
| A discussion draft and supervisor notes | Revise just this paragraph. Where does the argument go beyond the evidence? | [Edits with reasons](dyz-med-discussion/SKILL.md) and outstanding evidence gaps |
| A Chinese draft and English abstract | Did the translation change a dose, denominator or degree of certainty? | [A side-by-side example](dyz-med-translate/examples/worked-example-cn2en.md) and details to verify |
| Reviewer comments and a revised draft | Which replies still lack a corresponding change in the manuscript? | [A point-by-point response](dyz-med-revision/examples/worked-example-reviewer-response.md), locations and pending analyses |

[All 32 skills](docs/skills.en.md) · [中文索引](docs/skills.md) · [More task prompts](docs/task-cards.md) · [Prioritizing changes after rejection](dyz-med-manuscript-diagnose/examples/worked-example-rejected-manuscript.md)

<a id="workflow"></a>

### Picking up a draft after a break

Keep the manuscript and outputs in a separate paper project. Ask for a specific task directly. For a progress check, use `/dyz-med-orchestrator` in Claude Code or `$dyz-med-orchestrator` in Codex. It reads the available files and project records, identifies gaps and recommends a next step. A status request does not authorize an analysis or a rewrite.

<a id="maintenance"></a>

<details>
<summary>How the skills work, installation maintenance and troubleshooting</summary>

Each [Agent Skills](https://agentskills.io/specification) directory contains a `SKILL.md` describing when to use it. Templates and local scripts organize files, cross-check results or export documents. The host controls discovery and tool permissions. [Project records](dyz-med-passport/SKILL.md) track artifact versions and checks. When a table changes, revisit claims that relied on the old version. See the [tool workflow](docs/executable-workflow.md).

**If a skill is missing**, run `--check` with the same `--target`, `--project` or `--pack` options you installed with. Check the directory and the skill list in [Claude Code](https://code.claude.com/docs/en/skills) or [Codex](https://developers.openai.com/codex/skills). A file match does not establish that the agent loaded `SKILL.md`.

**Before upgrading**, review local edits. The installer stops on conflicting files. Once you have reviewed them, run the following from the new checkout. Choose a backup path that does not exist and sits outside the source and installation directories. This example uses the default Codex location. Keep your original options for other installations.

```bash
python scripts/install_codex.py --upgrade --backup "../dyz-med-backup"
python scripts/install_codex.py --check
```

For manual installation, copy complete `dyz-med-*` directories and include `LICENSE`, `NOTICE` and `COMMERCIAL-LICENSE.md` in each. Copying only `SKILL.md` is insufficient. Back up local edits before uninstalling and remove only the skill directories installed by this project.

</details>

<a id="status"></a>
<a id="validation"></a>

## What has been checked in 0.3.0-stable

[Offline checks](tests/offline-regression.md) cover installation, local tools and specific examples. The cases assess selected reporting items in Results excerpts only. Skill selection in live agents, sustained writing sessions and independent medical quality have not all been validated.

- Built-in live literature search covers PubMed only. You can plan searches for CNKI, Wanfang and other databases and import records you have permission to export. Installation does not grant database or full-text access.
- Statistical execution requires your approval of a specific plan, suitable data and the necessary software. Authors and qualified reviewers remain responsible for interpretation, ethics, disclosures and the final manuscript. Preparing submission files does not upload or submit them. External actions require separate authorization and final confirmation.
- Export new Word review drafts or tracked changes. For an existing DOCX, start with a map of comments and leave the original untouched. [Applying comments to a copy](dyz-med-export/references/local-docx-cli.md) is restricted to internal trials. An ambiguous selection stops the write. Acceptance testing in Microsoft Word is still pending.

[Development and validation](docs/readme-reference.md) · [Changelog](CHANGELOG.md) · [Documentation build](https://github.com/duyunzhoudyz/dyz-med-paper-skills/actions/workflows/docs.yml) · [skills.json](https://duyunzhoudyz.github.io/dyz-med-paper-skills/skills.json) · [llms.txt](https://duyunzhoudyz.github.io/dyz-med-paper-skills/llms.txt) · [llms-full.txt](https://duyunzhoudyz.github.io/dyz-med-paper-skills/llms-full.txt)

<a id="license"></a>

## License, citation and contributions

DYZ MedPaper is source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE). Permitted noncommercial research and teaching uses are free. Uses outside the license require [prior written commercial authorization](COMMERCIAL-LICENSE.md). Third-party materials retain their own terms. Cite the version or commit you used with [CITATION.cff](CITATION.cff).

Found a missed number, an overstated conclusion or a terminology error? [Open an issue](https://github.com/duyunzhoudyz/dyz-med-paper-skills/issues) with a synthetic example, operating system, Python version, host, reproduction steps and expected outcome. Leave out patient data, unpublished drafts and credentials. See [Contributing](CONTRIBUTING.md) to add examples or tests.

If these checks helped you catch an overstatement, [star the repository](https://github.com/duyunzhoudyz/dyz-med-paper-skills) to help other researchers find it.
