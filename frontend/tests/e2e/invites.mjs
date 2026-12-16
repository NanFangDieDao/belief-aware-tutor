// 学生账号页连续生成两批（BUG-009 回归，TC-006 的界面部分；第 13 轮 U13-04 新版面）：连续生成两批学生账号，
// 两批都留在批次表里并标“新”、各自自动下载 CSV；批次名输入框清空；最新的一批排在最上面并展开邀请码。
// 用法：node tests/e2e/invites.mjs <demo.json> [截图目录]
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const fail = (m) => errors.push(m)

const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', acceptDownloads: true })
const page = await ctx.newPage()
page.on('pageerror', (e) => fail(e.message))
const cred = demo.credentials.teacher[0]
await page.goto(demo.base + '/login')
await page.evaluate(async ([n, c]) => { await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' }, body: JSON.stringify({ login_name: n, invite_code: c }) }) }, [cred.login_name, cred.invite_code])
await page.goto(demo.base + '/teach/students/accounts')
await page.locator('[data-test=invite-form]').waitFor()
await page.waitForLoadState('networkidle')

const stamp = Date.now().toString(36)
const downloads = []
page.on('download', (d) => downloads.push(d.suggestedFilename()))
for (const [label, n] of [[`e2e-a-${stamp}`, 3], [`e2e-b-${stamp}`, 2]]) {
  await page.getByLabel('数量').fill(String(n))
  await page.getByLabel('批次名', { exact: true }).fill(label)
  await page.getByRole('button', { name: '生成', exact: true }).click()
  await page.locator('[data-test=batch-row]', { hasText: label }).waitFor({ timeout: 5000 }).catch(() => fail(`没有显示批次 ${label}`))
  await page.waitForTimeout(700)
  if (await page.getByLabel('批次名', { exact: true }).inputValue()) fail('生成后批次名没有清空')
}
const fresh = await page.locator('[data-test=batch-row]:has(.new)').count()
if (fresh !== 2) fail(`应有 2 批标“新”，实际 ${fresh} 批`)
const first = await page.locator('[data-test=batch-row]').first().textContent()
if (!first?.includes(`e2e-b-${stamp}`)) fail('最新的一批没有排在最上面')
if (downloads.length !== 2) fail(`应自动下载 2 个 CSV，实际 ${downloads.length} 个：${downloads.join('，')}`)
if (!(await page.getByText('邀请码只显示这一次').count())) fail('刚生成的批次没有展开邀请码')
await page.screenshot({ path: `${outDir}/invites-two-batches.png` })
await browser.close()
console.log(JSON.stringify({ downloads, errors }, null, 1))
process.exit(errors.length ? 1 : 0)
