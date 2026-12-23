# dyz-med-analyze 相关规范与文献清单

以下均为真实存在的报告规范、指南或方法学文献，供撰写统计方法/结果部分、设计分析计划时参考。

## G1：四项统计的离线工程复核

2026-12-24，Python 3.14.6，仅用标准库。四个演示输入对照均符合下列预设容差，另有 10 项合成边界测试。这里的「独立」指参考计算与被测实现不同，不是统计师签字，也不代表整套方法已获临床验证。独立统计人员审阅、其他统计软件交叉复核均为 `not_run`。算法变化或输入版本变化后应重新复算并记录差异，未决差异不得写成已核实。

在**完整仓库**根目录执行 `python -B -X utf8 -m unittest discover -s tests -p test_clinical_statistics.py -v`。测试在同一进程直接调用四个模块；参考侧只读下列 CSV，不读生成的结果文件，不调用被测函数。单独安装技能不含测试和演示数据。以下指纹仅为让不同平台识别同一份测试数据，计算前将 CRLF 统一为 LF；实际项目的追溯哈希仍按原始字节计算。

| 输入（相对 `demos/`） | 范围 | 测试数据 SHA-256（LF） |
|---|---|---|
| `01_cohort_strobe/cohort_deidentified.csv` | 合成队列，种子 20261122，240 人，暴露和未暴露各 120 人 | `fdf9a1fa8dd75e22487cc485816824a516b1ffe94c79c53c1098efa557317eb5` |
| `02_bcg_meta_prisma/bcg_trials_colditz1994.csv` | [metadat 的 dat.bcg](https://wviechtb.github.io/metadat/reference/dat.bcg.html) 所列 13 项试验四格数；绝对纬度分层是本地教学设定 | `0eb11fa729791eeaaafea686af2fc16b21bcb3d504d169457792b55c46ba9c6f` |
| `03_diagnostic_stard/diagnostic_cohort.csv` | 合成诊断队列，种子 20261123，参考阳性 110 人、阴性 190 人 | `92a5548ae04237e40e6a73d7fd72db7f148f9443084ab95626e8814efce64edd` |

**预设判据。** 人数、事件、类别、适用状态精确匹配。以下 `d` 是结构化输出的小数位数。每个数值或区间端点分别要求绝对差 ≤ `0.5 × 10^(-d) + 10^(-12)`，不加相对容差；最后一项仅用于浮点运算。百分数的容差用百分点。不能把这条测试规则用于稿件对账，稿件须沿用逐值明确的展示舍入规则。下列长小数是参考值的节选，测试按未展示舍入的值比较。

| 检查 | 独立参照与核对范围 | 固定结果节选（参考值；脚本值） |
|---|---|---|
| 基线表 | 用 `statistics` 和十进制转精确分数核对年龄、BMI、HbA1c 的总体及分组均值、样本 SD、含两端线性插值四分位数（`d=4`）。两组连续绝对 SMD 用方差直接计算。性别与 CKD 分期用等大且无缺失两组的 Pearson X² 恒等式 `2√(X²/(N−X²))`，独立于矩阵求逆。所有 SMD `d=3`。 | 总体年龄均值 62.03083333、SD 9.37243172；62.0308、9.3724。性别 SMD 0.25349196；0.253。三类分期 SMD 0.06777700；0.068。 |
| 生存 | [Efron 右移质量法](https://pmc.ncbi.nlm.nih.gov/articles/PMC3880208/)逐时点扣事件、再分配删失权重。Greenwood 在存活非零处以 `1/(n−d事件)−1/n` 累加，正态区间截到 0 至 1，曲线与区间 `d=6`。在险数取事件前，时点生存率取事件后（`d=4`）。[Log-rank](https://stat.ethz.ch/education/semesters/ss2011/seminar/contents/handout_2.pdf) 枚举条件超几何分配求均值与方差，P 用双侧正态尾概率。 | 36 月暴露、未暴露在险 94、75，生存率 0.88716473、0.68216694；0.8872、0.6822。暴露组观察事件 13，期望 26.50342331；26.503。χ²(1) 14.66658668；14.6666。渐近 P 0.000128301；0.000128。两组中位生存均未达到。 |
| 二分类 Meta | `RR=治疗组风险/对照组风险`。由各研究 log RR 的两两差平方求 Q（`d=2`），`Q=Σᵢ<ⱼ wᵢwⱼ(log RRᵢ−log RRⱼ)²/Σw`；DL 分母为 `2Σᵢ<ⱼ wᵢwⱼ/Σw`，`w` 为固定效应精度。用随机效应权重作 RR 的几何平均。总体及两分层检查 RR、正态 95% CI、τ²（`d=4`）及 I²（`d=1`）；逐次留一核对每个 RR。总体预测区间（`d=3`）单独用 t(11) 分位数 2.2009851601。 | RR 0.48962415（0.34491914 至 0.69503772）；0.4896（0.3449 至 0.6950）。Q 152.233008；152.23。τ² 0.30876026；0.3088。I² 92.11735%；92.1%。95% PI 0.13549257 至 1.76933550；0.135 至 1.769。分层 RR 0.2983、0.7644，留一范围 0.4538 至 0.5386。 |
| 诊断准确性 | 固定 `score ≥ 0.50`，核对敏感度、特异度、PPV、NPV 及各自 Wilson 95% CI（用得分检验二分反解，并对照 [NIST 8/30](https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/propconf.htm)）。ROC 梯形积分按同分档合并。阳性、阴性分别逐例删除，按每层 `(n−1)²/n × 删除后 AUC 的样本方差` 求和，对照 [DeLong](https://pubmed.ncbi.nlm.nih.gov/3203132/) 正态区间。以上 `d=4`，似然比 `d=3`。 | TP/FN/FP/TN 为 94/16/47/143。敏感度 94/110；0.8545。特异度 143/190；0.7526。PPV 94/141；0.6667。NPV 143/159；0.8994。LR+、LR− 为 3.455、0.193。AUC 36481/41800，区间 0.83308439 至 0.91241800；0.8728（0.8331 至 0.9124）。 |

### 这些情况不能直接比较

- 基线表采用逐变量非缺失分母，先排除缺失分组。不能对比加权或配对样本、总体 SD、其他分位数算法或不同 SMD 定义。等大两组的 Pearson 恒等式不外推到不等大分组。样本不足两人不报样本 SD。无分类分母、零合并方差或奇异协方差时不以零差异代替不可估。参见 [tableone 的 SMD 定义](https://rdrr.io/cran/tableone/man/CreateTableOne.html)。
- 生存仅核对独立右删失、同一时间起点、非加权两组比较。不同并列处理、延迟入组、竞争风险、对数或双对数区间不直接比。中位数取首次达到或低于 0.5 的时点，非平台中点。[不向组内末次观察后外推](https://stat.ethz.ch/R-manual/R-devel/library/survival/html/summary.survfit.html)。末次风险集全事件时的区间没有用演示数据验证。Log-rank 不是小样本精确检验。
- Meta 参照是无零格、独立双臂试验的 DL 模型。不能直接套用 REML、Mantel–Haenszel、Hartung–Knapp、不同自由度或校正策略的结果。预测区间采用近似 t 值（自由度 `k−2`），只核对 13 项总体，不声称其他 `k` 的精度。单个零格加 0.5 只做规则测试，不代表稀有事件方法合宜。负数、空组、双臂零事件或全事件须暂停确认，不能静默删除研究。单研究只展示本研究 RR，兼容字段 `pooled_rr` 不是合并证据。分层差异不能证明解释了异质性，参见 [Cochrane 手册第 10 章](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)。
- 诊断仅核对单次独立观察、分数越高越阳性、同分按半胜和单一预设阈值。阈值、方向、病例谱、抽样患病率、聚类、部分 AUC、Bootstrap 或其他区间方法变化时需另立参照。无预测阳性或阴性时，相应预测值和区间为 `null`。参考阳性或阴性不足两例时本脚本停止；不能据此认定四格计数本身无效。AUC 不证明校准或临床效用。
- 生存事件与诊断参考编码只接受数值 0 或 1，不截断小数。无效行计入 `excluded_invalid_rows`；一旦排除不在获批计划中，暂停使用有关结果。不要以无效值被剔除代替缺失机制评估。

## 统计方法与结果报告

- **SAMPL guidelines**（Statistical Analyses and Methods in the Published Literature）——医学期刊统计
  方法与结果报告的核心指南，规定效应量、置信区间、P值精确报告等要求。dyz-med-analyze 生成的
  methods-statistical-analysis.md / results-statistical-analysis.md 应遵循其报告习惯。
## 报告规范中的统计相关条目

- **CONSORT 2025**——现行随机试验报告规范，已取代 CONSORT 2010；统计方法、分析人群、结局估计和
  不确定性报告应按当前清单核对：
  https://www.bmj.com/content/389/bmj-2024-081123
- **STROBE**——观察性研究报告规范，第12项（统计方法，含混杂控制、缺失数据处理、亚组/交互分析说明）
  与本技能的"混杂因素处理"、"计划外分析声明区"直接呼应。
- **TRIPOD+AI**——预测模型开发与验证研究的现行报告框架；适用时从 EQUATOR 页面进入当前材料：
  https://www.equator-network.org/reporting-guidelines/tripod-statement/

## 因果推断与敏感性相关（与 dyz-med-sensitivity 衔接）

- VanderWeele TJ, Ding P. "Sensitivity Analysis in Observational Research: Introducing the E-Value."
  Annals of Internal Medicine, 2017. ——E-value方法的原始文献，dyz-med-sensitivity 中E-value计算的方法学
  依据；dyz-med-analyze 在观察性研究的分析计划中若涉及未测量混杂讨论，应与此一致。

## 临床研究行为规范

- **ICH E9 / E9(R1)**——临床试验统计原则及 estimand 与敏感性分析框架。用其指导分析目标、分析人群、
  缺失数据和敏感性分析的预先规定；不要把报告规范当成统计方法选择器。
- **赫尔辛基宣言**——人体研究伦理原则，涉及原始患者数据处理时的伦理背景。

## 期刊与出版伦理

- **ICMJE 建议**（Recommendations for the Conduct, Reporting, Editing, and Publication of Scholarly
  Work in Medical Journals）——涉及统计方法描述在稿件中的呈现要求。
