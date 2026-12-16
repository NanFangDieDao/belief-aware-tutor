import { execSync } from 'node:child_process'
import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// 页脚的版本号（第 12 轮 U12-05）：构建时取当前提交的短哈希，和发布包名 bat-<短哈希> 一致；取不到时留空
function rev() {
  try { return execSync('git rev-parse --short HEAD', { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim() } catch { return '' }
}

// 开发时把 /api 代理到本机后端（uvicorn 默认 8000）；构建结果由后端托管（BAT_FRONTEND_DIST 指向 dist）
export default defineConfig({
  plugins: [vue()],
  define: { __APP_VERSION__: JSON.stringify(process.env.BAT_VERSION || rev()) },
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  build: {
    target: 'es2020',
    chunkSizeWarningLimit: 4000,
  },
  test: { environment: 'jsdom', include: ['tests/**/*.spec.ts'] },
})
