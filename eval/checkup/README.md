# 体检分析与 F1 冻结（评估一，DOC-08 第 2 节）

| 文件 | 内容 |
| --- | --- |
| `results/reference/<模型>/` | 四个参照模型的体检运行结果（`tools.checkup run` 的采样与元数据，`score` 的指标、各族明细与报告） |
| `b0_failure.py`、`b0_failure_by_prop.json` | 研究点二普通导师测试会话的逐命题失败率 F_{m,v}（取自阶段三的整段盲核查，Qwen 两个模型为同口径重核版） |
| `analyze.py` → `results/reference/analysis.md` | (a) 模型 × 命题 Spearman；(b) 模型层面排序；(c) 两组可分性 |
| `freeze_f1.py` → `../frozen/F1_rules.json` | F1 冻结清单：体检集、体检协议、beliefscope 源文件哈希、档位规则 rule-1.0、调度升级条件 sched-1.0 |

参照模型结果与规则的确定见 DOC-08 2.8 与 DOC-04 4.4（变更 C-009）：档位规则以概率通道证据响应 E 的点估计为依据，τ_E = 9.8 个百分点。

```bash
python eval/checkup/analyze.py
python eval/checkup/freeze_f1.py
```
