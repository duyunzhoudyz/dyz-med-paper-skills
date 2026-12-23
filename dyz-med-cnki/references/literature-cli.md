# 文献导入与检索工具

## 本地导入

```text
python "<技能目录>/scripts/import_references.py" input.ris input.bib export.nbib pubmed.xml --output-dir library-v1
```

输出新目录，包含 library.json 与每批最多100条的 identity-batch-XXX.json。后者可直接交给 verify_references.py。前者保存原始字段、输入哈希、记录位置、合并来源和疑似冲突；导入成功不代表题录或全文已核实。

支持 RIS、字面值 BibTeX（嵌套花括号/引号）、PubMed NBIB 与 PubmedArticle XML。拒绝 BibTeX 宏、字符串拼接与无法识别的格式。不执行任何 BibTeX 内容。输入单文件上限 20 MB。默认按 BOM、UTF-8、GB18030 解码，可指定 `--encoding gbk`、`gb18030`、`utf-8`、`utf-8-sig` 或带 BOM 的 `utf-16`。遇乱码请核对原件并重选编码。

RIS 不论是否指定 `--source` 都按相同规则读取作者、类型、卷期和页码。例如 `TY  - BOOK` 和 `VL  - 7` 在 CSL JSON 中对应 `type: book` 和 `volume: "7"`。`SP  - 8` 与 `EP  - 19` 合为 `page: "8-19"`，只有 `SP` 时保留起始页。只有 `EP` 时不推断起始页。若同条记录的起始页或终止页有多个不同值，或与 `OP` 的对应页码不符，`warnings` 记录 `FIELD_CONFLICT`，省略 `page`，原值保留在 `provenance.raw_fields`。

不指定来源时，旧格式仍可合并无冲突的相同 DOI/PMID，并在 `merges` 和 `provenance` 逐笔登记。RIS 的 `IS` 与 BibTeX 的 `number` 都按期号 `issue` 比较。RIS、BibTeX 和 NBIB 均比较有序作者列表。卷号、期号或署名存在冲突时，即使 DOI 和题名相同也各保留一条，`IDENTIFIER_CONFLICT` 列出冲突字段。按 CSL 条目的 `id` 回查 `library.json` 中的来源。仅题名、年份相同不自动合并。新表格、标签、CSL JSON 或指定了 `--source` 的记录均保留，重号、字段冲突和疑似重复见 `warnings`。

同条记录多个 DOI 值不一致时留空该字段，不任选其一。NBIB 的 `AID` 和 `LID` 只取标有 `[doi]` 的值。规范化后仍有多个不同 DOI 时，`warnings` 记录 `FIELD_CONFLICT`，题录和身份核对批次中的 `doi` 留空，CSL JSON 省略 `DOI`。`library.json` 保留本地原始字段，可能含摘要、备注和路径，请按原件权限保管。

## 中文数据库和 Zotero / Chinese exports and Zotero

以下从仓库根目录运行。所有[示例文件](../examples/reference-exchange/)都是合成材料。`--source cnki|wanfang|vip|zotero` 记录用户声明的来源，适用于该次所有输入，不推断来源或登录账户。混合导入不写来源时按 `local` 记录。第一组演示中文题录与 Zotero CSL JSON 往返。第二组故意设置同 DOI 不同年份，会留下三条记录和 `IDENTIFIER_CONFLICT`。

```text
python -B dyz-med-cnki/scripts/import_references.py dyz-med-cnki/examples/reference-exchange/cnki.txt --source cnki --zotero --output-dir sample-v1
python -B dyz-med-cnki/scripts/import_references.py sample-v1/zotero.csl.json --source zotero --output-dir sample-zotero
python -B dyz-med-cnki/scripts/import_references.py dyz-med-cnki/examples/reference-exchange/cnki.txt dyz-med-cnki/examples/reference-exchange/wanfang.csv dyz-med-cnki/examples/reference-exchange/vip.net --output-dir sample-conflict
```

可读逗号 CSV、制表符 TSV、知网 `Title-题名:` 等标签、中文 `题名：` 或 `【题名】`、NoteExpress `{Title}:`（`.net`）、RefWorks `T1`、EndNote `%T`（`.enw`）等文本。各记录用空行或重复起始标签分开。列名必须唯一且列数一致，至少要有题名、DOI 或 PMID。各平台和年份的导出模板不同，不支持任意引文段落、网页或二进制 Excel。遇不兼容模板请重新导出为上述格式。

