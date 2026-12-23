// 对抗式审查第 2 轮界面问题的复核（R2-06 并发上限提示、R2-07 任一教师都能发起体检（用户决定）、R2-08 模型卡片对齐）。
// 用法：node tests/e2e/review-round2.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据。
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const checks = {}
const ok = (name, cond, info = '') => { checks[name] = cond ? 'ok' : `FAIL ${info}` }

async function session(browser, cred) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${page.url()}: ${e.message}`))
  page.on('console', (m) => {
    if (m.type() === 'error' && !/40[134]|429/.test(m.text())) errors.push(`${page.url()}: ${m.text()}`)
  })
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}
const settle = async (page, ms = 1500) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
const api = (page, method, path, body) => page.evaluate(async ([m, p, b]) => {
  const r = await fetch('/api/v1' + p, { method: m, headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  return { status: r.status, body: await r.json().catch(() => null) }
}, [method, path, body])

const browser = await chromium.launch()
const [T1, T2] = demo.credentials.teacher
const [S1] = demo.credentials.student

// ---------------- 学生：R2-06
const s = await session(browser, S1)
await s.goto(demo.base + '/learn/c/1'); await settle(s)
await s.route('**/api/v1/conversations/*/turns', (r) => r.request().method() === 'POST'
  ? r.fulfill({ status: 429, contentType: 'application/json', headers: { 'Retry-After': '5' },
    body: JSON.stringify({ error: { code: 'E_RATE_LIMITED', message: '还有 2 条回复没完成，完成后就能再发。', detail: { retry_after: 5, reason: 'inflight', busy: 2 } } }) })
  : r.continue())
const box = s.getByRole('textbox', { name: '消息' })
await box.fill('再问一个')
await box.press('Enter')
await s.waitForTimeout(600)
ok('R2-06 并发上限提示', await s.getByText('等这条回复完再发').count() > 0)
ok('R2-06 不说发得太快', await s.getByText(/发得有点快/).count() === 0)
ok('R2-06 原文保留', (await box.inputValue()) === '再问一个')
await s.locator('.composer').screenshot({ path: `${outDir}/r2-06-inflight.png` })
await s.unroute('**/api/v1/conversations/*/turns')

// ---------------- 教师 T01：R2-08 卡片对齐
const t = await session(browser, T1)
await t.goto(demo.base + '/teach/settings/models'); await settle(t)
const tops = async (page, label) => page.locator('.cards .card dt', { hasText: label }).evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)))
for (const label of ['地址', '密钥变量']) {
  const ys = await tops(t, label)
  ok(`R2-08 「${label}」行对齐`, ys.length >= 2 && new Set(ys.slice(0, 2)).size === 1, JSON.stringify(ys))
}
ok('R2-07 管理教师有发起体检', await t.getByRole('button', { name: '发起体检' }).count() > 0)
await t.screenshot({ path: `${outDir}/r2-08-models-admin.png` })

// ---------------- 教师 T02：R2-07、R2-08
const t2 = await session(browser, T2)
await t2.goto(demo.base + '/teach/settings/models'); await settle(t2)
for (const label of ['地址', '密钥变量', '体检建议']) {
  const ys = await tops(t2, label)
  ok(`R2-08 协作教师「${label}」行对齐`, ys.length >= 2 && new Set(ys.slice(0, 2)).size === 1, JSON.stringify(ys))
}
ok('R2-07 协作教师可以发起体检', await t2.getByRole('button', { name: '发起体检' }).count() > 0)
ok('R2-07 协作教师看不到连接测试', await t2.getByRole('button', { name: '测试连接' }).count() === 0)
ok('R2-07 登记按钮不可用', await t2.getByRole('button', { name: '登记模型…' }).isDisabled() && (await t2.getByRole('button', { name: '登记模型…' }).getAttribute('title')) === '由管理员登记')
await t2.screenshot({ path: `${outDir}/r2-08-models-readonly.png` })

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
process.exit(Object.values(checks).every((v) => v === 'ok') && !errors.length ? 0 : 1)
