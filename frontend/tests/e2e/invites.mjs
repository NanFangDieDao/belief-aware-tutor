// 邀请与协作教师页连续生成两批（BUG-009 回归，TC-006 的界面部分）：先生成学生批次、再生成教师批次，
// 两批都留在页面上，各自自动下载 CSV；批次名输入框清空；右侧显示刚生成的批次。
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
await page.getByPlaceholder('如 S017').fill(cred.login_name)
await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
await page.getByRole('button', { name: '进入' }).click()
await page.waitForURL((u) => !u.pathname.startsWith('/login'))
await page.goto(demo.base + '/teach/settings/people')
await page.waitForLoadState('networkidle')

const stamp = Date.now().toString(36)
const downloads = []
page.on('download', (d) => downloads.push(d.suggestedFilename()))
for (const [role, label, n] of [['student', `e2e-s-${stamp}`, 3], ['teacher', `e2e-t-${stamp}`, 2]]) {
  await page.getByLabel('角色').selectOption(role)
  await page.getByLabel('数量').fill(String(n))
  await page.getByLabel('批次名', { exact: true }).fill(label)
  await page.getByRole('button', { name: '生成', exact: true }).click()
  await page.getByText(`批次 ${label}`).waitFor({ timeout: 5000 }).catch(() => fail(`没有显示批次 ${label}`))
  await page.waitForTimeout(600)
  if (await page.getByLabel('批次名', { exact: true }).inputValue()) fail('生成后批次名没有清空')
}
const cards = await page.locator('.made .created').count()
if (cards !== 2) fail(`应保留 2 批，实际 ${cards} 批`)
const first = await page.locator('.made .created strong').first().textContent()
if (!first?.includes(`e2e-t-${stamp}`)) fail('最新的一批没有排在最上面')
if (downloads.length !== 2) fail(`应自动下载 2 个 CSV，实际 ${downloads.length} 个：${downloads.join('，')}`)
if (!(await page.locator('table.data tbody tr').count())) fail('右侧没有显示刚生成的批次')
await page.screenshot({ path: `${outDir}/invites-two-batches.png` })
await browser.close()
console.log(JSON.stringify({ downloads, errors }, null, 1))
process.exit(errors.length ? 1 : 0)
