// 第 18 轮（TC-258）：R18-01 课程讲义列表跟手拖动。示例讲义也能拖到前面；拖动中其余各行让位；松手后顺序保存，学生学习进度跟着变；
// Esc 取消回到原位。会启用示例讲义、改讲义顺序，用演示库跑（服务端要开示例讲义：BAT_SAMPLE_LECTURES=1）：
// BASE=http://127.0.0.1:8765 T=T01:<邀请码> S=S001:<邀请码> node tests/e2e/order-round18.mjs [截图目录]
import { createRequire } from 'node:module'
import { mkdirSync } from 'node:fs'
const { chromium } = createRequire(import.meta.url)('playwright')
const B = process.env.BASE || 'http://127.0.0.1:8765', API = B + '/api/v1'
const H = { 'X-Requested-With': 'fetch' }
const [TN, TC] = (process.env.T || '').split(':'), [SN, SC] = (process.env.S || '').split(':')
const out = process.argv[2] || 'screenshots/round18'
mkdirSync(out, { recursive: true })
const errors = []
const check = (ok, msg) => { if (!ok) errors.push(msg) }
const browser = await chromium.launch()
async function ctxFor(name, code) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  const r = await ctx.request.post(API + '/auth/login', { headers: H, data: { login_name: name, invite_code: code } })
  if (!r.ok()) throw new Error('login ' + name)
  return ctx
}
const t = await ctxFor(TN, TC), st = await ctxFor(SN, SC)
const cid = (await (await st.request.get(API + '/me', { headers: H })).json()).courses[0].id
await t.request.put(API + `/courses/${cid}/scope`, { headers: H, data: { all: true } })
await t.request.post(API + `/courses/${cid}/lectures/sample`, { headers: H })
let lecs = await (await t.request.get(API + `/courses/${cid}/lectures`, { headers: H })).json()
for (const l of lecs) if (l.status !== 'active') await t.request.patch(API + `/lectures/${l.id}`, { headers: H, data: { status: 'active' } })
// 起点：示例讲义在最后（用户截图的情形）
const smp = lecs.find((l) => l.is_sample)
check(!!smp, '没有示例讲义')
await t.request.put(API + `/courses/${cid}/lectures/order`, { headers: H, data: { ids: [...lecs.filter((l) => !l.is_sample).map((l) => l.id), smp.id] } })
const listTitles = async () => (await (await t.request.get(API + `/courses/${cid}/lectures`, { headers: H })).json()).map((l) => l.title)
const progressTitles = async () => (await (await st.request.get(API + '/progress', { headers: H, params: { course: cid } })).json()).lectures.map((l) => l.title)
const before = await listTitles()
const n = before.length

const tp = await t.newPage()
await tp.goto(B + `/teach/courses/${cid}`)
const rows = tp.locator('[data-test=lecture-row]')
await rows.nth(n - 1).waitFor({ timeout: 10000 })
await tp.waitForTimeout(900)
async function grab(i) {
  await rows.nth(i).hover()
  const g = await rows.nth(i).locator('[data-test=lecture-grip]').boundingBox()
  const x = g.x + g.width / 2, y = g.y + g.height / 2
  await tp.mouse.move(x, y)
  await tp.mouse.down()
  return { x, y }
}
const shift = (i) => rows.nth(i).evaluate((e) => new DOMMatrix(getComputedStyle(e).transform).m42)

// 1. 把最后一行（示例讲义）拖到最前：拖动中第一行往下让位，被拖的一行跟着指针
const h0 = (await rows.nth(0).boundingBox()).height
let p = await grab(n - 1)
const top0 = (await rows.nth(0).boundingBox()).y
const dist = (await rows.nth(n - 1).boundingBox()).y - top0
await tp.mouse.move(p.x, p.y - dist / 2, { steps: 8 })
await tp.waitForTimeout(80)
await tp.mouse.move(p.x, p.y - dist + 4, { steps: 8 })
await tp.waitForTimeout(400)
const firstShift = await shift(0), dragged = await shift(n - 1)
check(firstShift > h0 * 0.6, `拖动中第一行没有让位：${firstShift}`)
check(Math.abs(dragged + dist - 4) < 1.5, `被拖的一行没有跟着指针：${dragged} / ${4 - dist}`)
await tp.screenshot({ path: `${out}/R1-dragging.png` })
await tp.mouse.up()
await tp.waitForTimeout(1200)
const after = await listTitles()
check(after[0] === before[n - 1], `松手后示例讲义没到最前：${before} → ${after}`)
check(after.join() === (await progressTitles()).join(), `学生学习进度顺序不一致：${after} / ${await progressTitles()}`)
const shown = await rows.evaluateAll((els) => els.map((e) => e.querySelector('.title')?.textContent?.trim()))
check(shown.join() === after.join(), `页面显示的顺序与保存的不一致：${shown} / ${after}`)
await tp.screenshot({ path: `${out}/R2-after.png` })

// 2. 刷新后顺序还在
await tp.reload()
await rows.nth(n - 1).waitFor({ timeout: 10000 })
const reloaded = await rows.evaluateAll((els) => els.map((e) => e.querySelector('.title')?.textContent?.trim()))
check(reloaded.join() === after.join(), `刷新后顺序变了：${reloaded}`)

// 3. Esc 取消：拖到一半按 Esc，回到原位，不保存
await tp.waitForTimeout(700)
p = await grab(0)
await tp.mouse.move(p.x, p.y + dist + 6, { steps: 10 })
await tp.waitForTimeout(200)
await tp.keyboard.press('Escape')
await tp.mouse.up()
await tp.waitForTimeout(900)
check((await listTitles()).join() === after.join(), `Esc 后顺序被改了：${await listTitles()}`)
check(Math.abs(await shift(0)) < 1, '取消后第一行没有回到原位')

// 4. 拖回去：第一行拖到最后
p = await grab(0)
await tp.mouse.move(p.x, p.y + dist + 6, { steps: 12 })
await tp.waitForTimeout(300)
await tp.mouse.up()
await tp.waitForTimeout(1200)
check((await listTitles()).join() === before.join(), `拖回最后没成功：${await listTitles()}`)

// 5. 点按把手不算拖动
p = await grab(0)
await tp.mouse.up()
await tp.waitForTimeout(500)
check((await listTitles()).join() === before.join(), '点按把手改了顺序')
check(tp.url().endsWith(`/teach/courses/${cid}`), '点按把手进入了讲义页')
console.log('order', JSON.stringify(after))
console.log(errors.length ? '问题：\n' + errors.join('\n') : '全部通过')
await browser.close()
process.exit(errors.length ? 1 : 0)
