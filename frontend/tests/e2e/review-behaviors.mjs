// 兼容学生的各种行为（变更 C-020）：等待卡片只显示这一轮真正做了的动作；闲聊轮不查讲义、不核对，学习轮照常。
// 用法：node tests/e2e/review-behaviors.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据（模拟模型）。
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium, devices } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const checks = {}
const ok = (name, cond, info = '') => { checks[name] = cond ? 'ok' : `FAIL ${info}` }
const browser = await chromium.launch()
const [S1] = demo.credentials.student

async function session(opts = { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 }) {
  const ctx = await browser.newContext({ ...opts, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${page.url()}: ${e.message}`))
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(S1.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(S1.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}
const settle = async (page, ms = 1200) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
// 发一轮并读回全部推送事件（结束后订阅会补发本轮的全部事件）
const stagesOf = (page, cid, text) => page.evaluate(async ([c, t]) => {
  const h = { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }
  const r = await (await fetch(`/api/v1/conversations/${c}/turns`, { method: 'POST', headers: h, body: JSON.stringify({ text: t }) })).json()
  for (let i = 0; i < 100; i++) {
    const body = await (await fetch(`/api/v1/turns/${r.turn_id}/stream`)).text()
    if (body.includes('event: final') || body.includes('event: error')) {
      return body.split('\n\n').filter((b) => b.includes('event: stage'))
        .map((b) => JSON.parse(b.split('\n').find((l) => l.startsWith('data: ')).slice(6)))
    }
    await new Promise((res) => setTimeout(res, 300))
  }
  return null
}, [cid, text])
const newConv = (page) => page.evaluate(async () => (await (await fetch('/api/v1/conversations', {
  method: 'POST', headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }, body: JSON.stringify({ course_id: 1 }) })).json()).id)

const p = await session()
await settle(p)
const cid = await newConv(p)
const talk = await stagesOf(p, cid, '你好呀，今天好累')
ok('闲聊只写回复', JSON.stringify(talk?.map((x) => x.stage)) === '["drafting"]', JSON.stringify(talk))
const study = await stagesOf(p, cid, '函数的默认参数用列表会怎样？')
const st = study?.map((x) => x.stage) || []
ok('学习轮查讲义并核对', st.includes('retrieving') && st.includes('drafting') && st.includes('checking') && !st.includes('run_code'), JSON.stringify(study))
ok('查讲义附节名', (study?.find((x) => x.stage === 'retrieving')?.sections || []).length > 0, JSON.stringify(study))
ok('没有整理回复', !st.includes('composing'))
const code = await stagesOf(p, cid, '帮我看看 print(1 + 1) 输出什么')
ok('行内代码运行在前', (code || [])[0]?.stage === 'run_code', JSON.stringify(code))

// 等待卡片：用固定的推送事件让卡片停在处理中，看显示的步骤
async function card(page, events, name) {
  await page.route('**/api/v1/turns/*/stream*', (r) => r.fulfill({
    status: 200, contentType: 'text/event-stream',
    body: events.map((e, i) => `id: ${i + 1}\nevent: stage\ndata: ${JSON.stringify(e)}\n\n`).join('') + 'retry: 600000\n\n',
  }))
  await page.goto(demo.base + '/learn'); await settle(page)
  const box = page.getByRole('textbox', { name: '消息' })
  await box.fill(name === 'talk' ? '你好' : '默认参数为什么会累积？')
  await box.press('Enter')
  await page.locator('.think').waitFor()
  await page.waitForTimeout(900)
  const items = await page.locator('.think .lbl').allInnerTexts()
  await page.locator('.think').screenshot({ path: `${outDir}/card-${name}.png` })
  await page.unroute('**/api/v1/turns/*/stream*')
  return items
}
const p2 = await session()
ok('卡片：闲聊只有写回复', JSON.stringify(await card(p2, [{ stage: 'drafting' }], 'talk')) === '["写回复"]')
const items = await card(p2, [{ stage: 'retrieving', sections: ['默认参数', '关键字参数'] }, { stage: 'drafting' }, { stage: 'checking' }, { stage: 'rewriting', attempt: 1 }], 'study')
ok('卡片：学习轮按顺序', JSON.stringify(items) === JSON.stringify(['查阅讲义：默认参数、关键字参数', '写回复', '核对讲解', '修改回复']), JSON.stringify(items))
await p2.context().close()

// 手机宽度
const ph = await session({ ...devices['iPhone 13'], locale: 'zh-CN' })
const pi = await card(ph, [{ stage: 'run_code' }, { stage: 'retrieving', sections: ['默认参数'] }, { stage: 'drafting' }], 'phone')
ok('手机：卡片步骤', JSON.stringify(pi) === JSON.stringify(['运行你的代码', '查阅讲义：默认参数', '写回复']), JSON.stringify(pi))
await ph.context().close()

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