| 规范字段 / Field | 支持的常见标签示例 / Examples |
|---|---|
| `title` | 题名、篇名、标题、Title-题名、Title、T1、%T |
| `first_author` | 第一作者、First Author，或作者、作者姓名、Author-作者、Author、A1、%A 的首位。按分号、中文逗号、顿号等拆分，保留英文姓后的逗号。 |
| `journal` | 文献来源、来源期刊、刊名、Source-文献来源、Journal、JF、%J |
| `year` | 年、发表年份、年卷期中的 `年,卷(期)`、Year-年、PubTime-发表时间、YR、%D |
| `doi`、`pmid` | DOI、DOI-DOI、DO、%R；PMID、PubMed ID。普通平台记录号不算 PMID。 |

第一作者与作者列表同时出现时，按列表原顺序保留署名，不重复添加第一作者。两者不一致时，不按列顺序挑选。`first_author` 留空，`warnings` 记录 `FIELD_CONFLICT`，CSL JSON 暂不输出作者。若多个作者列表只有首位一致，保留 `first_author` 用于身份核对，标记 `authors` 冲突，CSL JSON 同样省略 `author`。原始字段仍可在 `provenance` 中复核。

每条新格式的 `provenance` 记录原文件、SHA256、从 1 开始的记录序号、`raw_fields` 和实际 `field_map`。Zotero 选择导出格式「CSL JSON」，输入应为条目数组。`--zotero` 额外生成 `zotero.csl.json`，可在本地手动导入。交换范围为题录标识、题名、作者、刊名、日期和可用的卷期页等，使用新库 ID。不携带笔记、附件、网址或账户信息，不保证任意类型和姓名格式无损。未标类型的记录按有无刊名输出为 `article-journal` 或 `article`，请人工核对。

Run the commands above from the repository root with fresh output directories. These synthetic files demonstrate a local Zotero CSL JSON round trip and a deliberate year conflict. `--source` records a declared origin, not a database search. Use CSV/TSV, the tagged text formats above or a Zotero CSL JSON array. Auto-detection tries BOM, UTF-8 and GB18030; use `--encoding gbk` if needed. RIS `SP` and `EP` form a page range. A lone `SP` supplies the start page. Conflicting endpoints or disagreement with `OP` raise `FIELD_CONFLICT` and leave `page` out of CSL. RIS `IS` and BibTeX `number` both map to `issue`. Conflicting volumes, issues or ordered bylines prevent merging. NBIB bylines count even when the first author agrees. Different normalized `[doi]` values in NBIB `AID` or `LID` trigger `FIELD_CONFLICT`, leave the identity DOI blank and omit CSL `DOI`. Look up each CSL `id` in `library.json` for provenance. If bylines disagree within one record but share a first author, retain that name for identity checks and omit the CSL `author` field. Inspect `warnings`, `merges` and each source's raw fields before accepting duplicates. Protect `library.json` like the source. The optional CSL file exchanges selected citation fields only, not notes, attachments, accounts or a live library.

## 已保存的响应 / Saved OpenAlex and Europe PMC JSON

每次核对一个获准保存的导出。OpenAlex 接受单个 Work、`results` 数组所在的对象或 Work 数组。Europe PMC 接受 `resultList.result` 所在的检索 JSON 或记录数组。单条 Work 或无外层结构的数组中的每一条记录都须保留来源特有字段，例如 OpenAlex 的 `ids`、`publication_year`，或 Europe PMC 的 `pubYear`、`pubType`。仅凭题名、DOI、PMID 无法确认格式。合法检索外层可说明整批来源，但记录不能含另一来源的特有字段。来源与结构不符、混用两种格式或无法确认时退出 2，不生成核验记录。只取 DOI、PMID、题名、发表年、第一作者和刊名做比较。OpenAlex 从 `ids` 读取标识符，Europe PMC 仅将 `source=MED` 的 `id` 视为 PMID。按 DOI/PMID 精确定位，多个候选、不含标识符或缺题名均不能判一致。不同来源分开运行，不能与 `--online` 或 `roles.responses` 同用。

先运行上面的 `sample-v1` 命令，再在仓库根目录用 Python 运行以下片段生成两份清单。正式使用时替换为实际已授权的题录和导出路径、版本，另存原采集日期和来源，不要把哈希当作授权。

```python
from pathlib import Path
import hashlib, json

for provider in ('openalex', 'europepmc'):
    files = {'batch': Path('sample-v1/identity-batch-001.json'),
             'saved': Path('dyz-med-cnki/examples/reference-exchange') / (provider + '.json')}
    manifest = {'roles': {'references': 'batch', provider: 'saved'},
                'artifacts': [{'id': key, 'path': path.as_posix(), 'version': 'synthetic-v1',
                               'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                              for key, path in files.items()]}
    with Path('sample-v1', provider + '.json').open('x', encoding='utf-8') as handle:
        json.dump(manifest, handle)
```

