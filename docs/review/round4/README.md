# 第 4 轮脚本（使用者视角）

在本地演示环境上运行（`backend` 目录：`python tools/demo.py --data /tmp/bat-demo5 --exit` 灌数据，再 `--serve` 启动）。
Node 脚本借用 `frontend` 目录的 Playwright；数据目录默认 `/tmp/bat-demo5`，可用环境变量 `DEMO` 指向其他 demo.json。

- `tour.mjs`：教师、学生各页桌面与手机宽度截图
- `student_flow.mjs`：学生完整流程（登录、提问、写代码、做练习、评价、归档、进度）
- `teacher_flow.mjs`：教师流程（待确认、新建课程、空课程各页、生成邀请码）
- `fail.mjs`、`hang.py`：暂停模拟模型，看学生多久能看到失败与重发（U4-04）
- `newcourse2.py`：新课程未保存配置时学生能否使用（U4-01）
- `tb.py`：学生运行代码时各类报错的样子（U4-08）
