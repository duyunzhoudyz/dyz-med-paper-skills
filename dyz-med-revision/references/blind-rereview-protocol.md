# 修回盲审自检与原生修订交付协议

在审稿修回阶段，容易出现“回复信写得很有说服力，但正文实际没改到位”的偏差。本协议提供两项可落地的工程防线。

## 1. 盲审自检模式（Response-Withheld Re-Review）

使用本技能随包标准库脚本 `scripts/blind_rereview_pack.py` 在物理上隔离作者回复信：

1. **打包盲审输入**（不含作者回复信，并剔除任何残余作者回应字段）：

```bash
python <skill_dir>/scripts/blind_rereview_pack.py pack \
  --comments paper/revisions/reviewer-comments.json \
  --manuscript paper/manuscript/v2.md \
  --out-dir paper/revisions/blind-check
```

2. **独立盲检**：仅凭生成的 `blind-rereview-packet.json`（原文意见 + 修改后正文）逐条核对，在 `blind-verdicts-template.json` 填写 `blind_check_status`（`resolved_in_text` / `partially_addressed` / `not_found_in_text` / `not_applicable_disagree`）与正文定位 `blind_check_locator`。
3. **交叉对账与阻断**：运行 `reconcile` 对照回复表，自动拦截“回复信写 `ACCEPT` 但正文未定位”或修改稿哈希已过期的问题：

```bash
python <skill_dir>/scripts/blind_rereview_pack.py reconcile \
  --verdicts paper/revisions/blind-check/blind-verdicts-template.json \
  --responses paper/revisions/response-table.json \
  --manuscript paper/manuscript/v2.md \
  --report paper/revisions/blind-check/reconcile-report.json
```

按稳定 `id` 对照。`responses` 中 `response` 是实际回复，`change_locator` 与 `verdicts` 中 `blind_check_locator` 都填 `quote:修改稿内唯一短引文`。删除、不同意、复杂表图和只能定位页码的意见需另交人工复核，不以空引文代替。保留原始评论和所有未解决编号。缺少当前正文、引文不唯一、版本改变或两处定位不一致，均不能当作正文解决。

分别读取 `responded_count`（有回复）、`implemented_count`（改动定位见于当前文本）和 `blind_resolved_count`（盲检填报且找到位置）。位置出现不证明修改正确，也不能证明修改前后的差异。`reconciled` 只代表没有发现表间冲突。计入有效关闭前，须确认真实改动、独立复核范围、执行完成、适用性、输入有效性、领域结论明确支持和相应证据。只回复未改稿时保持开放。

For every comment use one stable ID. Supply the current manuscript and identical unique `quote:` excerpts for both locators. Count replies, located changes and independently checked resolutions separately. Matching text alone cannot close a scientific issue.

## 2. Word 原生修订稿（Tracked Changes）交付

向导师或期刊提交“修订留痕版（Marked-up Manuscript）”时，交由 `dyz-med-export` 的 `export_tracked_docx.py`（纯 Python 标准库生成启用 `<w:trackRevisions/>` 的原生 OOXML `<w:ins>` / `<w:del>` 修订文件，并默认剥离 `[claim:...]`/`[evidence:...]` 内部标记）或等效本地 Word 工具执行；本技能不强制假设兄弟技能目录存在。

交付规范：同时提供**清洁版**与**原生修订版**，并在 Word 或 LibreOffice 中打开核对修订标记显示，不把未核对的自动输出直接作为终版上传。
