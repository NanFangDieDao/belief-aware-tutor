// 对抗式审查第 10 轮走查问题的界面复核（W10-01 侧栏“···”菜单逐行可点，W10-09 触屏不显示换行提示）。
// 用法：node tests/e2e/review-round10.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据；会给学生新建几段对话并改名、归档、删除。
// W10-01 必须用真实鼠标：按菜单项中心坐标点击，并先用 elementFromPoint 确认那一点上确实是菜单项（被下一行盖住时这一步就会失败）。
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

async function session(cred, opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, locale: 'zh-CN', ...opts })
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
const settle = async (page, ms = 1200) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
const api = (page, method, path, body) => page.evaluate(async ([m, p, b]) => {
  const r = await fetch('/api/v1' + p, { method: m, headers: { 'X-Requested-With': 'fetch', 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  return { status: r.status, body: await r.json().catch(() => null) }
}, [method, path, body])

const browser = await chromium.launch()
const S1 = demo.credentials.student.at(-1)

// ---------------- W10-01：侧栏菜单（第一行、中间一行、最后一行）
const s = await session(S1)
const me = (await api(s, 'GET', '/me')).body
const course = me.courses[0].id
// 侧栏只列发过消息的对话：建 6 段并各发一句，等回复结束（上次没跑完留下的先删掉）
for (const x of (await api(s, 'GET', `/conversations?course=${course}&size=100`)).body.items) {
  if ((x.title || '').startsWith('菜单测试') || x.n_turns === 0) await api(s, 'DELETE', `/conversations/${x.id}`)
}
const made = []
for (let i = 1; i <= 6; i++) {
  const r = await api(s, 'POST', '/conversations', { course_id: course })
  for (let k = 0; k < 30; k++) {                    // 发送限流时等一会儿再发
    const t = await api(s, 'POST', `/conversations/${r.body.id}/turns`, { text: `你好，第 ${i} 段`, code: null })
    if (t.status === 202) break
    await s.waitForTimeout(2000)
  }
  made.push(r.body.id)
  for (let k = 0; k < 60; k++) {
    const v = (await api(s, 'GET', `/conversations/${r.body.id}`)).body
    if (v && !v.busy && v.turns?.length) break
    await s.waitForTimeout(500)
  }
  await api(s, 'PATCH', `/conversations/${r.body.id}`, { title: `菜单测试 ${i}` })
}
await s.goto(demo.base + '/learn/progress'); await settle(s)
const rows = () => s.locator('.sb .group li.conv')
const titles = async () => (await s.locator('.sb .group li.conv .t').allInnerTexts())

// 用真实鼠标点某一行“···”菜单里的某一项：移到行上 → 点“···” → 确认菜单项中心点上就是它本身 → 按下、松开
async function pick(row, item) {
  const li = rows().nth(row)
  await li.hover()
  const more = li.locator('button.more')
  const mb = await more.boundingBox()
  await s.mouse.click(mb.x + mb.width / 2, mb.y + mb.height / 2)
  await s.waitForTimeout(250)
  const btn = li.locator('.row-menu [role="menuitem"]', { hasText: item })
  const b = await btn.boundingBox()
  const x = b.x + b.width / 2
  const y = b.y + b.height / 2
  // 按下瞬间（:active）也要还是菜单项在最上面
  await s.mouse.move(x, y)
  await s.mouse.down()
  const hit = await s.evaluate(([px, py]) => {
    const el = document.elementFromPoint(px, py)
    return el?.closest('[role="menuitem"]')?.textContent?.trim() || el?.className || el?.tagName || ''
  }, [x, y])
  await s.mouse.up()
  return hit
}

try {
  const n0 = await rows().count()
  ok('W10-01 有足够的行', n0 >= 6, String(n0))

  // 第一行：删除… → 出确认框 → 取消
  let hit = await pick(0, '删除')
  ok('W10-01 第一行 删除 命中', hit.includes('删除'), hit)
  await s.waitForTimeout(400)
  ok('W10-01 第一行 删除 出确认框', await s.getByText('删除这段对话？').count() > 0)
  await s.screenshot({ path: `${outDir}/w10-01-first-delete.png` })
  await s.getByRole('button', { name: '取消' }).click({ timeout: 5000 })
  await settle(s, 600)
  ok('W10-01 取消后行数不变', (await rows().count()) === n0)

  // 中间一行：重命名… → 出对话框 → 改名
  const mid = Math.floor(n0 / 2)
  hit = await pick(mid, '重命名')
  ok('W10-01 中间行 重命名 命中', hit.includes('重命名'), hit)
  await s.waitForTimeout(400)
  const input = s.locator('.el-message-box input')
  ok('W10-01 中间行 重命名 出对话框', await input.count() > 0)
  await input.fill('改过名的对话', { timeout: 5000 })
  await s.getByRole('button', { name: '重命名' }).click({ timeout: 5000 })
  await settle(s, 600)
  ok('W10-01 中间行 改名生效', (await titles()).includes('改过名的对话'), (await titles()).join('、'))

  // 中间一行：归档 → 行消失
  const before = await titles()
  hit = await pick(mid, '归档')
  ok('W10-01 中间行 归档 命中', hit.includes('归档'), hit)
  await settle(s, 800)
  const after = await titles()
  ok('W10-01 中间行 归档后消失', after.length === before.length - 1 && !after.includes(before[mid]), `${before[mid]} / ${after.join('、')}`)

  // 第二行（被下一行压着最典型的位置）：删除… → 确认 → 行消失
  const b2 = await titles()
  hit = await pick(1, '删除')
  ok('W10-01 第二行 删除 命中', hit.includes('删除'), hit)
  await s.waitForTimeout(400)
  await s.locator('.el-message-box').getByRole('button', { name: '删除' }).click({ timeout: 5000 })
  await settle(s, 800)
  const a2 = await titles()
  ok('W10-01 第二行 删除后消失', a2.length === b2.length - 1 && !a2.includes(b2[1]), `${b2[1]} / ${a2.join('、')}`)

  // 最后一行：重命名… → 出对话框 → 取消
  const last = (await rows().count()) - 1
  hit = await pick(last, '重命名')
  ok('W10-01 最后一行 重命名 命中', hit.includes('重命名'), hit)
  await s.waitForTimeout(400)
  ok('W10-01 最后一行 出对话框', await s.locator('.el-message-box input').count() > 0)
  await s.getByRole('button', { name: '取消' }).click({ timeout: 5000 })
  await settle(s, 400)

  // 菜单打开时的样子（第一行，菜单压在下一行上方）
  await rows().nth(0).hover()
  await rows().nth(0).locator('button.more').click()
  await s.waitForTimeout(300)
  await s.screenshot({ path: `${outDir}/w10-01-menu-open.png`, clip: { x: 0, y: 0, width: 420, height: 900 } })
  await s.keyboard.press('Escape')
} catch (e) {                                       // 菜单项被盖住时后续步骤会等不到对话框：记为失败，照常清理
  ok('W10-01 走完全部步骤', false, e.message.split('\n')[0])
  await s.keyboard.press('Escape').catch(() => {})
}

// 清理：本次建的对话删掉（归档的那条恢复后也删），不影响其他脚本
await s.goto(demo.base + '/learn/progress').catch(() => {})
for (const id of made) await api(s, 'DELETE', `/conversations/${id}`)
await s.context().close()

// ---------------- W10-09：触屏不显示“Shift + Enter 换行”，桌面照常显示
const d = await session(S1)
await d.goto(demo.base + '/learn'); await settle(d)
ok('W10-09 桌面显示换行提示', await d.locator('.keys-hint').isVisible())
await d.context().close()
const { defaultBrowserType, ...phone } = devices['iPhone 13']
const m = await session(S1, phone)
await m.goto(demo.base + '/learn'); await settle(m)
ok('W10-09 触屏不显示换行提示', !(await m.locator('.keys-hint').isVisible()))
await m.screenshot({ path: `${outDir}/w10-09-phone.png` })
await m.context().close()

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
if (errors.length || Object.values(checks).some((v) => v !== 'ok')) process.exit(1)
