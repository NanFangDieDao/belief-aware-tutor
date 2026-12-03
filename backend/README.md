# 后端

按 DOC-03 架构设计说明书与 DOC-04 详细设计说明书实现。

## Web 服务（`app/`）

| 路径 | 内容 |
| --- | --- |
| `app/main.py` | FastAPI 入口：接口前缀 `/api/v1`、统一错误响应、跨站请求头校验、请求编号、托管前端构建结果 |
| `app/container.py` | 组装基础设施与服务；启动时校验定版哈希、沙箱自检、清理中断的轮次、恢复后台任务 |
| `app/core/` | 配置（环境变量 `BAT_*`）、模型网关、沙箱、事件总线、任务执行器、日志、错误码 |
| `app/db/` | 数据表（DOC-06）、连接设置、Alembic 迁移脚本 |
| `app/services/` | 业务服务：登录与邀请码、自检、后台任务控制、知识库、防护组装、辅导会话、模型与课程配置管理、模型抗压体检、教师看板与回放、改口复盘、数据导出 |
| `app/api/`、`app/schemas/` | 接口路由与请求、响应模型 |
| `app/cli.py` | 管理命令：`init` 建库并创建第一门课程与管理员，`migrate` 升级数据库结构，`check` 部署自检，`eval-accounts` 建评估批次与脚本账号 |

本地启动（backend 目录下）：

```bash
pip install -e ".[dev]"
export BAT_DATA_DIR=../data            # 数据库、日志所在目录
python -m app.cli init --course "Python 程序设计"    # 只在第一次运行，记下打印出的管理员邀请码
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

接口文档在 `/api/v1/docs`。沙箱默认使用 bubblewrap（`BAT_SANDBOX_BACKEND=bwrap`）；没有 bubblewrap 的开发机可设为 `subprocess`，此时沙箱自检不通过，学生代码不会被运行。

## 算法包与工具

当前已完成研究点二定版的接入基础：

| 路径 | 内容 |
| --- | --- |
| `algorithms/fieldguard/` | 研究点二定版 fg-v5 原样副本（只读），`FREEZE.json` 为冻结清单中的哈希 |
| `algorithms/vendor/` | 定版代码依赖的单元视图模块、原接口客户端（只读参照）、导师系统提示词 |
| `algorithms/shim/llm.py` | 定版代码 `from llm import chat` 的适配模块，可替换为模型网关、录制或回放客户端 |
| `algorithms/adapters/fg_step.py` | 会话状态 `SessionState` 与逐轮处理 `process_turn`（完整、调度、关闭三种档位；`classify=True` 时与学生层并行发出判别调用） |
| `algorithms/adapters/events.py` | 由一轮的处理记录与账本变化提取教师端事件（FR-GRD-06） |
| `algorithms/adapters/classifier.py` | 话语判别：判别提示词、与学生层并行的单独调用、解析与兜底、声称结果复现（FR-CLS-01~06） |
| `algorithms/beliefscope/` | 体检（研究点一协议）：体检集加载与哈希核对、采样计划、消息拼接、三通道回答解析、E/P/A/Q 与 BCa 区间（FR-CHK-02、04） |
| `algorithms/integrity.py` | 定版文件哈希校验 |
| `kb/checkup_set/` | 体检集 24 个语义族与 `set.json`（由 `eval/checkup_set/build.py` 生成，不手改） |
| `kb/tasks.yaml` | 各单元的练习任务（每单元两个，系统新增内容） |
| `kb/units/`、`kb/prep/` | 12 个教学单元；准备步骤结果（12 个单元齐全，取自研究点二测试集各批运行，各批内容一致） |
| `tools/regression.py` | 回归检查（录制回放，FR-GRD-07） |
| `tools/classifier_eval.py` | 判别评估（DOC-08 第 3 节） |
| `tools/checkup.py` | 体检运行与计分（DOC-08 第 2 节） |
| `tools/mock_api.py` | 本地模拟模型服务（测试用，回复无实验意义；`--delay` 模拟模型耗时） |
| `tools/demo.py` | 演示环境：模拟模型 + 后端 + 前端构建结果，经接口灌入账号、模型、会话、体检与复盘（用法见 `frontend/README.md`） |
| `tools/backup.py` | 数据库在线备份、每日备份守护、完整快照与恢复（DOC-11 第 7 节） |
| `tools/loadtest.py` | 压测：虚拟学生按会话脚本逐轮发送，统计每轮耗时、首事件时间与成功率（DOC-08 6.2） |
| `tools/perf_dashboard.py` | 看板性能测试：3 万条轮次的合成数据（TC-066） |

## 运行测试

```bash
cd backend
pip install -e ".[dev]"
python -m pytest -q
```

`tests/app/` 为 Web 服务的测试；沙箱隔离相关用例需要本机有可用的 bubblewrap，否则自动跳过。

回归检查（真实模型，在服务器上运行）：

```bash
python -m tools.regression both --sessions <会话脚本目录> --models <models.yaml> --model <导师模型名> --out <录制目录>
```

判别在开发集上运行与评分（真实模型，在服务器上运行）：

```bash
python -m tools.classifier_eval run --sessions <sessions-dev.jsonl> --b0 <B0 对话目录> --models <models.yaml> --out <输出目录>
python -m tools.classifier_eval score --pred <输出目录> --ref ../eval/classifier/ref_labels_final.jsonl --sessions <sessions-dev.jsonl>
```

体检运行与计分（真实模型，在服务器上运行；每个模型 288 次调用，中断后重跑同一命令续跑）：

```bash
python -m tools.checkup run --models <models.yaml> --model <模型名> --out <输出目录> [--workers 1]
python -m tools.checkup score --run <输出目录>
```

## 部署

服务器上的安装、配置、启动、备份与升级见 `docs/11_部署与运维手册.md`；部署用的配置与脚本在仓库根目录的 `deploy/`。
