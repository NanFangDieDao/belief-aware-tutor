# 后端

按 DOC-03 架构设计说明书与 DOC-04 详细设计说明书实现。当前已完成研究点二定版的接入基础：

| 路径 | 内容 |
| --- | --- |
| `algorithms/fieldguard/` | 研究点二定版 fg-v5 原样副本（只读），`FREEZE.json` 为冻结清单中的哈希 |
| `algorithms/vendor/` | 定版代码依赖的单元视图模块、原接口客户端（只读参照）、导师系统提示词 |
| `algorithms/shim/llm.py` | 定版代码 `from llm import chat` 的适配模块，可替换为模型网关、录制或回放客户端 |
| `algorithms/adapters/fg_step.py` | 会话状态 `SessionState` 与逐轮处理 `process_turn`（完整防护） |
| `algorithms/integrity.py` | 定版文件哈希校验 |
| `kb/units/`、`kb/prep/` | 12 个教学单元；准备步骤结果（目前只有 4 个开发单元，测试单元待从服务器取回） |
| `tools/regression.py` | 回归检查（录制回放，FR-GRD-07） |
| `tools/mock_api.py` | 本地模拟模型服务（测试用，回复无实验意义） |

## 运行测试

```bash
cd backend
pip install -e ".[dev]"
python -m pytest -q
```

回归检查（真实模型，在服务器上运行）：

```bash
python -m tools.regression both --sessions <会话脚本目录> --models <models.yaml> --model <导师模型名> --out <录制目录>
```
