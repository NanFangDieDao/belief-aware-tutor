import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync('/tmp/bat-demo/demo.json', 'utf-8'))
const OUT = '/tmp/adv/shots'
const log = []
const note = (k, v) => { log.push([k, v]); console.log(k, JSON.stringify(v)) }
const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN' })
const page = await ctx.newPage()
const errs = []
page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()) })
page.on('pageerror', (e) => errs.push('pageerror ' + e.message))
const s2 = demo.credentials.student[1]
// 1 登录：小写账号 + 小写无横线邀请码
await page.goto(demo.base + '/login')
await page.getByPlaceholder('如 S017').fill(s2.login_name.toLowerCase())
await page.getByPlaceholder('XXXX-XXXX').fill(s2.invite_code.replace('-', '').toLowerCase())
await page.getByRole('button', { name: '进入' }).click()
await page.waitForTimeout(2500)
note('login_lowercase_url', page.url())
await page.screenshot({ path: `${OUT}/s01-after-login.png` })
// 2 回车发送
await page.waitForURL((u) => u.pathname.startsWith('/learn/c/'), { timeout: 10000 }).catch(() => {})
const box = page.getByRole('textbox', { name: '消息' })
await box.fill('列表和元组有什么区别？')
await box.press('Enter')
await page.waitForTimeout(800)
note('enter_sends', await page.locator('.think').count() > 0 || await page.locator('.msg.student').count() > 0)
note('box_after_enter', await box.inputValue())
await page.keyboard.press('Control+Enter')
await page.waitForTimeout(500)
await page.screenshot({ path: `${OUT}/s02-sending.png` })
// 3 处理中刷新页面
await page.reload()
await page.waitForTimeout(1500)
await page.screenshot({ path: `${OUT}/s03-reload-midturn.png` })
await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => note('think_stuck_after_reload', true))
await page.waitForTimeout(1000)
note('tutor_msgs_after_reload', await page.locator('.msg.tutor').count())
await page.screenshot({ path: `${OUT}/s04-reply.png`, fullPage: false })
// 4 很长的消息
await box.fill('a'.repeat(4100))
note('maxlength_value_len', (await box.inputValue()).length)
await box.fill('')
// 5 代码面板：死循环 / 输出巨量
await page.getByRole('button', { name: '代码' }).click()
await page.locator('.cp .monaco-editor').waitFor({ timeout: 15000 })
await page.locator('.cp .monaco-editor').click()
await page.keyboard.press('Control+A')
await page.keyboard.type('while True:\n    pass\n')
const runBtn = page.locator('.cp').getByRole('button', { name: /运行/ }).first()
note('run_btn', await runBtn.count())
if (await runBtn.count()) { await runBtn.click(); await page.waitForTimeout(7000) }
await page.screenshot({ path: `${OUT}/s05-infinite-loop.png` })
await page.locator('.cp .monaco-editor').click()
await page.keyboard.press('Control+A')
await page.keyboard.type("print('x' * 100000)\n")
if (await runBtn.count()) { await runBtn.click(); await page.waitForTimeout(3000) }
await page.screenshot({ path: `${OUT}/s06-big-output.png` })
// 6 中文输入法回车（模拟 composition）——略；7 出练习按钮
const exBtn = page.getByRole('button', { name: /练习/ })
note('exercise_buttons', await exBtn.allInnerTexts())
// 8 窄屏
await page.setViewportSize({ width: 390, height: 844 })
await page.waitForTimeout(800)
await page.screenshot({ path: `${OUT}/s07-phone.png` })
// 9 进度页
await page.setViewportSize({ width: 1440, height: 900 })
await page.goto(demo.base + '/learn/progress')
await page.waitForTimeout(2000)
await page.screenshot({ path: `${OUT}/s08-progress.png` })
// 10 访问不存在的对话 / 他人对话
await page.goto(demo.base + '/learn/c/999999')
await page.waitForTimeout(2000)
note('nonexist_conv_url', page.url())
await page.screenshot({ path: `${OUT}/s09-nonexist.png` })
await page.goto(demo.base + '/learn/c/1')
await page.waitForTimeout(2000)
note('others_conv_url', page.url())
await page.screenshot({ path: `${OUT}/s10-others.png` })
// 11 退出后后退
const menu = page.getByRole('button', { name: /S00|账号|菜单/ }).first()
note('errors', errs.slice(0, 10))
await browser.close()
