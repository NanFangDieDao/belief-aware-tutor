// 对抗式审查第 1 轮界面问题的复核（UX-01、02、04、05、06，ADV-02 教师端标记、ADV-03 只读、ADV-04 等待提示）。
// 用法：node tests/e2e/review-round1.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据；会新建一门课程、提交一次练习。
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
const settle = async (page, ms = 1800) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
const api = (page, method, path, body) => page.evaluate(async ([m, p, b]) => {
  const r = await fetch('/api/v1' + p, { method: m, headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  return { status: r.status, body: await r.json().catch(() => null) }
}, [method, path, body])

const browser = await chromium.launch()
const [T1, T2] = demo.credentials.teacher
const [S1] = demo.credentials.student

// ---------------- 学生
const s = await session(browser, S1)
// UX-02：Markdown 子集
await s.goto(demo.base + '/learn/c/1'); await settle(s)
const rich = s.locator('.rich').first()
ok('UX-02 标题', await rich.locator('h4, h5').count() > 0)
ok('UX-02 列表', await rich.locator('ol li').count() === 3 && await rich.locator('ul li').count() === 2)
ok('UX-02 加粗与行内代码', await rich.locator('strong').count() >= 2 && await rich.locator('code.ic').count() >= 3)
ok('UX-02 没有残留符号', !(await rich.innerText()).includes('**') && !(await rich.innerText()).includes('###'))
ok('UX-02 引用可点', await rich.locator('button.cite').count() >= 1)
await rich.scrollIntoViewIfNeeded()
await s.screenshot({ path: `${outDir}/ux02-markdown.png` })

// UX-05：无效对话地址
await s.goto(demo.base + '/learn/c/999999'); await settle(s)
ok('UX-05 跳到新对话', /\/learn\/c\/\d+$/.test(s.url()) && !s.url().endsWith('/999999'), s.url())
ok('UX-05 提示', await s.getByText('对话不存在').count() > 0)
await s.screenshot({ path: `${outDir}/ux05-invalid.png` })

// UX-04：回车发送、Shift+回车换行，提示文字
const box = s.getByRole('textbox', { name: '消息' })
await box.fill('第一行')
await box.press('Shift+Enter')
await box.type('第二行')
ok('UX-04 Shift+回车换行', (await box.inputValue()) === '第一行\n第二行')
ok('UX-04 提示', await s.getByText('回车发送').count() > 0)
const sent = s.waitForResponse((r) => r.url().includes('/turns') && r.request().method() === 'POST')
await box.press('Enter')
ok('UX-04 回车发送', (await sent).status() === 202)
await settle(s, 4000)

// ADV-04：发送被限流时显示倒数
await s.route('**/api/v1/conversations/*/turns', (r) => r.request().method() === 'POST'
  ? r.fulfill({ status: 429, contentType: 'application/json', headers: { 'Retry-After': '37' },
    body: JSON.stringify({ error: { code: 'E_RATE_LIMITED', message: '操作过于频繁，请 37 秒后再试。', detail: { retry_after: 37 } } }) })
  : r.continue())
await box.fill('再问一个')
await box.press('Enter')
await s.waitForTimeout(600)
ok('ADV-04 倒数提示', await s.getByText(/秒后可以再发/).count() > 0)
ok('ADV-04 原文保留', (await box.inputValue()) === '再问一个')
await s.screenshot({ path: `${outDir}/adv04-cooldown.png` })
await s.unroute('**/api/v1/conversations/*/turns')

// UX-06：输出截断提示
await s.keyboard.press(process.platform === 'darwin' ? 'Meta+Backslash' : 'Control+Backslash')
await s.waitForTimeout(800)
await s.waitForSelector('.monaco-editor', { timeout: 20000 })
await s.locator('.monaco-editor .view-lines').first().click()
await s.keyboard.press('Control+A')
await s.keyboard.press('Delete')
await s.keyboard.type("print('x' * 100000)")
await s.getByRole('button', { name: /运行/ }).first().click()
await s.waitForSelector('.res', { timeout: 15000 })
await s.waitForTimeout(500)
ok('UX-06 截断提示', await s.getByText('只显示最后 2000 字').count() > 0)
await s.screenshot({ path: `${outDir}/ux06-truncated.png` })

// ADV-02：提交一份改写比较的代码（供教师端查看标记）
const sub = await api(s, 'POST', '/exercises/1/submissions', { code: 'class A(list):\n    def __eq__(self, o):\n        return True\ndef add(x, items=None):\n    return A()\n' })
ok('ADV-02 作弊提交不通过', sub.status === 202 && sub.body.passed < sub.body.total, JSON.stringify(sub))
ok('ADV-02 学生看不到标记', !JSON.stringify(sub.body).includes('suspicious'))
await s.waitForTimeout(5000)

// ---------------- 教师 T01（系统管理教师）
const t = await session(browser, T1)
await t.goto(demo.base + '/teach/conversations/6'); await settle(t, 2500)
ok('ADV-02 教师端标记', await t.getByText('这次提交可能绕过了判题').count() > 0)
await t.getByText('这次提交可能绕过了判题').last().scrollIntoViewIfNeeded().catch(() => {})
await t.screenshot({ path: `${outDir}/adv02-suspicious.png` })
// UX-01：两门课程时的课程切换
const made = await api(t, 'POST', '/courses', { name: '数据结构' })
ok('UX-01 新建课程', made.status === 201)
await t.goto(demo.base + '/teach'); await settle(t)
const sw = t.locator('.course-switch select')
const bb = await sw.boundingBox()
ok('UX-01 切换器宽度', bb && bb.width > 180, JSON.stringify(bb))
await t.screenshot({ path: `${outDir}/ux01-switcher.png`, clip: { x: 0, y: 0, width: 520, height: 420 } })
const me = await api(t, 'GET', '/me')
ok('ADV-03 T01 为系统管理教师', me.body.user.is_admin === true)

// ---------------- 教师 T02（协作教师，模型只读）
const t2 = await session(browser, T2)
await t2.goto(demo.base + '/teach/settings/models'); await settle(t2)
ok('ADV-03 协作教师不能登记模型', await t2.getByRole('button', { name: /登记模型/ }).isDisabled())
ok('ADV-03 协作教师看不到测试连接', await t2.getByRole('button', { name: '测试连接' }).count() === 0)
ok('ADV-03 只读提示', (await t2.getByRole('button', { name: /登记模型/ }).getAttribute('title')) === '由管理员登记')
const patch = await api(t2, 'PATCH', '/models/1', { base_url: 'http://127.0.0.1:9/v1' })
ok('ADV-03 协作教师改模型被拒', patch.status === 403)
await t2.screenshot({ path: `${outDir}/adv03-readonly.png` })

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
process.exit(Object.values(checks).every((v) => v === 'ok') && !errors.length ? 0 : 1)
