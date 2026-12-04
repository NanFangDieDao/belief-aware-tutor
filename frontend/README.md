# 前端

学生端、教师端、管理端三个端的单页应用，按 DOC-04 第 6 节与 DOC-07 UI 设计规范 2.0（苹果原生风格，浅色与深色随系统）实现。界面上不显示系统名称。

| 路径 | 内容 |
| --- | --- |
| `src/api/` | 接口客户端（统一前缀、跨站请求头、错误映射）；`schema.d.ts` 由后端 OpenAPI 生成，`types.ts` 补充手写的响应类型 |
| `src/composables/` | `useEventStream`（SSE：退避重连、序号续接与去重）、`useMotion`（动效，遵从“减少动态效果”）、`useTheme`（随系统外观、读取令牌、图表配色）、`useShell`（边栏开关、行内标题） |
| `src/stores/` | 登录状态、学生对话、学情与对话记录的共用筛选 |
| `src/components/` | 应用外壳（边栏、工具栏、账号菜单）、图标、处理卡片、统计块、数据条、分段选择、进度环、图表、代码编辑器、复盘面板等 |
| `src/views/learn/` | 学生端：单元列表与会话页 |
| `src/views/teach/` | 教师端五页：学情、讲义与知识（`lectures/`）、学生与学生页、对话记录与对话详情（处理过程、分析原因）、设置（`settings/`） |
| `src/views/admin/` | 管理端：模型、体检与对比、课程配置、知识库、账号与邀请码、导出 |
| `src/styles/` | 设计令牌（浅色、深色、提高对比度、降低透明度）、基础样式、动效、Element Plus 主题 |
| `src/nav.ts` | 教师与管理员的边栏导航 |
| `tests/unit/` | vitest 单元测试 |
| `tests/e2e/screens.mjs` | Playwright 界面冒烟与截图 |

## 开发

```bash
cd frontend
npm install
npm run dev          # 开发服务器，/api 代理到 127.0.0.1:8000 的后端
npm run build        # 类型检查并构建到 dist/，由后端托管（BAT_FRONTEND_DIST）
npm test             # 单元测试
npm run gen:api      # 后端接口变化后重新生成 src/api/schema.d.ts（需在 backend 目录可导入 app）
```

## 演示环境与界面冒烟

演示环境用本地模拟模型，不消耗真实模型调用，回答没有实验意义：

```bash
cd frontend && npm run build
cd ../backend && python tools/demo.py --data /tmp/bat-demo --exit     # 灌入演示数据后退出
python tools/demo.py --data /tmp/bat-demo --serve                      # 再次启动，浏览器打开 http://127.0.0.1:8765
cd ../frontend && node tests/e2e/screens.mjs /tmp/bat-demo/demo.json screenshots
SCHEME=dark node tests/e2e/screens.mjs /tmp/bat-demo/demo.json screenshots-dark   # 深色外观
```

账号与邀请码在 `/tmp/bat-demo/demo.json`。冒烟脚本以三种角色登录并逐页截图，发现控制台错误、学生页面出现教师端信息、越权路由未被拦截、页面底色与外观不一致、边栏无法收起或窄屏横向滚动时以非零状态退出。
