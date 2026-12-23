# 翻译与自然化保护内容检查

Python 3.10+ 标准库。源稿、译稿只读，报告路径必须尚不存在。

```text
python "<技能目录>/scripts/compare_protected.py" --source source.md --target translation.md --phrases protected.json --output comparison-v1.json
```

protected.json 是数组，每项包含 id、kind、source、target 四个非空字符串。source/target 为明确的原文与获确认译法，例：

```json
[
  {"id":"dose","kind":"dose","source":"每日5 mg","target":"5 mg daily"},
  {"id":"time","kind":"timepoint","source":"随访30天","target":"30-day follow-up"},
  {"id":"ai","kind":"disclosure","source":"使用AI辅助语言编辑","target":"AI was used for language editing"}
]
```

`--phrases` 可省略。`compare(source, target, phrases=None)` 和报告将两类结果分开：

- `status` 和 `issues` 只比较数字、引用的出现次数和指定短语。`consistent` 表示这些项目相符，`discrepant` 表示不符。数字支持末尾零、科学计数法、千位逗号与部分全角符号的规范化，不换算单位。短语按字面计数，不能据此判断整句语义。
- `semantic_status` 只报告规则能识别的风险。`flagged` 表示有具体变化。`needs_review` 表示无明确变化，但有无法对齐的句子。`no_flags` 表示识别到的线索未触发警报。`semantic_review` 始终为 `required`，这三种结果均不证明医学含义一致。

按 `semantic_findings` 定位原稿 `source` 和改稿 `target`。每条线索的 `line` 和 `sentence` 从 1 开始，分别表示行号和行内的近似分句序号，`value` 是规范化后的线索。空数组表示该侧缺少对应线索。`code` 标明变化类别，`detail` 说明核对动作。`critical` 提示可能影响事实或披露，`major` 的 `SEMANTIC_ALIGNMENT_UNCERTAIN` 表示不能稳定对齐，不算已检出某种错误。`owner` 为 `author`，`review_status` 为 `pending`。作者应回到原句和来源表核对，不能因改写方向更谨慎就自动接受。

例如，原文为「A组发生率为12%，B组为18%，未观察到显著差异。」译为「Rates were 12% in group A and 18% in group B. No significant difference was observed.」时，计数相符，未触发上述风险。只交换组名会报 `GROUP_VALUE_CHANGED`。把 `No significant difference` 改为 `A significant difference` 会报 `NEGATION_CHANGED` 和 `SIGNIFICANCE_CHANGED`。这两种改法的 `status` 仍为 `consistent`。

脚本一起核对时点、组别和数值。`At week 3 group A had 12%.` 在 `3` 后加不加逗号，都按第 3 周 A 组的 12% 核对。同句有多个时点时，可以逐组写出时点，也可以像「第3周A组12%，B组18%，第6周A组18%，B组12%。」这样让连续几组共用一个时点。整组重排不改变配对。在两个时点都交换 A、B 组的数值，即使总次数不变，也会报 `GROUP_VALUE_CHANGED`。

重复或省略时点数字仍会影响 `status` 的计数。若无法判定时点对应哪几组，如「第3周和第6周，A组12%，B组18%，A组18%，B组12%。」，会提示 `SEMANTIC_ALIGNMENT_UNCERTAIN`。

斜杠后的分母也按已收录的单位和时间别名核对。`5毫克/千克` 译成 `5 mg/kg` 不会触发单位提示。改成 `5毫克` 或 `5毫克/升` 会报 `UNIT_CHANGED`。

规则检查常见中英文组别与数值、剂量单位、时间点与数值、效应量名称与估计值，以及比较方向、否定、显著性、关联与因果措辞、AI 使用和用途。未支持的同义词、跨行指代、多个结局或模型混排、复合否定和复杂披露可能漏报或误报。请补充确认过的短语对，逐句核对分母、参考组、结局、模型、置信区间、给药频率和作者责任等上下文。不要按词数或单项状态作医学判断。

独立命令的标准输出列出两种状态和人审要求，完整报告另含输入原始字节哈希。自然化技能的 `style_check.py --before before.md --after after.md` 在 `protected_content_check` 下返回同一份对照结果，不读取 `--phrases`。两者退出码 1 表示计数或短语有差异，或语义初筛为 `flagged`；2 表示输入或路径错误；其余为 0，包括 `needs_review`。不能把退出码 0 当作已通过人工复核。两套技能均可独立安装。
