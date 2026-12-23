# 诊断阈值与分母 / Diagnostic thresholds and denominators

模拟数据，非诊疗规则。预设评分 ≥ 0.50 判阳性，低于阈值判阴性。先按模拟参考标签拆分分母，再核对[四格表](../results/confusion-and-metrics.md)。

- 参考阳性 110 例：敏感度 94/110，漏诊比例 16/110。
- 参考阴性 190 例：特异度 143/190，误报比例 47/190。
- 评分阳性中的参考阳性比例为 94/141，不是敏感度；评分阴性中的参考阴性比例为 143/159。

## 交给导师的问题

若另一个门诊患病率降低，而敏感度和特异度保持不变，阳性预测值如何变化？请用参考阴性者增加对误报人数的影响解释。抬高阈值时，应一起检查哪些错误？

## 复核提示

在上述假设下，阳性预测值降低。对同一评分序列抬高阈值，误报数不会增加，漏诊数不会减少。AUC 描述排序能力，不能代替阈值选择。核实人群、取样过程、参考标准、盲法和排除原因后才能讨论实际场景。

The cutoff is a simulation input, not an optimized clinical threshold. Compare false negatives and false positives at the intended operating point. Predictive values depend on prevalence.