```text
python -B dyz-med-cnki/scripts/verify_references.py sample-v1/openalex.json --root . --report sample-v1/oa-report.json --record sample-v1/oa-check.json --check-id oa-1
python -B dyz-med-cnki/scripts/verify_references.py sample-v1/europepmc.json --root . --report sample-v1/ep-report.json --record sample-v1/ep-check.json --check-id ep-1
```

同一条题录命中多个候选时，身份保持 `unverified`。若另一个标识符无效，保留 `invalid_pmid` 或 `invalid_doi` 原因，仍按有效标识符列出候选，即使只命中一条也不判为一致。`source.candidate_records` 列出所有候选序号，从 1 开始。若候选中有出版通知，`publication_notices` 和 `retraction_alerts` 中的每条通知都用 `candidate_record_number` 标明出处。`candidate_notice` 提醒人工复核，不代表所引原文已撤稿。只有这类候选歧义时退出 3。

合成示例预期 `matched`、`network_requests=0`。字段差异、缺项、候选序号和输入版本见独立报告。OpenAlex 读取布尔值 `is_retracted`。Europe PMC 同时检查 `pubType` 和 `pubTypeList.pubType`，支持字符串、分号分隔和字符串数组。`Retracted Publication` 标记被撤稿原文，`Retraction of Publication` 和 `Published Erratum` 标记通知本身。`Expression of Concern`、`Erratum` 等另报关注或勘误。没有提示不代表未撤稿。退出码 0 为本次范围内字段一致，1 为有差异，2 为输入或执行错误，3 为未核实，4 为字段一致但命中撤稿。详见[核对接口](../templates/search-record-skeleton.md#题录身份核验接口)。

Run the Python snippet after the first import, then the two commands. Each manifest binds one supplied export and a batch of up to 100 references by SHA256. Use `roles.openalex` for an OpenAlex work, a `results` response or an array; use `roles.europepmc` for a Europe PMC `resultList.result` response or an array. Do not combine providers, `responses` or `--online`. Every unwrapped record needs its own provider-specific fields. A valid response wrapper may establish the source for all records, but conflicting formats are rejected. Both Europe PMC publication-type fields are checked for retractions, update notices, concerns and errata. Matching uses DOI/PMID, never a title search. Multiple candidates stay unverified. An invalid PMID or DOI keeps its error reason and prevents confirmation, but hits on the valid identifier remain visible as candidates. A `candidate_notice` links each notice to its `candidate_record_number` for review and does not establish that the cited paper was retracted. `offline_export` means local comparison only: no requests, no live verification, no full-text or claim assessment. Missing notices do not rule out retraction. Exit codes: 0 matched, 1 mismatch, 2 execution error, 3 unverified, 4 matched with a retraction alert.

## PubMed 检索

query.txt 只放获准发送的公开主题检索式。不得放患者信息、未发表结果或正文。

```text
python "<技能目录>/scripts/search_pubmed.py" --query-file query.txt --online --authorization search-approval.json --max-records 500 --output-dir search-v1
```

授权文件含 query_sha256（query.txt 原始字节）、purpose=public_literature_search、destination=https://eutils.ncbi.nlm.nih.gov/entrez/eutils/、confirmed_at，以及 source.kind=human、actor_id、statement、reference。由助手根据真实会话授权记录填写，不要求用户手写，不补造确认。记录仅供追溯，不认证身份。已有明确授权可复用其真实来源。

检索使用 ESearch history 与 EFetch 分页，每页最多100条，最多取回10000条。保存 query、服务端翻译、总命中数、实际取回数、每页原始响应及哈希、错误和有限重试记录。429/5xx 最多3次请求，不打印凭据；固定主机、无代理、无重定向。超过限额或中途失败返回 partial，不能称全量完成；零命中可 completed，但不是“证明不存在”。

```text
python "<技能目录>/scripts/search_pubmed.py" --query-file query.txt --replay-dir previous-search/responses --max-records 500 --output-dir replay-v1
```

重放标记 offline_replay，不当作当前在线证据。responses/context.json 必须存在且查询哈希一致，不可给旧响应换一条新检索式。输出 pubmed.xml 可交给导入器；只保留成功完整页，不把缺页当完整。退出0=complete，1=partial/blocked 检索回执，2=启动条件错误。在线未获授权时零请求。

接口依据：[NCBI E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25501/)。本工具不宣称完成中文数据库检索、全文阅读、撤稿核查或系统综述纳入。
