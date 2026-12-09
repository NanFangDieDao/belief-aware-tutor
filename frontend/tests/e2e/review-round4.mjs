// 对抗式审查第 4 轮（使用者视角）界面问题的复核：U4-01 新课程设置与学生空状态、U4-02 示例讲义按需启用、
// U4-03 核对后统计更新、U4-05 作答不覆盖自己的代码与草稿、U4-06 附代码只附一次、U4-07 语法错误的判题结果、
// U4-10 首轮不说“之前的说法”、U4-11 课程名与邀请对象、U4-13 内部术语、U4-14 进度页每节可开始。
// 用法：node tests/e2e/review-round4.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据（会新建课程与账号）。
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
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${page.url()}: ${e.message}`))
  page.on('console', (m) => {
    if (m.type() === 'error' && !/40[1349]|42[29]|409/.test(m.text())) errors.push(`${page.url()}: ${m.text()}`)
  })
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}
const settle = async (page, ms = 1200) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
const api = (page, method, path, body) => page.evaluate(async ([m, p, b]) => {
  const r = await fetch('/api/v1' + p, { method: m, headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  return { status: r.status, body: await r.json().catch(() => null) }
}, [method, path, body])
const editorText = async (page) => (await page.locator('.cp .monaco-editor .view-lines').first().innerText()).replace(/ /g, ' ')
async function typeCode(page, code) {
  await page.locator('.cp .monaco-editor .view-lines').first().click()
  await page.keyboard.press('Control+A')
  await page.keyboard.press('Delete')
  await page.keyboard.type(code)
}

const browser = await chromium.launch()
const tag = Date.now().toString(36).slice(-4)      // 课程名与批次名每次运行都不同，可重复运行
const [T1] = demo.credentials.teacher
const [S1] = demo.credentials.student

// ---------------- 教师：课程名、新建课程（U4-01、U4-02、U4-11）
const t = await session(browser, T1)
await t.goto(demo.base + '/teach/settings'); await settle(t)
const cname = (await api(t, 'GET', '/me')).body.courses[0].name
ok('U4-11 课程页显示课程名', (await t.locator('h1').innerText()).includes(cname))
await t.getByRole('button', { name: '改名' }).click()
await t.locator('form').filter({ hasText: '课程名' }).first().locator('input').fill(cname + '（改）')
await t.getByRole('button', { name: '保存', exact: true }).click()
await settle(t, 600)
ok('U4-11 改名', (await t.locator('h1').innerText()).includes(cname + '（改）'))
await api(t, 'PATCH', '/courses/1', { name: cname })
await t.reload(); await settle(t)

await t.getByRole('button', { name: '新建课程…' }).click()
ok('U4-01 新建时可沿用设置', await t.getByText(/沿用《.*》的设置/).count() > 0)
ok('U4-02 示例讲义默认不启用', !(await t.getByRole('switch', { name: /启用示例讲义/ }).isChecked()))
await t.screenshot({ path: `${outDir}/u4-01-new-course-form.png` })
await t.getByPlaceholder('如：数据结构（2027 春）').fill(`第四轮·沿用设置${tag}`)
await t.getByRole('button', { name: '新建', exact: true }).click()
await settle(t)
ok('U4-01 沿用后已配置', (await t.locator('h1').innerText()).includes(`第四轮·沿用设置${tag}`) && await t.getByText('还没有保存设置').count() === 0)
await t.goto(demo.base + '/teach/lectures'); await settle(t)
ok('U4-02 新课程没有示例讲义', await t.getByText('示例讲义：').count() === 0 && await t.getByRole('button', { name: '使用示例讲义' }).count() === 1)
await t.getByRole('button', { name: '使用示例讲义' }).click()
await settle(t, 2500)
ok('U4-02 按需启用', await t.locator('.tag', { hasText: '示例' }).count() === 1 && await t.getByRole('button', { name: '使用示例讲义' }).count() === 0)
await t.screenshot({ path: `${outDir}/u4-02-sample-enabled.png` })

// 不沿用设置：课程页、学情页、邀请页提醒，生成学生邀请码前确认
await t.goto(demo.base + '/teach/settings'); await settle(t)
await t.getByRole('button', { name: '新建课程…' }).click()
await t.getByRole('switch', { name: /沿用《/ }).uncheck()
await t.getByPlaceholder('如：数据结构（2027 春）').fill(`第四轮·未配置${tag}`)
await t.getByRole('button', { name: '新建', exact: true }).click()
await settle(t)
ok('U4-01 课程页提醒未保存', await t.getByText('保存设置后学生才能使用', { exact: true }).count() === 1)
await t.screenshot({ path: `${outDir}/u4-01-course-not-ready.png` })
await t.goto(demo.base + '/teach'); await settle(t)
ok('U4-01 学情页提醒', await t.getByText(new RegExp(`《第四轮·未配置${tag}》还没有保存设置`)).count() === 1)
await t.goto(demo.base + '/teach/settings/people'); await settle(t)
ok('U4-11 邀请页写课程名', await t.getByRole('heading', { name: `为《第四轮·未配置${tag}》生成一批账号` }).count() === 1)
ok('U4-01 邀请页提醒', await t.getByText(new RegExp(`《第四轮·未配置${tag}》还没有保存设置`)).count() === 1)
await t.getByPlaceholder('2026-spring-a').fill(`r4-wait-${tag}`)
await t.getByRole('button', { name: '生成', exact: true }).click()
await t.waitForTimeout(500)
ok('U4-01 生成前确认', await t.getByText('仍要生成学生邀请码？').count() === 1)
await t.screenshot({ path: `${outDir}/u4-01-invite-confirm.png` })
await t.getByRole('button', { name: '取消' }).click()
const newCid = (await api(t, 'GET', '/me')).body.courses.find((c) => c.name === `第四轮·未配置${tag}`).id
const inv = await api(t, 'POST', `/courses/${newCid}/invites`, { role: 'student', count: 1, batch: `r4-new-${tag}`, expires_at: null })

// 学生进入未配置的课程：正式的空状态，输入框不可用
const sNew = await session(browser, { login_name: inv.body.items[0].login_name, invite_code: inv.body.items[0].invite_code })
await settle(sNew)
ok('U4-01 学生空状态', await sNew.getByText('课程还没开放').count() > 0)
ok('U4-01 输入框不可用', await sNew.getByRole('textbox', { name: '消息' }).isDisabled())
ok('U4-01 不弹配置错误', await sNew.getByText('课程尚未配置导师模型').count() === 0)
await sNew.screenshot({ path: `${outDir}/u4-01-student-not-ready.png` })

// ---------------- 教师：核对后统计更新（U4-03）、内部术语（U4-13）
await api(t, 'GET', '/me')
await t.evaluate(() => localStorage.setItem('bat.course', '1'))
await t.goto(demo.base + '/teach/lectures/' + demo.lecture_id); await settle(t)
const tileNum = async (label) => Number((await t.locator('.tiles > *').filter({ hasText: label }).first().innerText()).match(/\d+/)?.[0])
const pendBefore = await tileNum('待确认')
await t.getByRole('tab', { name: /待确认/ }).click()
await t.locator('.tp').first().waitFor({ timeout: 10000 })
await settle(t)
ok('U4-13 没有条目编号', !/\b[A-Z]{1,3}\d*\.\d+\b/.test(await t.locator('.tp').first().innerText()))
ok('U4-13 验证代码说明', await t.getByText('HOLDS=True 或 HOLDS=False').count() === 0)
await t.getByRole('button', { name: '确认', exact: true }).first().click()
await settle(t, 1500)
const pendAfter = await tileNum('待确认')
ok('U4-03 待确认数减少', pendAfter === pendBefore - 1, `${pendBefore} -> ${pendAfter}`)
await t.screenshot({ path: `${outDir}/u4-03-counts.png` })
await t.goto(demo.base + '/teach/conversations/1'); await settle(t)
const procBtn = t.getByRole('button', { name: /详细过程/ }).first()
if (await procBtn.count()) { await procBtn.click(); await settle(t) }
ok('U4-13 没有检索分数', !/关键词\s*\d\.\d\d/.test(await t.locator('body').innerText()))

// ---------------- 学生：首轮更正（U4-10）、进度页入口（U4-14）、作答与草稿（U4-05、U4-07）、附代码（U4-06）
const s = await session(browser, S1)
await s.goto(demo.base + '/learn/c/1'); await settle(s)
const firstReply = await s.locator('.msg.tutor .bubble.paper').first().innerText()
ok('U4-10 首轮不说之前的说法', !firstReply.includes('之前的说法不准确'))

await s.goto(demo.base + '/learn/progress'); await settle(s)
const rows = await s.locator('li.sec').count()
const entries = await s.locator('li.sec').filter({ has: s.getByRole('button', { name: /从这里开始|再学一遍|去练习/ }) }).count()
ok('U4-14 每节都有入口', rows > 0 && rows === entries, `${entries}/${rows}`)
await s.screenshot({ path: `${outDir}/u4-14-progress.png` })
// 手机宽度：章节名不被入口按钮与状态标签挤成多行（复测小问题 2）
await s.setViewportSize({ width: 390, height: 844 })
await s.waitForTimeout(400)
const tall = await s.locator('li.sec .sec-t').evaluateAll((els) => els.filter((e) => e.getBoundingClientRect().height > 2.5 * parseFloat(getComputedStyle(e).lineHeight)).length)
ok('U4-14 手机宽度章节名不被挤', tall === 0, `${tall} 行过高`)
await s.screenshot({ path: `${outDir}/u4-14-progress-phone.png` })
await s.setViewportSize({ width: 1440, height: 900 })

const list = (await api(s, 'GET', '/conversations?course=1&size=100')).body.items
let exConv = null
for (const c of list) {
  const v = (await api(s, 'GET', `/conversations/${c.id}`)).body
  if (v.turns.some((x) => x.exercise && x.exercise.status === 'ready')) { exConv = c.id; break }
}
if (!exConv) errors.push('没有找到带练习的对话')
await s.goto(demo.base + `/learn/c/${exConv}`); await settle(s)
await s.getByRole('button', { name: '代码', exact: true }).click()
await s.locator('.cp .monaco-editor').waitFor({ timeout: 20000 })
await typeCode(s, 'my_code = 42')
await s.locator('.ex button').last().click()
await s.waitForTimeout(600)
ok('U4-05 作答载入起始代码', !(await editorText(s)).includes('my_code = 42'))
await typeCode(s, 'def f(:\n')
await s.getByRole('button', { name: '提交', exact: true }).click()
await s.locator('.res').waitFor({ timeout: 15000 })
await s.waitForTimeout(500)
ok('U4-07 显示代码没能运行', await s.locator('.res-head').getByText('代码没能运行').count() === 1)
ok('U4-07 不列测试提示', await s.locator('.res .failed').count() === 0)
const errLine = await s.locator('.res .err').innerText()
ok('U4-07 指出行号', /^第 \d+ 行/.test(errLine), errLine)
ok('U4-07 标题与正文不重复', !errLine.includes('代码没能运行'), errLine)
await s.screenshot({ path: `${outDir}/u4-07-not-run.png` })
await s.locator('.think, .msg.tutor').last().waitFor()
await settle(s, 5000)
await s.getByRole('button', { name: '结束作答' }).click()
await s.waitForTimeout(500)
ok('U4-05 结束作答还原自己的代码', (await editorText(s)).includes('my_code = 42'))
await s.waitForTimeout(800)
await s.reload(); await settle(s)
await s.getByRole('button', { name: '代码', exact: true }).click()
await s.locator('.cp .monaco-editor').waitFor({ timeout: 20000 })
ok('U4-05 刷新后恢复草稿', (await editorText(s)).includes('my_code = 42'))

const sw = s.getByRole('switch', { name: '附上代码' })
ok('U4-06 有代码时默认附上', await sw.isChecked())
await s.getByRole('textbox', { name: '消息' }).fill('这段代码对吗？')
await s.getByRole('textbox', { name: '消息' }).press('Enter')
await s.waitForTimeout(800)
ok('U4-06 附带发送后自动关闭', !(await sw.isChecked()))
await settle(s, 6000)
await typeCode(s, 'my_code = 43')
await s.waitForTimeout(300)
ok('U4-06 改了代码后重新默认附上', await sw.isChecked())
await s.screenshot({ path: `${outDir}/u4-06-attach.png` })

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
if (errors.length || Object.values(checks).some((v) => v !== 'ok')) process.exit(1)
