// 第 17 轮复看（TC-254、TC-255、TC-256）：R17-01 课程讲义列表拖动调整先后，学生学习进度跟着变；R17-02 停用讲义后页首条目只算在用的；
// R17-03 标题自带编号时不再显示序号圈。会导入一份讲义、改讲义状态，用演示库跑：
// BASE=http://127.0.0.1:8765 T=T01:<邀请码> S=S001:<邀请码> node tests/e2e/order-round17.mjs [截图目录]
import { createRequire } from 'node:module'
import { mkdirSync } from 'node:fs'
const { chromium } = createRequire(import.meta.url)('playwright')
const B = process.env.BASE || 'http://127.0.0.1:8765', API = B + '/api/v1'
const H = { 'X-Requested-With': 'fetch' }
const [TN, TC] = (process.env.T || '').split(':'), [SN, SC] = (process.env.S || '').split(':')
const out = process.argv[2] || 'screenshots/round17'
mkdirSync(out, { recursive: true })
const errors = []
const check = (ok, msg) => { if (!ok) errors.push(msg) }
const browser = await chromium.launch()
async function ctxFor(name, code) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const r = await ctx.request.post(API + '/auth/login', { headers: H, data: { login_name: name, invite_code: code } })
  if (!r.ok()) throw new Error('login ' + name)
  return ctx
}
const t = await ctxFor(TN, TC), st = await ctxFor(SN, SC)
const me = await (await st.request.get(API + '/me', { headers: H })).json()
const cid = me.courses[0].id
await t.request.put(API + `/courses/${cid}/scope`, { headers: H, data: { all: true } })
let lecs = await (await t.request.get(API + `/courses/${cid}/lectures`, { headers: H })).json()
if (lecs.length < 2) {
  const md = '# 字典\n\n## 1 字典的键\n\n字典的键必须是可哈希的对象，列表不能作为键。\n\n## 2 遍历字典\n\n用 items() 同时取出键和值。\n'
  const r = await t.request.post(API + `/courses/${cid}/lectures`, { headers: H, multipart: { file: { name: '字典.md', mimeType: 'text/markdown', buffer: Buffer.from(md) }, title: '第 5 章 字典' } })
  const vid = (await r.json()).version_id
  for (let i = 0; i < 120; i++) {
    const v = await (await t.request.get(API + `/lecture-versions/${vid}`, { headers: H })).json()
    if (['ready', 'failed', 'cancelled'].includes(v.status)) { check(v.status === 'ready', '导入第二份讲义没成功：' + v.status); break }
    await new Promise((x) => setTimeout(x, 500))
  }
  lecs = await (await t.request.get(API + `/courses/${cid}/lectures`, { headers: H })).json()
}
const progressTitles = async () => (await (await st.request.get(API + '/progress', { headers: H, params: { course: cid } })).json()).lectures.map((l) => l.title)
const listTitles = async () => (await (await t.request.get(API + `/courses/${cid}/lectures`, { headers: H })).json()).map((l) => l.title)
const before = await listTitles()
check(before.join() === (await progressTitles()).join(), `教师与学生顺序不一致：${before} / ${await progressTitles()}`)

const tp = await t.newPage()
await tp.goto(B + `/teach/courses/${cid}`)
const rows = tp.locator('[data-test=lecture-row]')
await rows.nth(1).waitFor({ timeout: 10000 })
// 拖动：把第二行的把手拖到第一行上
await rows.nth(1).hover()
await tp.screenshot({ path: `${out}/O1-lectures-hover.png` })
await rows.nth(1).locator('[data-test=lecture-grip]').dragTo(rows.nth(0))
await tp.waitForTimeout(1200)
const after = await listTitles()
check(after[0] === before[1] && after[1] === before[0], `拖动后顺序没变：${before} → ${after}`)
check(after.join() === (await progressTitles()).join(), `拖动后学生顺序不一致：${after} / ${await progressTitles()}`)
await tp.screenshot({ path: `${out}/O2-lectures-reordered.png` })
// 键盘：聚焦第一行把手按下方向键，换回来
await rows.nth(0).locator('[data-test=lecture-grip]').focus()
await tp.keyboard.press('ArrowDown')
await tp.waitForTimeout(1200)
check((await listTitles()).join() === before.join(), `方向键没有换回原来的顺序：${await listTitles()}`)

// R17-02：停用一份后，页首“已生效条目”的说明写“1 份在用 · 1 份已停用”，数字与右侧一致
await rows.nth(1).locator('[data-test=lecture-use]').click()
await tp.waitForTimeout(1000)
const hint = (await tp.locator('.tile', { hasText: '已生效条目' }).textContent()) || ''
check(/1 份在用 · 1 份已停用/.test(hint), `页首没写在用与停用：${hint}`)
const top = Number(((await tp.locator('.tile', { hasText: '已生效条目' }).getAttribute('aria-label')) || '').split('：')[1])
const side = Number(((await tp.locator('[data-test=course-confirm] .legend li').first().textContent()) || '').match(/\d+/)?.[0])
check(top === side, `页首条目 ${top} 与右侧 ${side} 不一致`)
await tp.screenshot({ path: `${out}/O3-disabled-counts.png` })
await rows.nth(1).locator('[data-test=lecture-use]').click()
await tp.waitForTimeout(800)

// R17-03：学生学习进度与讲义页，标题带编号时没有序号圈
const sp = await st.newPage()
await sp.goto(B + '/learn/progress')
await sp.locator('.sec').first().waitFor({ timeout: 10000 })
const circles = await sp.$$eval('.sec', (els) => els.map((e) => [e.querySelector('.sec-t')?.textContent?.trim(), e.querySelector('.n')?.textContent?.trim()]))
for (const [title, n] of circles) if (/^\s*(第\s*\S+\s*[章节]|\d)/.test(title || '')) check(!n, `“${title}”前面还有序号 ${n}`)
await sp.screenshot({ path: `${out}/O4-progress.png`, fullPage: true })
const lid = lecs.find((l) => /字典/.test(l.title))?.id || lecs[0].id
await tp.goto(B + `/teach/courses/${cid}/lectures/${lid}`)
await tp.locator('[data-test=section-row]').first().waitFor({ timeout: 10000 })
const secN = await tp.$$eval('[data-test=section-row]', (els) => els.map((e) => [e.querySelector('.st-title')?.textContent?.trim(), getComputedStyle(e.querySelector('.n')).display]))
for (const [title, d] of secN) if (/^\s*\d/.test(title || '')) check(d === 'none', `讲义页“${title}”前面还有序号圈`)
await tp.screenshot({ path: `${out}/O5-lecture-sections.png` })
console.log('progress', JSON.stringify(circles.slice(0, 6)))
console.log(errors.length ? '问题：\n' + errors.join('\n') : '全部通过')
await browser.close()
process.exit(errors.length ? 1 : 0)
