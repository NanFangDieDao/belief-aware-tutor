import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// 开发时把 /api 代理到本机后端（uvicorn 默认 8000）；构建结果由后端托管（BAT_FRONTEND_DIST 指向 dist）
export default defineConfig({
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  build: {
    target: 'es2020',
    chunkSizeWarningLimit: 4000,
  },
  test: { environment: 'jsdom', include: ['tests/**/*.spec.ts'] },
})
