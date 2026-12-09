"""外层编排（DOC-04 3.7、3.9、3.10，DOC-03B 第 4–7 节，变更 C-017）：检索、激活知识点、规划、课程上下文、出题与判题。

讲解检查仍是研究点二定版的逐轮流程（adapters/fg_step.process_turn），本包只决定“给导师模型看什么”和“检查范围由哪些知识点组成”。
各提示词与参数在开发集上调整后冻结（F4），版本号写入轮次记录。
"""
PLAN_VERSION = 'plan-1.2'
CTX_VERSION = 'ctx-1.2'
ACT_VERSION = 'act-1.1'
EX_VERSION = 'ex-1.0'
GUARD_VERSION = 'guard-1.0'
AGENT_VERSION = f'{PLAN_VERSION}/{CTX_VERSION}/{ACT_VERSION}/{EX_VERSION}/{GUARD_VERSION}'
