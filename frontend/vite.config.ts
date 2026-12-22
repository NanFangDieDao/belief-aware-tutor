import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath, URL } from 'node:url'
import { brotliCompressSync, constants, gzipSync } from 'node:zlib'
import vue from '@vitejs/plugin-vue'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

// 账号菜单里的版本号：第 16 轮 R16-08 起显示产品版本（package.json 的 version），提交哈希只写进发布包的 RELEASE 文件
const pkg = JSON.parse(readFileSync(fileURLToPath(new URL('./package.json', import.meta.url)), 'utf-8')) as { version: string }

// 首屏体积（第 16 轮 R16-10）：
// 1. 随包字体只留 woff2（目标浏览器都支持），去掉每条 @font-face 里的 woff 备选；
// 2. 字体不内联成 base64（原来有 27 个小字体文件被塞进首屏样式表，约 85 KB）；
// 3. 构建后给 js、css、svg、html 各生成 .gz 与 .br，后端按浏览器支持直接发送压缩好的文件。
const woff2Only = (): Plugin => ({
  name: 'bat-woff2-only',
  enforce: 'pre',
  transform(code, id) {
    if (!/@fontsource\/.+\.css$/.test(id)) return null
    return code.replace(/,\s*url\([^)]+\.woff\)\s*format\(['"]woff['"]\)/g, '')
  },
})
const precompress = (): Plugin => {
  let outDir = 'dist'
  return {
    name: 'bat-precompress',
    apply: 'build',
    configResolved(c) { outDir = c.build.outDir },
    closeBundle() {
      const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]))
      for (const f of walk(outDir)) {
        if (!/\.(js|css|svg|html|json)$/.test(f) || statSync(f).size < 1024) continue
        const raw = readFileSync(f)
        writeFileSync(f + '.gz', gzipSync(raw, { level: 9 }))
        writeFileSync(f + '.br', brotliCompressSync(raw, { params: { [constants.BROTLI_PARAM_QUALITY]: 11 } }))
      }
    },
  }
}

// 开发时把 /api 代理到本机后端（uvicorn 默认 8000）；构建结果由后端托管（BAT_FRONTEND_DIST 指向 dist）
export default defineConfig({
  plugins: [woff2Only(), vue(), precompress()],
  define: { __APP_VERSION__: JSON.stringify(process.env.BAT_VERSION || pkg.version) },
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  build: {
    target: 'es2020',
    chunkSizeWarningLimit: 4000,
    assetsInlineLimit: (file) => (/\.(woff2?|ttf|otf)$/.test(file) ? false : undefined),
  },
  test: { environment: 'jsdom', include: ['tests/**/*.spec.ts'] },
})
