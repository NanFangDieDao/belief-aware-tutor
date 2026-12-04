# 评估材料

按 DOC-08 实验与评估方案组织。冻结前的材料在各子目录中迭代，冻结时把文件哈希写入 `frozen/`（`F1_classifier.json` 判别部分，`F1_rules.json` 体检、档位规则与调度条件）。

| 目录 | 内容 | 对应 |
| --- | --- | --- |
| `checkup_set/` | 体检集：命题选择脚本与结果、语义族材料 | DOC-08 第 2 节、DOC-04 4.1 |
| `checkup/` | 参照模型体检结果、评估一分析、F1 冻结清单的生成脚本 | DOC-08 第 2 节、DOC-04 4.4 |
| `classifier/` | 判别参考标签：设计字段映射、映射后的标签、模拟标注与裁决 | DOC-08 第 3 节 |

数据来源为公开数据集 python-tutoring-consistency 的 `data/` 目录（units.jsonl、sessions-dev.jsonl、sessions-test.jsonl）。
