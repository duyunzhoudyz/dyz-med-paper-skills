# 独立合成综述练习 / Synthetic systematic review exercise

仅练习方案、筛选流转和二分类合成。下列记录均为虚构，不能用于补写 BCG 数据集的 PRISMA 流程。没有检索数据库、注册、调阅全文或开展真人双人筛选。

## 问题与方案 synthetic-visit-v1

成人出院后，预约提醒相对常规安排是否减少 30 日内首次失约？限平行随机试验，按随机组计每人至多一次失约。预定用 log RR 的 DerSimonian–Laird 随机效应模型，按研究而非报告计权。

检索练习：在两个模拟来源分别用 `(appointment OR visit) AND reminder AND (missed OR nonattendance)` 起草检索式。真正检索时要另存各库完整策略、日期、限制、原始导出与去重理由。两位筛选者独立判定，分歧交第三人；未取得全文与全文排除分开。

## 核对记录、报告和研究

[逐行记录](screening.json)中 8 条题录，去重 1 条。筛选 7 条，排除 1 条。寻求报告 6 份，未取回 1 份，因设计不符排除 1 份。最后 4 份报告对应 3 项研究。对照[计算明细](flow.json)，p1 和 p2 属于同一试验，只从 p1 提取一次。

[提取表](extraction.csv)中 tpos、tneg 是提醒组失约和未失约人数，cpos、cneg 对应常规组。核对研究编号、主要报告与事件方向后，再看[模型结果](synthesis.json)。

## 写作示范 / Teaching results

In this simulated review, 4 reports described 3 distinct trials. The pooled risk ratio for a missed appointment within 30 days was 0.819 (95% CI 0.521 to 1.287).

练习：如果将 p2 当成另一项试验，合并权重会怎样改变？如果 p6 后续取回，应先复核哪一步？

复核提示：先核对试验身份，再更新检索与全文决策。不能因为区间跨 1 就判定两种安排等效。研究少、偏倚和证据确定性均未独立评价，不给临床建议。
