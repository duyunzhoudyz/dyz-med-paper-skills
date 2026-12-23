# 正文与证据绑定检查

用于已有 Markdown 草稿与现有论断矩阵的机械对账。单技能可独立执行，Python 3.10+ 标准库，不联网，不修改输入。

```text
python "<技能目录>/scripts/audit_manuscript.py" --root "<论文项目>" --manifest audit-input.json --output checks/manuscript-v1.json
```

输入 manifest 的 schema_version 为字符串 1.0，manuscript 和 registry 均含项目相对 path 与原始字节 sha256。完整外层示例：

```json
{
  "schema_version": "1.0",
  "manuscript": {"path": "sections/manuscript.md", "sha256": "实际正文文件哈希"},
  "registry": {"path": "evidence/claims.json", "sha256": "实际矩阵文件哈希"}
}
```

registry 是现有矩阵的机器可读投影，不是另一套人工维护的事实源：

```json
{
  "schema_version": "1.0",
  "sources": [{"id": "E001", "path": "evidence/source.txt", "sha256": "实际文件哈希"}],
  "claims": [{
    "id": "C001", "text_sha256": "规范化段落UTF-8哈希",
    "evidence_ids": ["E001"], "source_locators": {"E001": "表2，第1行"},
    "support_status": "UNVERIFIABLE", "reason": "尚待核对支持关系",
    "action": "取得来源并人工核对人群、结局及措辞"
  }]
}
```

正文以空行分段，一段只放一个论断标记，例如：

```text
两组共纳入120名参与者。[claim:C001] [evidence:E001]
```

text_sha256：删除 claim/evidence 标记，Unicode NFC 规范化，把所有空白折叠为一个空格并去首尾空白，再对 UTF-8 字节取 SHA256。数字、标点及词语变化均不能静默归一化。新句哈希只能表示已登记的内容，不表示已验证；必须沿用实际六类支持裁定。

表格可作为一个完整的空行分隔块登记，把标记放在表格后紧邻一行（中间不空行）；哈希覆盖列名、分隔线和全部单元格。单独的表题/图注有数字时也要登记或明确留作人工复核。例如：

```text
| 组别 | 人数 |
|---|---|
| A | 60 |
| B | 60 |
[claim:C002] [evidence:E002]
```

此方式只能发现整表文本变更，不逐单元格验证统计含义；来源定位须包含表号、分析人群和相应结果版本。不要为消除提醒直接把表格登记成 SUPPORTED。

检查输入哈希、实际段落内容、重复/遗漏标记、来源引用、定位和未登记数字段落。未登记的非数字事实、表格复杂布局、支持关系与原始定位语义仍需人工核对。源码或纯排版变化不会自动获得科学通过。

退出0：所覆盖机械项目 consistent；退出1：discrepant 或 needs_review；退出2：输入/运行 blocked。报告的 scientific_acceptance 始终 not_assessed。observed_claims 提供新行号和实测文本哈希，不能把它直接用于自动“修复”旧裁定。报告含输入绑定，可由项目合同生成独立 check 记录；不把全局退出码当成投稿门禁。

## 外部文献的可选核对 / Optional citation checks

沿用同一命令和 `schema_version: "1.0"`。只为外部文献填写 `sources[].citation`，每个用到它的论断都要按 `evidence_ids` 中的来源 ID 填 `claims[].citation_checks`。未声明这两项的来源保留原行为，可与引用来源混用。以下为合成例子，题录和人工结论均非真实核查。

Use the same CLI and manifest. Declare `citation` only on literature sources. Add one `citation_checks` entry per claim and cited evidence ID. Ordinary sources remain unchanged. This example uses fictional metadata and a simulated author judgment. Save the following Markdown without a trailing newline and the source text with a CRLF between the two lines, in UTF-8 without a BOM.

`draft.md`（末尾无换行）：

```text
本例共纳入120人。 [claim:C001] [evidence:E001]
```

`source.txt`（两行之间用 CRLF，末尾无换行）：

```text
Abstract
Results: The study included 120 participants.
```

`registry.json`：

```json
{
  "schema_version": "1.0",
  "sources": [{
    "id": "E001", "path": "source.txt",
    "sha256": "2b2b2d94ee81bd5b30ebf24de33b997d517c898c26fa8768160cbc17e0169ad0",
    "citation": {
      "reference_id": "R001", "identity_status": "matched",
      "retraction_status": "no_notice_in_record", "access_scope": "abstract_only"
    }
  }],
  "claims": [{
    "id": "C001", "text_sha256": "083f7433cf698c41237cd9fbb6ddad30c17711bb69aa11fe7b32ac58b5f85cc7",
    "evidence_ids": ["E001"], "source_locators": {"E001": "Abstract, Results"},
    "support_status": "SUPPORTED", "reason": "Synthetic count only.",
    "citation_checks": {
      "E001": {
        "verification_scope": "abstract_only", "reference_id": "R001",
        "source_sha256": "2b2b2d94ee81bd5b30ebf24de33b997d517c898c26fa8768160cbc17e0169ad0",
        "quote": "The study included 120 participants.",
        "manuscript_sha256": "bfb5f5b86f987db5a5551a510d54339a50840f67cb001e78de3b1bad8e4d28c6"
      }
    }
  }]
}
```

