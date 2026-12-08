import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const httpx = null
const demo = JSON.parse(readFileSync('/tmp/bat-demo2/demo.json', 'utf-8'))
const OUT = '/tmp/adv/shots2'
const note = (k, v) => console.log(k, JSON.stringify(v))
const browser = await chromium.launch()
async function login(cred, w = 1440, h = 900) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => note('pageerror', e.message))
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  await page.waitForTimeout(1500)
  return page
}
// 学生 S001
{
  const page = await login(demo.credentials.student[0])
  await page.goto(demo.base + '/learn/c/1'); await page.waitForTimeout(2500)
  await page.locator('.rich').last().scrollIntoViewIfNeeded()
  await page.screenshot({ path: `${OUT}/markdown.png` })
  note('alert_dialog', await page.evaluate(() => typeof window.__x))
  // 新对话：Shift+Enter 换行，Enter 发送，组字中 Enter 不发送
  await page.goto(demo.base + '/learn'); await page.waitForTimeout(2000)
  const box = page.getByRole('textbox', { name: '消息' })
  await box.fill('第一行')
  await box.press('Shift+Enter')
  await box.type('第二行')
  note('shift_enter_value', await box.inputValue())
  // 模拟输入法组字中的回车
  const sentBefore = await page.locator('.msg.student').count()
  await box.evaluate((el) => {
    el.dispatchEvent(new CompositionEvent('compositionstart'))
    el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true, keyCode: 229, bubbles: true }))
  })
  await page.waitForTimeout(800)
  note('ime_enter_sent', (await page.locator('.msg.student').count()) > sentBefore)
  await box.evaluate((el) => el.dispatchEvent(new CompositionEvent('compositionend')))
  await box.press('Enter')
  await page.waitForTimeout(800)
  note('enter_sent', (await page.locator('.msg.student').count()) > sentBefore)
  await page.screenshot({ path: `${OUT}/enter-send.png` })
  await page.locator('.think').waitFor({ state: 'detached', timeout: 60000 }).catch(() => note('think_stuck', true))
  // 截断提示
  await page.getByRole('button', { name: '代码' }).click()
  await page.locator('.cp .monaco-editor').waitFor({ timeout: 15000 })
  await page.locator('.cp .monaco-editor').click()
  await page.keyboard.press('Control+A')
  await page.keyboard.type("print('x' * 100000)\n")
  await page.locator('.cp').getByRole('button', { name: /运行/ }).first().click()
  await page.waitForTimeout(3000)
  await page.screenshot({ path: `${OUT}/truncated.png` })
  note('truncated_note', await page.getByText('只显示最后').count())
  // 无效对话
  await page.goto(demo.base + '/learn/c/999999'); await page.waitForTimeout(2500)
  note('invalid_conv_url', page.url())
  await page.screenshot({ path: `${OUT}/invalid-conv.png` })
  // 连续快速发送触发限流（关掉代码面板后连发）
  for (let i = 0; i < 14; i++) {
    await page.goto(demo.base + '/learn'); await page.waitForTimeout(700)
    const b = page.getByRole('textbox', { name: '消息' })
    await b.fill(`快速第 ${i} 条`); await b.press('Enter'); await page.waitForTimeout(400)
    if (await page.getByText(/秒后/).count()) { note('ratelimit_at', i); break }
  }
  await page.screenshot({ path: `${OUT}/ratelimit.png` })
  await page.context().close()
}
// 教师 T02（非系统管理）模型页只读；T01 两门课的切换器
{
  const page = await login(demo.credentials.teacher[1])
  await page.goto(demo.base + '/teach/settings/models'); await page.waitForTimeout(2000)
  await page.screenshot({ path: `${OUT}/models-readonly.png` })
  note('t02_add_model_btn', await page.getByRole('button', { name: /登记|添加|新增/ }).count())
  await page.context().close()
}
{
  const page = await login(demo.credentials.teacher[0])
  await page.evaluate(async () => fetch('/api/v1/courses', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' }, body: JSON.stringify({ name: '数据结构（第二门课）' }) }))
  await page.reload(); await page.waitForTimeout(2500)
  await page.screenshot({ path: `${OUT}/switcher.png`, clip: { x: 0, y: 0, width: 320, height: 360 } })
  await page.context().close()
}
await browser.close()
