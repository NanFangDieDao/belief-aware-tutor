# 前端

学生端与教师端两个端的单页应用（2.0 起只有教师与学生，变更 C-017），按 DOC-04 第 6 节与 DOC-07 UI 设计规范 4.0（ui-ux-pro-max 生成的设计方案 `design-system/tutor/`，AI 原生风格，只有一套主题）实现。界面上不显示系统名称。

| 路径 | 内容 |
| --- | --- |
| `src/api/` | 接口客户端（统一前缀、跨站请求头、错误映射）；`schema.d.ts` 由后端 OpenAPI 生成，`types.ts` 补充手写的响应类型 |
| `src/composables/` | `useEventStream`（SSE：退避重连、序号续接与去重）、`useMotion`（动效，遵从“减少动态效果”）、`useTheme`（随系统外观、读取令牌、图表配色）、`useShell`（边栏开关、行内标题） |
| `src/stores/` | 登录状态、学生对话、学情与对话记录的共用筛选 |
| `src/components/` | 应用外壳（边栏、工具栏、账号菜单）、图标、处理卡片、统计块、数据条、分段选择、进度环、图表、代码编辑器、分析原因面板、教师端的处理过程与设置标签条（`teach/`）、对话相关组件（`chat/`）等 |
| `src/views/learn/` | 学生端：对话页与学习进度 |
| `src/views/teach/` | 教师端五页：学情、讲义与知识（`lectures/`）、学生与学生页、对话记录与对话详情（处理过程、分析原因）、设置（`settings/`） |
| `src/styles/` | 设计令牌（单一主题，另有提高对比度、降低透明度两档）、基础样式、动效、Element Plus 主题 |
| `src/nav.ts` | 教师端的边栏导航（学生端不设边栏） |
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
SCHEME=dark node tests/e2e/screens.mjs /tmp/bat-demo/demo.json screenshots-dark   # 系统为深色外观时，确认界面不变
```

账号与邀请码在 `/tmp/bat-demo/demo.json`。冒烟脚本以三种角色登录并逐页截图，发现控制台错误、学生页面出现教师端信息、越权路由未被拦截、页面底色与外观不一致、边栏无法收起或窄屏横向滚动时以非零状态退出。
