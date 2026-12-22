// 第 17 轮走查（TC-251、TC-253）：U17-03 已结束的课程里删对话，行立即去掉、正在看的立即离开、删除很慢时也一样、
// 已经删掉的对话再点直接去掉不提示；U17-01 课程讲义列表每行的“使用”开关。会改课程开放范围，用演示库跑：
// 用法：python tools/demo.py --data <目录> --serve 后，BASE=http://127.0.0.1:8765 T=T01:<邀请码> S=S001:<邀请码> node tests/e2e/delete-round17.mjs [截图目录]
import { createRequire } from 'node:module'
const { chromium } = createRequire(import.meta.url)('playwright')
const B = process.env.BASE || 'http://127.0.0.1:8765', API = B + '/api/v1'
const [TN, TC] = (process.env.T || '').split(':'), [SN, SC] = (process.env.S || '').split(':')
const out = process.argv[2] || 'screenshots/round17'
const errors = []
const check = (ok, msg) => { if (!ok) errors.push(msg) }
const H = { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' }
async function login(ctx, name, code) {
  const r = await ctx.request.post(API + '/auth/login', { headers: H, data: { login_name: name, invite_code: code } })
  if (!r.ok()) throw new Error('login ' + name + ' ' + r.status())
}
const browser = await chromium.launch()
const tctx = await browser.newContext()
await login(tctx, TN, TC)
const sctx = await browser.newContext({ viewport: { width: 1400, height: 900 } })
await login(sctx, SN, SC)
const me = await (await sctx.request.get(API + '/me', { headers: H })).json()
console.log('courses', JSON.stringify(me.courses.map(c => [c.id, c.name, c.ended])))
const cid = me.courses[0].id
console.log('scope open', (await tctx.request.put(API + `/courses/${cid}/scope`, { headers: H, data: { all: true } })).status())
// 先建几段有内容的对话（课程开放时）
for (let i = 0; i < 7; i++) {
  const v = await (await sctx.request.post(API + '/conversations', { headers: H, data: { course_id: cid } })).json()
  const r = await sctx.request.post(API + `/conversations/${v.id}/turns`, { headers: H, data: { text: `第${i}个问题：默认参数什么时候求值？` } })
  console.log('conv', v.id, r.status())
}
await new Promise(r => setTimeout(r, 4000))
console.log('scope close', (await tctx.request.put(API + `/courses/${cid}/scope`, { headers: H, data: { all: false, groups: [], users: [] } })).status())
import('node:fs').then((fs) => fs.mkdirSync(out, { recursive: true }))
const page = await sctx.newPage()
const log = []
page.on('response', r => { if (r.url().includes('/api/')) log.push(`${r.request().method()} ${r.url().replace(API, '')} ${r.status()}`) })
await page.goto(B + '/learn')
await page.waitForTimeout(1500)
const rows = () => page.locator('li.conv:not(.archived) .conv-link .t').allTextContents()
console.log('rows', (await rows()).length)
async function del(i, openFirst) {
  const li = page.locator('li.conv:not(.archived)').nth(i)
  const title = await li.locator('.t').textContent()
  if (openFirst) { await li.locator('.conv-link').click(); await page.waitForTimeout(openFirst) }
  log.length = 0
  await li.hover(); await li.locator('button.more').click()
  await page.locator('.row-menu [role=menuitem].danger').click()
  await page.getByRole('button', { name: '删除', exact: true }).click()
  await page.waitForTimeout(1500)
  const toasts = await page.locator('.el-message').allTextContents()
  const n = (await rows()).length
  console.log(`del ${title} open=${openFirst} -> rows=${n} toasts=${JSON.stringify(toasts)} url=${new URL(page.url()).pathname}`)
  check(!toasts.length && !(await rows()).includes(title), `删除《${title}》后行还在或有提示：${JSON.stringify(toasts)}`)
  console.log('  ' + log.join('\n  '))
}
await del(0, 0)
await del(0, 800)
await del(0, 50)
await del(1, 800)
// 删除很慢：行要立即消失，正在看的立即离开
await page.route('**/api/v1/conversations/*', async (r) => { if (r.request().method() === 'DELETE') { await new Promise(x => setTimeout(x, 3000)); return r.continue() } return r.continue() })
{
  const li = page.locator('li.conv:not(.archived)').nth(0)
  await li.locator('.conv-link').click(); await page.waitForTimeout(800)
  const before = (await rows()).length
  await li.hover(); await li.locator('button.more').click()
  await page.locator('.row-menu [role=menuitem].danger').click()
  await page.getByRole('button', { name: '删除', exact: true }).click()
  await page.waitForTimeout(600)
  console.log('slow delete: rows', before, '->', (await rows()).length, 'url', new URL(page.url()).pathname)
  check((await rows()).length === before - 1 && new URL(page.url()).pathname === '/learn', '删除很慢时行没有立即去掉或没有离开')
  await page.waitForTimeout(3500)
  console.log('  after: rows', (await rows()).length, 'toasts', JSON.stringify(await page.locator('.el-message').allTextContents()))
}
await page.unroute('**/api/v1/conversations/*')
// 服务端删掉了但请求没回来（网络断开）：再点这一行，行直接去掉，不提示
{
  const li = page.locator('li.conv:not(.archived)').nth(0)
  const id = Number((await li.locator('.conv-link').getAttribute('href')).split('/').pop())
  console.log('server-side delete', (await sctx.request.delete(API + `/conversations/${id}`, { headers: H })).status())
  await li.locator('.conv-link').click(); await page.waitForTimeout(1500)
  check(!(await page.locator('.el-message').count()), '已删掉的对话再点出现了提示')
  console.log('stale row click: rows', (await rows()).length, 'toasts', JSON.stringify(await page.locator('.el-message').allTextContents()), 'url', new URL(page.url()).pathname)
}
await page.screenshot({ path: `${out}/D1-ended-after-delete.png` })
// 教师：课程讲义列表的“使用”开关
const tp = await tctx.newPage()
await tp.setViewportSize({ width: 1440, height: 900 })
await tp.goto(B + `/teach/courses/${cid}#lectures`)
const sw = tp.locator('[data-test=lecture-use]').first()
await sw.waitFor({ timeout: 10000 })
check(!(await tp.locator('[data-test=lecture-scope]').count()), '讲义列表还写着开放范围')
const was = await sw.isChecked()
await sw.click()
await tp.waitForTimeout(800)
const lid = Number((await tp.locator('[data-test=lecture-row] a').first().getAttribute('href')).split('/').pop())
const st = (await (await tctx.request.get(API + `/lectures/${lid}`, { headers: H })).json()).status
check(st === (was ? 'disabled' : 'active'), `开关后讲义状态不对：${st}`)
await tp.screenshot({ path: `${out}/D2-lecture-switch.png` })
await sw.click()
await tp.waitForTimeout(800)
await tp.goto(B + `/teach/courses/${cid}/lectures/${lid}`)
await tp.locator('h1').first().waitFor({ timeout: 10000 })
check(!(await tp.locator('[data-test=scope-line], [data-test=scope-panel]').count()), '讲义页还有开放范围')
await tp.screenshot({ path: `${out}/D3-lecture-page.png` })
console.log(errors.length ? '问题：\n' + errors.join('\n') : '全部通过')
await browser.close()
process.exit(errors.length ? 1 : 0)
