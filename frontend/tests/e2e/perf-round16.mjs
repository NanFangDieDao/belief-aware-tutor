// 第 16 轮 R16-10 的首屏测量（TC-232）：390×844、慢速 4G（往返 150 ms、下行 1.6 Mbps、上行 750 kbps）、CPU 降速 4 倍、不带缓存。
// 量登录页（未登录）、学生对话页、教师学情页：首次内容绘制、最大内容绘制、可操作时间（登录框可输入 / 主区域标题出现）、
// 传输字节数（按线上实际编码后的大小）、请求数，以及代码编辑器的大包是否在首屏加载。
// 用法：BASE=http://127.0.0.1:8799 T=A01:<邀请码> S=S001:<邀请码> node tests/e2e/perf-round16.mjs [输出 .json]
import { writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const BASE = process.env.BASE || 'http://127.0.0.1:8799'
const [TL, TC] = (process.env.T || '').split(':')
const [SL, SC] = (process.env.S || '').split(':')
const out = process.argv[2]
const b = await chromium.launch()
const rows = []

async function measure(name, path, ready, who) {
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, locale: 'zh-CN' })
  const p = await ctx.newPage()
  if (who) {                                     // 先不限速登录，拿到会话
    await p.goto(BASE + '/login'); await p.waitForTimeout(500)
    await p.locator('[data-test="login-name"]').fill(who[0])
    await p.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(who[1])
    await p.keyboard.press('Enter'); await p.waitForTimeout(1500)
    await p.goto('about:blank')
  }
  const cdp = await ctx.newCDPSession(p)
  await cdp.send('Network.enable')
  await cdp.send('Network.clearBrowserCache')
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true })
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8 })
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
  let bytes = 0, reqs = 0
  const urls = new Map()
  cdp.on('Network.requestWillBeSent', (e) => urls.set(e.requestId, e.request.url))
  cdp.on('Network.loadingFinished', (e) => { bytes += e.encodedDataLength; reqs++ })
  await p.addInitScript(() => {
    window.__lcp = 0
    new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lcp = e.startTime }).observe({ type: 'largest-contentful-paint', buffered: true })
  })
  const t0 = Date.now()
  await p.goto(BASE + path, { waitUntil: 'commit' })
  await p.waitForSelector(ready, { state: 'visible', timeout: 120000 })
  const interactive = Date.now() - t0
  await p.waitForLoadState('networkidle', { timeout: 120000 }).catch(() => {})
  const m = await p.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0]
    const fcp = performance.getEntriesByName('first-contentful-paint')[0]
    return { fcp: Math.round(fcp?.startTime || 0), lcp: Math.round(window.__lcp), dcl: Math.round(nav.domContentLoadedEventEnd), load: Math.round(nav.loadEventEnd) }
  })
  const all = [...urls.values()]
  const row = { name, path, ...m, interactive, kb: Math.round(bytes / 1024), reqs, editor: all.some((u) => /CodeEditor|editor\.worker/.test(u)) }
  rows.push(row)
  console.log(`${name}：首次内容 ${row.fcp} ms，最大内容 ${row.lcp} ms，可操作 ${row.interactive} ms，传输 ${row.kb} KB / ${row.reqs} 个请求，编辑器大包${row.editor ? '已加载' : '未加载'}`)
  await ctx.close()
}

await measure('登录页', '/login', '[data-test="login-name"]')
if (SL) await measure('学生对话页', '/learn', '#main h1, #main .hello, #main textarea', [SL, SC])
if (TL) await measure('教师学情页', '/teach', '#main h1', [TL, TC])
await b.close()
if (out) writeFileSync(out, JSON.stringify(rows, null, 2))
