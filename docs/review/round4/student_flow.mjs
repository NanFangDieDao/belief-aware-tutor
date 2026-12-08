// 第 4 轮：学生角色完整流程（桌面），逐步截图并记录观察
import { createRequire } from 'node:module'
import { readFileSync, mkdirSync } from 'node:fs'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync(process.env.DEMO || '/tmp/bat-demo5/demo.json', 'utf-8'))
const OUT = process.env.OUT || '/tmp/adv/r4/student'
mkdirSync(OUT, { recursive: true })
const NAME = process.env.SNAME || 'S002'
const CODE = process.env.SCODE || Object.values(demo.credentials).flat().find((x) => x.login_name === NAME).invite_code
const notes = {}
const note = (k, v) => { notes[k] = v; console.log(k, JSON.stringify(v)) }
let n = 0
const shot = async (page, tag) => page.screenshot({ path: `${OUT}/${String(++n).padStart(2, '0')}-${tag}.png` })

const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
const page = await ctx.newPage()
const errs = []
page.on('pageerror', (e) => errs.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) errs.push(m.text()) })

// 1 登录：先输错一次
await page.goto(demo.base + '/login'); await page.waitForTimeout(800)
await page.getByLabel(/账号/).fill(NAME)
await page.getByLabel(/邀请码/).fill('AAAA-BBBB')
await page.keyboard.press('Enter'); await page.waitForTimeout(1500)
await shot(page, 'login-wrong')
note('login_wrong_text', await page.locator('[role=alert], .err, .error').allInnerTexts().catch(() => []))
await page.getByLabel(/邀请码/).fill(CODE.toLowerCase().replace('-', ''))
await page.keyboard.press('Enter'); await page.waitForTimeout(2500)
note('login_lowercase_nodash_url', page.url())
if (!page.url().includes('/learn')) {
  await page.getByLabel(/邀请码/).fill(CODE); await page.keyboard.press('Enter'); await page.waitForTimeout(2500)
}
await shot(page, 'landing')
const convsBefore = await page.locator('aside a, nav a').count()

// 2 反复进入 /learn 是否堆积空对话
for (let i = 0; i < 3; i++) { await page.goto(demo.base + '/learn'); await page.waitForTimeout(1200) }
await page.goto(demo.base + '/learn/progress'); await page.waitForTimeout(1200)
await page.goto(demo.base + '/learn'); await page.waitForTimeout(1500)
note('sidebar_new_conv_entries', await page.getByText('新对话', { exact: true }).count())
await shot(page, 'after-revisits')

// 3 点开场建议
const sugg = page.getByRole('group', { name: '开场建议' }).locator('button, a').first()
note('suggestion_count', await page.getByRole('group', { name: '开场建议' }).locator('button, a').count().catch(() => -1))
const sugText = await sugg.innerText().catch(() => '')
note('suggestion_first', sugText)
const t0 = Date.now()
await sugg.click().catch((e) => note('suggestion_click_err', e.message))
await page.waitForTimeout(1200); await shot(page, 'thinking')
note('thinking_text', await page.locator('.think').allInnerTexts().catch(() => []))
await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck', true))
note('first_reply_ms', Date.now() - t0)
await page.waitForTimeout(800); await shot(page, 'first-reply')
note('url_after_first', page.url())

// 4 点讲义出处
const cite = page.locator('sup button, .cite, button.cite, [aria-label^="出处"], [aria-label*="讲义片段"]').first()
note('cite_count', await page.locator('sup button, .cite, button.cite').count())
if (await cite.count()) { await cite.click(); await page.waitForTimeout(1000); await shot(page, 'cite-open'); note('cite_popover', (await page.locator('[role=dialog], .popover, .cite-pop').allInnerTexts()).slice(0, 2)); await page.keyboard.press('Escape') }

// 5 提问（自由提问 + 讲义未覆盖）
const box = page.getByRole('textbox', { name: '消息' })
await box.fill('Python 里的装饰器是什么？怎么写一个计时装饰器？')
await box.press('Enter')
await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck2', true))
await page.waitForTimeout(800); await shot(page, 'uncovered')

// 6 打开代码面板，写代码运行，附代码发送
await page.getByRole('button', { name: '代码' }).click()
await page.locator('.cp .monaco-editor').waitFor({ timeout: 20000 })
await page.locator('.cp .monaco-editor').click()
await page.keyboard.press('Control+A')
await page.keyboard.type('def add(x, items=[]):\n    items.append(x)\n    return items\n\nprint(add(1))\nprint(add(2))\n')
await page.keyboard.press('Control+Enter'); await page.waitForTimeout(3000)
await shot(page, 'code-run')
note('run_result', await page.locator('.cp .res, .cp pre').allInnerTexts().catch(() => []))
note('attach_switch_checked', await page.getByRole('switch').isChecked().catch(() => null))
await box.fill('为什么第二次输出是 [1, 2]？')
await box.press('Enter')
await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck3', true))
await page.waitForTimeout(800); await shot(page, 'code-attached-reply')

// 7 要练习
await box.fill('给我出一道练习')
await box.press('Enter')
await page.locator('.think').waitFor({ state: 'detached', timeout: 120000 }).catch(() => note('think_stuck4', true))
await page.waitForTimeout(1000); await shot(page, 'exercise-card')
const exCard = page.locator('article.ex')
note('exercise_cards', await exCard.count())
if (await exCard.count()) {
  await exCard.last().getByRole('button').click(); await page.waitForTimeout(1500)
  await shot(page, 'exercise-start')
  // 先交错误答案
  await page.locator('.cp .monaco-editor').click(); await page.keyboard.press('Control+A')
  await page.keyboard.type('def add(x, items=[]):\n    items.append(x)\n    return items\n')
  await page.locator('.cp').getByRole('button', { name: '提交' }).click()
  await page.waitForTimeout(2500); await shot(page, 'submit-wrong')
  await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck5', true))
  await page.waitForTimeout(800); await shot(page, 'submit-wrong-comment')
  // 再交正确答案
  await page.locator('.cp .monaco-editor').click(); await page.keyboard.press('Control+A')
  await page.keyboard.type('def add(x, items=None):\nif items is None:\nitems = []\nitems.append(x)\nreturn items\n')
  await page.waitForTimeout(300); await shot(page, 'typed-right-autoindent')
  note('editor_text_after_type', await page.locator('.cp .monaco-editor .view-lines').innerText())
  await page.locator('.cp').getByRole('button', { name: '提交' }).click()
  await page.waitForTimeout(2500)
  await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck6', true))
  await page.waitForTimeout(800); await shot(page, 'submit-right')
  note('card_score', await exCard.last().innerText())
}

// 8 评价回复
const up = page.getByRole('button', { name: '有帮助' }).last()
if (await up.count()) { await up.click(); await page.waitForTimeout(600); note('rated_pressed', await up.getAttribute('aria-pressed')) }

// 9 重命名与归档
await page.keyboard.press('Escape')
const more = page.locator('[aria-label$="：更多操作"]').first()
if (await more.count()) {
  await more.click({ force: true }); await page.waitForTimeout(600); await shot(page, 'conv-menu')
}

// 10 学习进度
await page.goto(demo.base + '/learn/progress'); await page.waitForTimeout(2000)
await shot(page, 'progress')
note('errors', errs)
console.log(JSON.stringify(notes, null, 1))
await browser.close()
