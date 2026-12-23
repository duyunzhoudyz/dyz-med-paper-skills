# 报告规范版本索引

用于选择官方来源，不是完整官方核对表。不得凭索引判定合规，也不把高层主题数量当作官方条目覆盖率。

| 研究类型 | 起始规范 | 官方来源 | 扩展检查 |
|---|---|---|---|
| 随机试验结果 | CONSORT 2025 | [BMJ statement](https://www.bmj.com/content/389/bmj-2024-081123) | 集群、非劣效、实用性、AI等按实际设计选择 |
| 随机试验方案 | SPIRIT 2025 | [BMJ statement](https://www.bmj.com/content/389/bmj-2024-081477) | 方案与试验技术类型 |
| 观察性研究 | STROBE 2007，分设计清单 v4 | [官方清单](https://www.strobe-statement.org/checklists/) | RECORD等，按数据来源 |
| 诊断准确性研究 | STARD 2015 | [EQUATOR 清单](https://equator-network.org/reporting-guidelines/stard/STARD-2015-checklist.pdf) | 摘要、AI 等按实际任务选择 |
| 系统综述 | PRISMA 2020 | [官方清单](https://www.prisma-statement.org/prisma-2020-checklist) | PRISMA-S、ScR、P等按任务 |
| 预测模型 | TRIPOD+AI 2024 | [2024-01-11 清单](https://www.tripod-statement.org/wp-content/uploads/2019/12/TRIPODAI_checklist.pdf) | TRIPOD-Cluster 等按实际适用范围 |
| 病例报告 | CARE 2013 | [英文 PDF](https://www.care-statement.org/s/CARE-checklist-English-2013.pdf) | 病例特点及期刊要求 |

## 逐条来源对照

在本技能目录执行 `python -B scripts/audit_guideline.py review`，标准输出为 299 条 JSON 记录。加 `--guideline STROBE-Cohort` 只导出队列的 34 条。每条含原表地址、原编号、版本、适用设计、适用条件、英文转述、相对原本地转述的差异、对照者、日期与状态。对照日期为 2026-12-24，限于所列版本。对照者为 AI，未执行独立人工复核。`checklist_sha256` 对应 `checklist_url` 的文件字节，不对应补充说明网页。STARD 的 EQUATOR 原表可查文本，直接下载受限，未取得文件哈希。不能据此声称已核实文件版本或通过认证。

- STROBE 使用 [分设计原表](https://www.strobe-statement.org/checklists/)，不混用三种设计。星号项 8、13、14、15 需分组报告。横断面表第 6(a) 项仍用本地键 `6` 读写，`source_id` 记 `6a`。
- CONSORT 依据 Hopewell 等（[BMJ 2025](https://www.bmj.com/content/389/bmj-2024-081123)）及官网英文可编辑清单。[第 19 项](https://www.consort-spirit.org/item19-implementation)须核对招募者及分配者能否接触随机分配序列。不得用职责名单或第 18 项的隐藏机制代替。
- PRISMA 依据 Page 等（[PRISMA 2020 清单](https://www.prisma-statement.org/prisma-2020-checklist)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)），记录为本地转述。CARE 按官网标明的 2013 英文 PDF 编号和条件转述；网页与 PDF 措辞不同时，核查须指明所用版本。TRIPOD+AI 的 `D` 仅指开发，`E` 仅指评价，`D;E` 适用于二者。

每次正式核查保存 guideline_id、version、official_url、retrieved_at、适用研究设计、适用扩展、官方清单文件哈希和许可。检索日期不能预填为阅读完成。只有实际打开完整官方清单后才登记 retrieved_at 与哈希。无法取得时明确有限检查。

本地新资料包保留索引而不复制未核实授权的官方全文；旧CONSORT 2010仍只用于历史对照。更新时先核对官方最新版本和扩展关系，再审阅差异、修订模板与用例，旧项目仍保留当时使用的版本。来源打不开或版本冲突进入待人工决定，不静默换表。
