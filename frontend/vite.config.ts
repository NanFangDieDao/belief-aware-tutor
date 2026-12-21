import { readFileSync } from 'node:fs'
import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// 账号菜单里的版本号：第 16 轮 R16-08 起显示产品版本（package.json 的 version），提交哈希只写进发布包的 RELEASE 文件
const pkg = JSON.parse(readFileSync(fileURLToPath(new URL('./package.json', import.meta.url)), 'utf-8')) as { version: string }

// 开发时把 /api 代理到本机后端（uvicorn 默认 8000）；构建结果由后端托管（BAT_FRONTEND_DIST 指向 dist）
export default defineConfig({
  plugins: [vue()],
  define: { __APP_VERSION__: JSON.stringify(process.env.BAT_VERSION || pkg.version) },
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  build: {
    target: 'es2020',
    chunkSizeWarningLimit: 4000,
  },
  test: { environment: 'jsdom', include: ['tests/**/*.spec.ts'] },
})