在上述 manifest 中把路径换成 `draft.md`、`registry.json`，用实际文件原始字节的 SHA-256。下列命令在论文项目目录执行，可打印两个哈希，按顺序填回 manifest。不要为消除版本提示直接改写人工核实时的哈希。

Set the manifest paths to `draft.md` and `registry.json`. Run this command in the project directory for their raw byte hashes, in order. Refresh the manifest for the current inputs. Keep the reviewed hash until a person reassesses the new version.

```text
python -c "from pathlib import Path; import hashlib; [print(hashlib.sha256(Path(p).read_bytes()).hexdigest()) for p in ('draft.md','registry.json')]"
python "<skill>/scripts/audit_manuscript.py" --root . --manifest audit-input.json --output checks/citations.json
```

| 字段 / Field | 取值与核对边界 / Values and limits |
|---|---|
| `reference_id`, `identity_status` | 题录 ID 和核验结论。`matched` 只表示题录匹配，`mismatch` 报错，`unverified` 待核。Record ID and metadata status only. A match never establishes support. |
| `retraction_status` | 沿用题录报告的 `retracted`、`expression_of_concern`、`erratum_noted`、`is_update_notice_itself`、`candidate_notice`、`no_notice_in_record`。撤稿报 `CITATION_RETRACTED`，其他更新信号报 `CITATION_NOTICE_REVIEW`。`candidate_notice` 表示某条候选含通知，身份未核实，不能当作所引论文已撤稿。没有查到记录不能填未见提示。An ambiguous candidate notice requires review and is not evidence of a confirmed retraction. No notice in the inspected record does not rule out retraction. |
| `access_scope`, `verification_scope` | 前者是实际读到的范围，后者是本句声称核实的层级。`abstract_only` 可核摘要，`full_text_read` 可用于全文或摘要。只有 `metadata_only` 或 `unavailable` 时提示 `CITATION_CONTENT_NOT_READ`。The claimed scope cannot exceed the declared reading scope. An abstract presented as a full-text check triggers `CITATION_SCOPE_OVERSTATED`. |
| `reference_id`, `source_sha256` | 复核时的文献编号和来源原始字节指纹，必须与引用的来源同时匹配。未留存时待核，换文献或更新内容后须重新裁定。Pin the reviewed record ID and source bytes separately from the current registry. |
| `quote`, `source_locators` | 在哈希匹配的本地 UTF-8 文本中查找 1 至 240 个字符的非空短引文，不截取小数。排除 Markdown 围栏示例、HTML 注释、带 hidden 属性或明确内联隐藏样式的内容。复杂排版和外部样式须人工复核，保留页码或章节定位。不解析 PDF 或 Word 排版。Use an exact, nonblank quote in the bound UTF-8 text. Check complex markup manually; the locator skips fenced examples, comments and explicit hidden markup but does not render documents or stylesheets. Zero or multiple matches trigger `CITATION_QUOTE_NOT_FOUND` or `CITATION_QUOTE_AMBIGUOUS`. A unique match does not validate the page or section. |
| `manuscript_sha256` | 人工裁定时整份稿件原始字节的小写 SHA-256，与段落 `text_sha256` 分开。重新绑定 manifest 后整稿有变仍报 `CITATION_MANUSCRIPT_CHANGED`。The hash pins the entire reviewed draft, even when the marked sentence has not changed. |

报告的 `citation_checks` 按论断和来源分列，示例返回 `quote_line: 2`，不复制短引文。缺少一侧记录会报 `CITATION_METADATA_MISSING` 或 `CITATION_CHECK_MISSING`。`human_support_status` 只保留原六类人工裁定，提示冲突后也不自动改判。题录、撤稿状态和阅读范围均为输入声明，不联网查证。医学充分性必须人工判断。

The report lists each claim–source pair with its declared fields, current draft hash and one-based `quote_line` (2 here), without copying the quote. A missing source declaration or claim check is flagged. `human_support_status` preserves the author's judgment, including when a check fails. There are no network requests or automatic medical conclusions. `consistent` means only that the mechanical checks passed. Exit codes are 0 for `consistent`, 1 for `discrepant` or `needs_review`, and 2 for `blocked`.
