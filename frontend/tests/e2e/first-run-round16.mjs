// 第 16 轮 R16-07、R16-16 的首次使用走查（TC-230）。在清空后的库上运行（只有 A01 与 S001，见 tools/reset_for_production.py）。
// 用法：BASE=http://127.0.0.1:8799 T=A01:<邀请码> S=S001:<邀请码> MODEL_URL=http://127.0.0.1:18080/v1 MODEL_KEY_ENV=BAT_TEST_MODEL_KEY \
//        node tests/e2e/first-run-round16.mjs <截图目录> tests/e2e/first-run-lecture.md
// 第一段：没有模型、没有课程时，教师 10 页、学生 2 页在 1440 与 390 两种宽度下截图；
// 第二段：登记模型 → 体检 → 建课程 → 保存导师设置 → 导入讲义 → 开放给全体学生 → 生成学生账号，再用 S001 提一个问题。
// 全程控制台 0 条错误、网络 0 个 4xx/5xx，否则退出码为 1。
import { mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , out = 'screenshots/first-run', lecture] = process.argv
const BASE = process.env.BASE || 'http://127.0.0.1:8799'
const [TL, TC] = (process.env.T || '').split(':')
const [SL, SC] = (process.env.S || '').split(':')
mkdirSync(out, { recursive: true })
const b = await chromium.launch()
const errs = []
let n = 0

async function open(who, code, width = 1440) {
  const ctx = await b.newContext({ viewport: { width, height: width > 500 ? 900 : 844 }, locale: 'zh-CN' })
  const p = await ctx.newPage()
  p.on('response', (r) => { if (r.status() >= 400) errs.push(`[${who}] ${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`) })
  p.on('pageerror', (e) => errs.push(`[${who}] pageerror ${e.message}`))
  p.on('console', (m) => { if (m.type() === 'error') errs.push(`[${who}] console ${m.text()}`) })
  await p.goto(BASE + '/login'); await p.waitForTimeout(600)
  await p.locator('[data-test="login-name"]').fill(who)
  await p.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(code)
  await p.keyboard.press('Enter'); await p.waitForTimeout(1500)
  return p
}
const shot = async (p, name, wait = 1200) => {
  await p.waitForTimeout(wait)
  await p.screenshot({ path: `${out}/${String(++n).padStart(2, '0')}-${name}.png` })
}

// 第一段：空库
const TEACH = ['/teach', '/teach/conversations', '/teach/students', '/teach/students/accounts', '/teach/students/groups',
  '/teach/courses', '/teach/settings/models', '/teach/settings/teachers', '/teach/settings/export', '/teach/settings/compare']
for (const w of [1440, 390]) {
  const t = await open(TL, TC, w)
  for (const path of TEACH) { await t.goto(BASE + path); await shot(t, `empty-${w}${path.replaceAll('/', '_')}`, 1500) }
  await t.context().close()
  const s = await open(SL, SC, w)
  for (const path of ['/learn', '/learn/progress']) { await s.goto(BASE + path); await shot(s, `empty-${w}${path.replaceAll('/', '_')}`, 1500) }
  if (await s.locator('textarea').count()) errs.push(`[${SL}] 没有课程时仍显示输入框（${w}）`)
  await s.context().close()
}

// 第二段：六步
const t = await open(TL, TC)
await t.goto(BASE + '/teach/settings/models'); await t.waitForTimeout(1000)
await t.locator('[data-test="models-empty"] button').click(); await t.waitForTimeout(500)
const dlg = t.locator('.el-dialog')
await dlg.locator('input').nth(0).fill('qwen-plus')
await dlg.locator('input').nth(1).fill(process.env.MODEL_URL || 'http://127.0.0.1:18080/v1')
await dlg.locator('input').nth(2).fill('qwen-plus')
await dlg.locator('input').nth(3).fill(process.env.MODEL_KEY_ENV || 'BAT_TEST_MODEL_KEY')
await dlg.locator('button[type="submit"]').click()
await shot(t, 'model-registered', 2500)
await t.getByRole('button', { name: '发起体检' }).first().click(); await t.waitForTimeout(600)
await t.getByRole('button', { name: '发起体检' }).last().click()
for (let i = 0; i < 60; i++) { await t.waitForTimeout(5000); if (!/体检中|进行中|排队/.test((await t.locator('main').innerText()).slice(0, 600))) break }
await shot(t, 'checkup-done')
await t.goto(BASE + '/teach/courses'); await t.waitForTimeout(1000)
await t.locator('[data-test="courses-empty"] button').click(); await t.waitForTimeout(400)
await t.locator('form.nc button[type="submit"]').click(); await t.waitForTimeout(2000)
const course = t.url().split('#')[0]
await shot(t, 'lectures-wait-config')
await t.goto(course + '#tutor'); await t.waitForTimeout(1800)
await t.locator('[data-test="config-form"] button[type="submit"]').click()
await shot(t, 'tutor-saved', 2500)
await t.goto(course); await t.waitForTimeout(1500)
await t.locator('input[type="file"]').setInputFiles(lecture)
for (let i = 0; i < 60; i++) { await t.waitForTimeout(3000); if (!/正在|整理中|导入中|排队/.test(await t.locator('main').innerText())) break }
await shot(t, 'lecture-imported')
await t.goto(course + '#scope'); await t.waitForTimeout(1500)
await t.locator('.o-row[aria-label="全体学生"]').click()
await shot(t, 'scope-all', 2000)
await t.goto(BASE + '/teach/students/accounts'); await t.waitForTimeout(1200)
await t.locator('[data-test="invite-form"] .f-batch input').fill('2026春-1班')
await t.locator('[data-test="invite-form"] button[type="submit"]').click()
await shot(t, 'accounts-made', 2500)
await t.goto(BASE + '/teach'); await shot(t, 'insights-ready', 2000)
if (await t.locator('.guide').count()) errs.push('六步做完后学情页仍显示“开始使用”')
const s = await open(SL, SC)
await s.locator('textarea').fill('顺序表中间插入为什么是 O(n)？')
await s.keyboard.press('Enter')
for (let i = 0; i < 30; i++) { await s.waitForTimeout(2000); if (!(await s.locator('.send .spinner').count())) break }
await shot(s, 'student-answer', 1500)
await t.goto(BASE + '/teach/conversations'); await shot(t, 'conversations', 1500)
await b.close()
console.log(errs.length ? errs.join('\n') : '0 条错误、0 个 4xx')
process.exit(errs.length ? 1 : 0)
