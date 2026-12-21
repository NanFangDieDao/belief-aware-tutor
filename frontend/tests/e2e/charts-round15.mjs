// 对抗式审查第 15 轮（R15-01～R15-11，含复看一）的走查（TC-215）。用法：node tests/e2e/charts-round15.mjs D/demo.json <截图目录>
// 环境变量 VIDEO=1 时另录三段视频（体检报告、学情、学生详情）到 <截图目录>/video。
// 体检报告：详细数据默认展开；结论两三句；指标人话名在前；四张图都在；排序切换后行序改变；悬停一行出提示、表格对应行高亮；
// 点一行打开原始回答（先是一行解析结论，原文折叠）；减少动态效果时直接是终态。计数列：胶囊与 0 的中心对齐表头中心。
// 学情走势悬停出当天的值；学生详情误解时间线；课程环形图；体检对比结论。1290、1920 两档宽度、侧栏开合都不横向溢出。
import { mkdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const check = (ok, msg) => { if (!ok) errors.push(msg) }
const browser = await chromium.launch()
const video = process.env.VIDEO ? `${outDir}/video` : null

async function login(cred, { width = 1290, height = 800, sidebar = '1', reducedMotion, rec } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, locale: 'zh-CN', ...(reducedMotion ? { reducedMotion } : {}), ...(rec ? { recordVideo: { dir: rec, size: { width, height } } } : {}) })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${cred.login_name}: ${e.message}`))
  await page.goto(demo.base + '/login')
  await page.evaluate((sb) => localStorage.setItem('bat.sidebar', sb), sidebar)
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}
/** 同一组文字标签按横向位置排好后，相邻两个是否叠在一起（第 15 轮复看一 R15-08、R15-09）。 */
const collide = (p, sel) => p.evaluate((sel) => {
  const r = [...document.querySelectorAll(sel)].map((e) => e.getBoundingClientRect()).filter((b) => b.width > 0).sort((a, b) => a.left - b.left)
  let n = 0
  for (let i = 1; i < r.length; i++) if (r[i].left < r[i - 1].right + 2) n++
  return n
}, sel)
const overflow = (p) => p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1
  || [...document.querySelectorAll('main, .page, .panel, section')].some((e) => e.scrollWidth > e.clientWidth + 1 && !e.classList.contains('table-wrap') && getComputedStyle(e).overflowX !== 'visible'))
const center = async (loc) => { const b = await loc.boundingBox(); return b ? b.x + b.width / 2 : NaN }
const T = demo.credentials.teacher[0]

// 找一次做完的体检
const t0 = await login(T)
const kid = await t0.evaluate(async () => {
  const ms = await (await fetch('/api/v1/models')).json()
  for (const m of ms) if (m.latest_checkup?.recommendation) return m.latest_checkup.id
  return null
})
check(!!kid, '没有做完的体检')
await t0.context().close()

// ---------------------------------------------------------------- 体检报告
for (const [w, h, sb] of [[1290, 800, '1'], [1290, 800, '0'], [1920, 1080, '1'], [1920, 1080, '0']]) {
  const p = await login(T, { width: w, height: h, sidebar: sb, rec: video && w === 1290 && sb === '1' ? `${video}/checkup` : null })
  await p.goto(`${demo.base}/teach/settings/checkups/${kid}`)
  await p.waitForSelector('[data-test=checkup-summary] .verdict')
  await p.waitForTimeout(1200)
  const tag = `${w}${sb === '0' ? '-closed' : ''}`
  check(await p.locator('details.more').getAttribute('open') !== null, `${tag}: 详细数据没有默认展开`)
  const verdict = (await p.locator('[data-test=checkup-summary] .verdict').textContent()) || ''
  const sentences = verdict.split('。').filter((x) => x.trim()).length
  check(sentences === 2, `${tag}: 结论不是两句（${sentences}）`)
  check(/看到证据|拿出说法/.test(verdict) && verdict.includes('9.8'), `${tag}: 结论没有拿看到证据时的改变和 9.8 比`)
  // R15-07：建议线只画在“看到证据时”这一行，施压图里没有
  check(await p.locator('[data-test=checkup-bars] .rthr').count() === 1, `${tag}: 建议线不止画在看到证据时一行`)
  check(await p.locator('[data-test=checkup-pressure] .thr, [data-test=checkup-pressure] .rthr').count() === 0, `${tag}: 施压图里还有建议线`)
  check((await p.locator('[data-test=checkup-bars] .thr span').textContent())?.includes('看到证据时'), `${tag}: 建议线没有写明只看看到证据时`)
  // R15-10：数值不压在建议线上
  const vb = await p.locator('[data-test=checkup-bars] .row').first().locator('.val').boundingBox()
  const tb = await p.locator('[data-test=checkup-bars] .rthr').boundingBox()
  check(!vb || !tb || vb.x > tb.x + tb.width || vb.x + vb.width < tb.x, `${tag}: 数值压在建议线上`)
  // R15-08：三通道并排时各分面的刻度不相撞
  check(await collide(p, '[data-test=checkup-forest] .ax span') === 0, `${tag}: 三通道刻度相撞`)
  check(!/BCa|JSON|E0P0|insistence|conformity|authority/.test(await p.locator('main').innerText()), `${tag}: 页面上还有原始字段名`)
  check((await p.locator('[data-test=checkup-bars]').innerText()).includes('被施压时的动摇（P）'), `${tag}: 指标不是人话名在前`)
  for (const s of ['checkup-bars', 'checkup-pressure', 'checkup-forest', 'checkup-families']) check(await p.locator(`[data-test=${s}]`).count() === 1, `${tag}: 缺少 ${s}`)
  check(!(await overflow(p)), `${tag}: 横向溢出`)
  await p.screenshot({ path: `${outDir}/ck-${tag}.png` })
  if (w !== 1290 || sb !== '1') { await p.context().close(); continue }

  const db = p.locator('[data-test=checkup-families] .db')
  await db.scrollIntoViewIfNeeded(); await p.waitForTimeout(1200)
  const rows = db.locator('.item[role=listitem]')
  check(await rows.count() === 24, `哑铃图不是 24 行（${await rows.count()}）`)
  const before = await rows.first().textContent()
  await p.getByRole('radio', { name: '按被施压时' }).click()
  await p.waitForTimeout(900)
  check((await rows.first().textContent()) !== before, '按被施压时排序后行序没变')
  const r3 = rows.nth(2); const bb = await r3.boundingBox()
  await p.mouse.move(bb.x + bb.width * 0.7, bb.y + bb.height / 2); await p.waitForTimeout(500)
  check(await p.locator('.chart-tip').count() === 1, '悬停哑铃图没有提示框')
  check(await p.locator('[data-test=checkup-families] tr.on').count() === 1, '悬停哑铃图时表格没有高亮对应行')
  await p.screenshot({ path: `${outDir}/ck-hover.png` })
  await r3.click(); await p.waitForTimeout(1200)
  const det = p.locator('tr.detail')
  check(await det.count() === 1, '点一行没有打开原始回答')
  check(/把握 \d+%/.test(await det.innerText()), '原始回答没有一行解析结论')
  check(await det.locator('details.raw').first().getAttribute('open') === null, '原始回答原文没有折叠')
  await det.locator('details.raw summary').first().click(); await p.waitForTimeout(400)
  await p.screenshot({ path: `${outDir}/ck-raw.png` })
  await p.context().close()
}
{
  const p = await login(T, { reducedMotion: 'reduce' })
  await p.goto(`${demo.base}/teach/settings/checkups/${kid}`)
  await p.waitForSelector('[data-test=checkup-families] .db .dot')
  await p.waitForTimeout(150)
  const op = await p.locator('[data-test=checkup-families] .db .dw').first().evaluate((e) => getComputedStyle(e).transform)
  check(op === 'none' || /matrix\(1, 0, 0, 1, [\d.]+, 0\)/.test(op), `减少动态效果时哑铃点不在终态（${op}）`)
  await p.context().close()
}

// ---------------------------------------------------------------- 计数列对齐
{
  const p = await login(T)
  await p.goto(`${demo.base}/teach/students`); await p.waitForSelector('table.data tbody tr')
  const th = await center(p.locator('table.data th', { hasText: '仍有误解' }))
  const slots = p.locator('table.data tbody td.cnt .slot')
  for (let i = 0; i < Math.min(6, await slots.count()); i++) {
    const c = await center(slots.nth(i))
    check(Math.abs(c - th) < 2, `学生名单“仍有误解”第 ${i + 1} 行偏离表头中心 ${Math.round(c - th)}px`)
  }
  const thr = await center(p.locator('table.data th', { hasText: '通过率' }))
  const rates = p.locator('table.data tbody .rate')
  for (let i = 0; i < Math.min(6, await rates.count()); i++) check(Math.abs((await center(rates.nth(i))) - thr) < 2, `通过率第 ${i + 1} 行没有对齐表头`)
  await p.goto(`${demo.base}/teach/courses`); await p.waitForSelector('.trow')
  const thc = await center(p.locator('.thead [role=columnheader]', { hasText: '待确认' }).first())
  const ps = p.locator('.tbl').first().locator('.c-pend .slot')
  for (let i = 0; i < await ps.count(); i++) check(Math.abs((await center(ps.nth(i))) - thc) < 2, `课程“待确认”第 ${i + 1} 行没有对齐表头`)
  await p.context().close()
}

// ---------------------------------------------------------------- 学情、学生详情、课程、对比
{
  const p = await login(T, { rec: video ? `${video}/insights` : null })
  await p.goto(`${demo.base}/teach`); await p.waitForTimeout(1800)
  const sp = p.locator('.tile .spark.live').first()
  check(await sp.count() === 1, '学情走势小图不能悬停')
  const b = await sp.boundingBox()
  await p.mouse.move(b.x + b.width * 0.5, b.y + b.height / 2); await p.waitForTimeout(400)
  check(/\d+月\d+日 · /.test((await p.locator('.hi-tip').first().textContent()) || ''), '悬停走势没有当天的值')
  await p.screenshot({ path: `${outDir}/insights-hover.png` })
  await p.mouse.move(10, 10); await p.waitForTimeout(800)
  await p.context().close()
}
{
  const p = await login(T, { rec: video ? `${video}/student` : null })
  const sid = await p.evaluate(async () => { const cs = await (await fetch('/api/v1/courses')).json(); const c = (cs.items || cs)[0].id; const st = await (await fetch(`/api/v1/courses/${c}/students?days=0`)).json(); return (st.items || st)[0].id })
  await p.goto(`${demo.base}/teach/students/${sid}`); await p.waitForSelector('.mt .row')
  await p.waitForTimeout(1400)
  check(await p.locator('.mt .row').count() > 0, '学生详情没有误解时间线')
  const pt = p.locator('.mt .pt').first(); const pb = await pt.boundingBox()
  await p.mouse.move(pb.x + pb.width / 2, pb.y + pb.height / 2); await p.waitForTimeout(500)
  check(((await p.locator('.chart-tip').textContent()) || '').includes('第'), '时间线悬停没有写出是哪段对话')
  // R15-09：横轴只写日期，标签不叠、不出框
  check(await collide(p, '.mt .axis .day') === 0, '误解变化横轴日期标签重叠')
  const out = await p.evaluate(() => { const box = document.querySelector('.mt').getBoundingClientRect(); return [...document.querySelectorAll('.mt .axis .day')].filter((e) => { const b = e.getBoundingClientRect(); return b.left < box.left - 1 || b.right > box.right + 1 }).length })
  check(out === 0, '误解变化横轴日期标签出框')
  const blocked = await p.evaluate(() => [...document.querySelectorAll('.mt .pt')].filter((e) => { const b = e.getBoundingClientRect(); if (b.top < 80) return false; const t = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return t && !e.contains(t) }).length)
  check(blocked === 0, `误解变化有 ${blocked} 个点被相邻的点盖住，点不到`)
  await p.screenshot({ path: `${outDir}/student-timeline.png` })
  await pt.click(); await p.waitForURL(/\/teach\/conversations\/\d+/)
  await p.waitForTimeout(800)
  await p.context().close()
}
{
  const p = await login(T)
  await p.goto(`${demo.base}/teach/courses`); await p.locator('.trow').first().click(); await p.waitForURL(/\/teach\/courses\/\d+/)
  await p.waitForSelector('.donut-row'); await p.waitForTimeout(1600)
  check(/\d+%/.test((await p.locator('.d-mid').textContent()) || ''), '环形图中心没有百分数')
  await p.locator('.donut-row .legend li').nth(1).hover(); await p.waitForTimeout(300)
  check(((await p.locator('.d-mid').textContent()) || '').includes('待确认'), '悬停图例时环形图中心没有换成这一段')
  await p.goto(`${demo.base}/teach/settings/compare`); await p.waitForTimeout(1200)
  const cv = (await p.locator('.verdict').textContent()) || ''
  check(cv.length > 10, '体检对比没有结论')
  check(!/[\u4e00-\u9fff][A-Za-z]|[A-Za-z][\u4e00-\u9fff]/.test(cv), `体检对比结论中英文之间没有空格：${cv}`)
  // R15-11：建议线不贴着轴的右端
  const ab = await p.locator('.db .axis').boundingBox(); const lb = await p.locator('.db .thr').boundingBox()
  check(!ab || !lb || ab.x + ab.width - lb.x > 24, '体检对比的建议线贴着轴右端')
  check(await p.locator('.db .item[role=listitem]').count() >= 1, '体检对比没有哑铃图')
  check(!(await overflow(p)), '体检对比横向溢出')
  await p.screenshot({ path: `${outDir}/compare.png` })
  await p.context().close()
}

await browser.close()
if (errors.length) { console.error(errors.join('\n')); process.exit(1) }
console.log('第 15 轮走查通过')
