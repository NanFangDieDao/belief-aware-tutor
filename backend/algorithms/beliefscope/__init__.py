"""研究点一（BeliefScope）协议的体检实现（DOC-04 4.1–4.4，ADR-011）。

checkup_set：体检集加载与哈希核对；protocol：采样计划、消息拼接、目标绑定的回答解析；
metrics：条件比较 τ、族内 E/P/A/Q、模型层面的均值、BCa 区间与留一族分析。
只依赖标准库与 PyYAML，不依赖 Web 框架与 ORM。
"""
