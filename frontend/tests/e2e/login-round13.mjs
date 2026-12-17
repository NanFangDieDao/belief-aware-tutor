// 第 13 轮 U13-01：登录页交互逐项验证 + 录屏（TC-216）；第 14 轮 R14-05 改为浅色舞台，相应断言同步修改
// node tests/e2e/login-round13.mjs D/demo.json <输出目录>
// 用演示数据里的第一个学生登录成功；输错那一步用一个不存在的账号（每次不同，不会触发同一账号的锁定）。
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync(process.argv[2], 'utf-8'))
const out = process.argv[3] || 'screenshots/login'; mkdirSync(out, { recursive: true })
const BASE = demo.base
const STU = demo.credentials.student[0]
const res = []
const ok = (name, pass, info = '') => { res.push({ name, pass, info }); console.log(pass ? 'PASS' : 'FAIL', name, info) }
const b = await chromium.launch()
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', recordVideo: { dir: out, size: { width: 1440, height: 900 } } })
await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE })
const p = await ctx.newPage()
p.on('pageerror', (e) => console.log('PAGEERR', e.message))
const pause = (ms) => p.waitForTimeout(ms)
await p.goto(BASE + '/login'); await pause(1600)

// 0 顶栏没有登录按钮
const topBtns = await p.locator('header button, .top button, .top a:has-text("登录")').count()
ok('顶栏只有标志与名称（无登录按钮）', topBtns === 0, `buttons=${topBtns}`)

// 1 舞台（R14-05）：铺满首屏、没有底色，问候是深色字；左右两半平均亮度差 ≤8 个百分点，没有比按钮大的深色块面
const st = await p.locator('.stage').boundingBox()
const lum = (rgb) => { const [r, g, b] = rgb.match(/\d+/g).map(Number); return (Math.max(r, g, b) + Math.min(r, g, b)) / 510 }
const stBg = await p.locator('.stage').evaluate((el) => getComputedStyle(el).backgroundColor + '|' + getComputedStyle(el).backgroundImage)
const greetC = await p.locator('.greet h2').evaluate((el) => getComputedStyle(el).color)
ok('浅色舞台：铺满首屏、无底色，问候深色字', st && st.x <= 0 && st.width >= 1438 && /rgba\(0, 0, 0, 0\)\|none/.test(stBg) && lum(greetC) < 0.3, `${JSON.stringify(st)} bg=${stBg} greet=${greetC}`)
const halves = async (page) => page.evaluate(async (b64) => {
  const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode()
  const W = img.width, H = img.height, c = document.createElement('canvas'); c.width = W; c.height = H
  const g = c.getContext('2d'); g.drawImage(img, 0, 0); const d = g.getImageData(0, 0, W, H).data
  let L = 0, R = 0; const dark = new Uint8Array(W * H)
  for (let k = 0; k < W * H; k++) { const i = k * 4; const l = (Math.max(d[i], d[i + 1], d[i + 2]) + Math.min(d[i], d[i + 1], d[i + 2])) / 510; if (l < 0.4) dark[k] = 1; if (k % W < W / 2) L += l; else R += l }
  const seen = new Uint8Array(W * H); let big = 0
  for (let k = 0; k < W * H; k++) { if (!dark[k] || seen[k]) continue; let x0 = 1e9, x1 = -1, y0 = 1e9, y1 = -1, n = 0; const st = [k]; seen[k] = 1
    while (st.length) { const q = st.pop(); n++; const qx = q % W, qy = (q / W) | 0; x0 = Math.min(x0, qx); x1 = Math.max(x1, qx); y0 = Math.min(y0, qy); y1 = Math.max(y1, qy)
      for (const nb of [q - 1, q + 1, q - W, q + W]) { if (nb < 0 || nb >= W * H || seen[nb] || !dark[nb] || Math.abs((nb % W) - qx) > 1) continue; seen[nb] = 1; st.push(nb) } }
    const k2 = devicePixelRatio || 1; if (x1 - x0 + 1 > 160 * k2 && y1 - y0 + 1 > 48 * k2 && n > 0.4 * (x1 - x0 + 1) * (y1 - y0 + 1)) big++ }
  return { diff: Math.abs(L - R) / (W * H / 2) * 100, big }
}, (await page.screenshot()).toString('base64'))
{ const hv = await halves(p); ok('左右两半平均亮度差 ≤8 个百分点，没有比按钮大的深色块面', hv.diff <= 8 && hv.big === 0, `diff=${hv.diff.toFixed(1)} big=${hv.big}`) }

// 2 倾斜：指针从卡片左上移到右下
const card = await p.locator('.tilt').boundingBox()
const ang = async () => p.locator('.tilt').evaluate((el) => {
  const m = new DOMMatrix(getComputedStyle(el).transform)
  // 由矩阵求绕 X / Y 的角度
  const ry = Math.asin(Math.max(-1, Math.min(1, -m.m13 || m.m31 || 0))) * 180 / Math.PI
  const rx = Math.asin(Math.max(-1, Math.min(1, m.m23 || 0))) * 180 / Math.PI
  return { rx: +rx.toFixed(2), ry: +ry.toFixed(2), hx: el.style.getPropertyValue('--hx'), hy: el.style.getPropertyValue('--hy') }
})
await p.mouse.move(st.x + 60, 60); await pause(300)
const a0 = await ang()
await p.mouse.move(card.x + 20, card.y + 20, { steps: 25 }); await pause(500)
const a1 = await ang()
await p.mouse.move(card.x + card.width - 20, card.y + card.height - 20, { steps: 40 }); await pause(500)
const a2 = await ang()
await p.mouse.move(card.x + card.width / 2, card.y + card.height + 160, { steps: 30 }); await pause(1000)
const a3 = await ang()
ok('指针在卡片外时不倾斜', Math.abs(a0.rx) < 0.1 && Math.abs(a0.ry) < 0.1, JSON.stringify(a0))
ok('指针在卡片左上：倾斜 ≤4°且方向正确', Math.abs(a1.rx) <= 4.05 && Math.abs(a1.ry) <= 4.05 && Math.abs(a1.rx) > 1 && Math.abs(a1.ry) > 1, JSON.stringify(a1))
ok('指针在卡片右下：反向倾斜，高光跟随', Math.sign(a2.rx) === -Math.sign(a1.rx) && Math.sign(a2.ry) === -Math.sign(a1.ry) && a2.hx !== a1.hx, JSON.stringify(a2))
ok('指针离开后弹回正', Math.abs(a3.rx) < 0.2 && Math.abs(a3.ry) < 0.2, JSON.stringify(a3))
const par = await p.locator('.stage').evaluate((el) => ({ sx: el.style.getPropertyValue('--sx'), sy: el.style.getPropertyValue('--sy') }))
ok('舞台墨迹随指针视差（--sx/--sy 有值）', par.sx !== '' && par.sy !== '', JSON.stringify(par))

// 3 焦点光圈：账号框获得焦点后 ::after 从中心展开
await p.locator('[data-test=login-name]').evaluate((el) => el.blur()); await pause(500)
const ringBefore = await p.locator('.in-wrap').first().evaluate((el) => getComputedStyle(el, '::after').transform)
await p.locator('[data-test=login-name]').click(); await pause(70)
const ringMid = await p.locator('.in-wrap').first().evaluate((el) => getComputedStyle(el, '::after').transform)
await pause(700)
const ringEnd = await p.locator('.in-wrap').first().evaluate((el) => getComputedStyle(el, '::after').transform)
const sc = (m) => m === 'none' ? 1 : +m.slice(7).split(',')[0]
ok('输入框焦点光圈从中心化开（缩小 → 过渡中 → 铺满）', sc(ringBefore) < 0.5 && sc(ringMid) > sc(ringBefore) && sc(ringMid) < 0.99 && sc(ringEnd) > 0.99, `${sc(ringBefore)} → ${sc(ringMid).toFixed(2)} → ${sc(ringEnd)}`)

// 4 大写锁定提示
// 无头浏览器的 CapsLock 键不改修饰状态，这里直接派发带 CapsLock 状态的按键事件
const capsKey = (on) => p.locator('[data-test=login-name]').evaluate((el, on) => el.dispatchEvent(new KeyboardEvent('keyup', { key: 'S', bubbles: true, modifierCapsLock: on })), on)
await capsKey(true); await pause(250)
const capsOn = await p.locator('[data-test=caps-hint]').isVisible().catch(() => false)
await p.screenshot({ path: `${out}/1440-capslock.png` })
await capsKey(false); await pause(600)
const capsOff = await p.locator('[data-test=caps-hint]').isVisible().catch(() => false)
ok('账号框大写锁定开着时提示，关掉后消失', capsOn && !capsOff, `on=${capsOn} off=${capsOff}`)

// L13-08：Tab 顺序 账号 → 邀请码 → 没有邀请码？
await p.locator('[data-test=login-name]').focus()
await p.keyboard.press('Tab'); const t1 = await p.evaluate(() => document.activeElement?.getAttribute('data-test'))
await p.keyboard.press('Tab'); const t2 = await p.evaluate(() => document.activeElement?.getAttribute('data-test'))
ok('Tab 顺序：账号 → 邀请码 → 没有邀请码？', t1 === 'invite-code' && t2 === 'no-code', `${t1} → ${t2}`)
await p.locator('[data-test=login-name]').focus()
// L13-07：没填好时“进入”是淡墨底、墨色字，不是一整块灰
const goOff = await p.locator('[data-test=login-go]').evaluate((el) => ({ bg: getComputedStyle(el).backgroundColor, fg: getComputedStyle(el).color }))
ok('未填好的“进入”是淡墨底墨色字', goOff.bg === 'rgb(232, 236, 248)' && goOff.fg !== 'rgb(77, 88, 110)', JSON.stringify(goOff))

// 5 先输错：S002 + 错码（只错一次，不触发锁定）
await p.keyboard.type(`S9${String(Date.now() % 100).padStart(2, '0')}`, { delay: 90 })
const goGray = await p.locator('[data-test=login-go]').evaluate((el) => el.classList.contains('ready'))
await p.keyboard.press('Enter'); await pause(200)
const focusIsCode = await p.evaluate(() => document.activeElement?.getAttribute('data-test'))
ok('账号框回车跳到邀请码', focusIsCode === 'invite-code', focusIsCode)
await p.keyboard.type('h9h6', { delay: 120 }); await pause(200)
const partial = await p.locator('.cell.filled').count()
const up = await p.locator('.cell b').allTextContents()
ok('逐字输入：自动转大写、逐格前进', partial === 4 && up.join('') === 'H9H6', up.join(''))
await p.keyboard.press('Backspace'); await pause(150)
ok('退格回到上一格', (await p.locator('.cell.filled').count()) === 3 && await p.locator('.cell.cur').count() === 1)
await p.keyboard.type('6TPJ', { delay: 120 })  // H9H6TPJ → 7 格
await pause(200)
ok('只填了 7 格时“进入”仍是灰色', !(await p.locator('[data-test=login-go]').evaluate((el) => el.classList.contains('ready'))) && !goGray)
await p.keyboard.type('X', { delay: 100 }); await pause(700)  // 8 格，但码是错的
const readyNow = await p.locator('[data-test=login-go]').evaluate((el) => el.classList.contains('ready'))
const fillScale = await p.locator('[data-test=login-go] .fill').evaluate((el) => getComputedStyle(el).transform).catch(() => 'n/a')
ok('两项都填好：墨色从左到右灌满按钮', readyNow && (fillScale === 'none' || +fillScale.slice(7).split(',')[0] > 0.99), fillScale)
await pause(400)
// 本地接口太快，等待态一闪而过：录屏里把登录请求压后 0.9 秒，好看清墨滴等待与表单锁定
await p.route('**/api/v1/auth/login', async (r) => { await new Promise((x) => setTimeout(x, 900)); await r.continue() })
await p.keyboard.press('Enter'); await pause(150)
const lockedDuring = await p.locator('fieldset').evaluate((el) => el.disabled).catch(() => false)
const drops = await p.locator('[data-test=login-go] .drops').count()
await pause(900)
const errVis = await p.locator('[data-test=login-error]').isVisible()
const errText = await p.locator('[data-test=login-error]').textContent().catch(() => '')
const sealName = await p.locator('.in-wrap').first().evaluate((el) => el.classList.contains('bad'))
const sealCells = await p.locator('.cells').evaluate((el) => el.classList.contains('invalid'))
ok('提交中表单锁定、按钮墨滴等待', lockedDuring && drops > 0, `locked=${lockedDuring} drops=${drops}`)
ok('输错：提示滑入，两项描朱', errVis && sealName && sealCells, `${errText?.trim()} name=${sealName} cells=${sealCells}`)
await p.screenshot({ path: `${out}/1440-error.png` })
// L13-01：摇完以后卡片不能再闪没（入场动画只播一次）
let minOp = 1
for (let i = 0; i < 24; i++) { minOp = Math.min(minOp, await p.locator('form.card').evaluate((el) => +getComputedStyle(el).opacity)); await pause(50) }
ok('输错摇动后卡片不消失（不重播入场动画）', minOp > 0.99, `最低不透明度 ${minOp}`)
const fAfter = await p.evaluate(() => document.activeElement?.getAttribute('data-test'))
await p.keyboard.press('Backspace'); await pause(500)
ok('出错后焦点回到邀请码', fAfter === 'invite-code', fAfter)
ok('再输入后提示与描朱消失', !(await p.locator('[data-test=login-error]').isVisible().catch(() => false)) && !(await p.locator('.cells').evaluate((el) => el.classList.contains('invalid'))))

// 6 粘贴：清空后粘贴带短横、不带短横两种
const codeBox = p.locator('[data-test=invite-code]')
await codeBox.fill(''); await pause(200)
const want = STU.invite_code.replace('-', '')
await p.evaluate((c) => navigator.clipboard.writeText(c), STU.invite_code.toLowerCase())
await codeBox.focus(); await p.keyboard.press('Control+V'); await pause(500)
const pasted1 = (await p.locator('.cell b').allTextContents()).join('')
await codeBox.fill(''); await pause(300)
await p.evaluate((c) => navigator.clipboard.writeText(` ${c} `), want)
await codeBox.focus(); await p.keyboard.press('Control+V'); await pause(500)
const pasted2 = (await p.locator('.cell b').allTextContents()).join('')
ok('粘贴整串（带短横 / 不带短横）自动拆进 8 格', pasted1 === want && pasted2 === want, `${pasted1} / ${pasted2}`)

// 7 “没有邀请码？”：说明在标签行和格子之间展开，不盖住任何输入（L13-05）；Esc 收起
const before = await p.locator('.cells').boundingBox()
await p.locator('[data-test=no-code]').click(); await pause(600)
const tip = await p.locator('[data-test=no-code-tip]').boundingBox()
const tipText = await p.locator('[data-test=no-code-tip]').innerText()
const cellsBox = await p.locator('.cells').boundingBox(), nameBox = await p.locator('[data-test=login-name]').boundingBox()
const hit = (a, b) => !(a.y + a.height <= b.y + 2 || a.y >= b.y + b.height - 2 || a.x + a.width <= b.x + 2 || a.x >= b.x + b.width - 2)
const expanded = await p.locator('[data-test=no-code]').getAttribute('aria-expanded')
await p.screenshot({ path: `${out}/1440-nocode.png` })
ok('“没有邀请码？”：说明展开、不盖住账号框和邀请码格子', /向老师索取/.test(tipText) && tip.height > 20 && !hit(tip, cellsBox) && !hit(tip, nameBox) && expanded === 'true' && cellsBox.y > before.y,
  `tip ${Math.round(tip.y)}–${Math.round(tip.y + tip.height)} cells ${Math.round(cellsBox.y)} name ${Math.round(nameBox.y + nameBox.height)}`)
await p.locator('[data-test=no-code]').focus(); await p.keyboard.press('Escape'); await pause(900)
const escState = { exp: await p.locator('[data-test=no-code]').getAttribute('aria-expanded'), h: (await p.locator('[data-test=no-code-tip]').boundingBox())?.height, focus: await p.evaluate(() => document.activeElement?.getAttribute('data-test')) }
ok('Esc 收起说明', escState.exp === 'false' && escState.h < 4, JSON.stringify(escState))

// 8 左侧演示窗：悬停暂停、讲义胶囊弹出原文
await p.locator('.demo, [role=group]').first().scrollIntoViewIfNeeded()
const win = p.locator('[role=group]').first()
await p.waitForSelector('[data-test=demo-cite]', { timeout: 20000 })
const db = await win.boundingBox()
await p.mouse.move(db.x + db.width / 2, db.y + db.height / 2, { steps: 30 }); await pause(500)
const paused = await p.getByText('已暂停').isVisible().catch(() => false)
await p.locator('[data-test=demo-cite]').click(); await pause(500)
const citeVis = await p.locator('[data-test=demo-cite-pop]').isVisible()
await p.screenshot({ path: `${out}/1440-demo-cite.png` })
await pause(800)
await p.mouse.move(db.x - 80, db.y + 40, { steps: 20 }); await pause(600)
const citeGone = !(await p.locator('[data-test=demo-cite-pop]').isVisible().catch(() => false))
const resumed = !(await p.getByText('已暂停').isVisible().catch(() => false))
ok('演示窗悬停暂停、点讲义胶囊看原文、移开继续', paused && citeVis && citeGone && resumed, `paused=${paused} pop=${citeVis} gone=${citeGone} resumed=${resumed}`)

// 9 成功：演示学生 + 正确码 → 墨色化开 → 进入系统
await p.locator('[data-test=login-name]').fill(STU.login_name)
await codeBox.fill(STU.invite_code.replace('-', '')); await pause(700)
await p.locator('[data-test=login-go]').hover(); await pause(300)
await p.unroute('**/api/v1/auth/login')
const t0 = Date.now()
await p.locator('[data-test=login-go]').click()
let veilSeen = false, soft = false, sink = false
for (let i = 0; i < 20; i++) {
  await pause(30)
  const v = await p.evaluate(() => { const e = [...document.body.children].find((x) => x.style?.position === 'fixed' && x.style.zIndex === '9999'); return e ? e.style.background : null })
  if (v) { veilSeen = true; soft = /rgba\(242, 244, 248, 0\)/.test(v) && !/#1a3184|26, 49, 132/.test(v); sink = await p.locator('.card-wrap.leaving').count().catch(() => 0) > 0; break }
}
await p.waitForURL(/\/learn/, { timeout: 8000 }).catch(() => {})
await p.locator('#main').waitFor({ timeout: 5000 }).catch(() => {})
const tReady = Date.now() - t0
ok('成功转场：浅墨幕软边（不闪深蓝）、卡片放大淡出，点下到新页面可操作 ≤ 900ms', veilSeen && soft && sink && tReady <= 900, `soft=${soft} sink=${sink} ${tReady}ms`)
await pause(1400)
const veilLeft = await p.evaluate(() => [...document.body.children].some((e) => e.style?.zIndex === '9999'))
ok('成功：浅墨幕从按钮化开铺满，进入系统后淡出', veilSeen && /\/learn/.test(p.url()) && !veilLeft, `veil=${veilSeen} url=${p.url()} left=${veilLeft}`)
await pause(800)
const vpath = await p.video().path()
await ctx.close()
renameSync(vpath, `${out}/login-interactions.webm`)

// 11 构图（L13-02/03/06）：左标题与右问候同顶线、演示窗与卡片同顶线、首屏 = 视口高、卡片宽度；每档左右亮度差 ≤8；390 没有深色上半屏
for (const [w, h, minCard] of [[1290, 800, 400], [1440, 900, 420], [1920, 1080, 440]]) {
  const c = await b.newContext({ viewport: { width: w, height: h }, locale: 'zh-CN' })
  const q = await c.newPage(); await q.goto(BASE + '/login'); await q.waitForTimeout(1500)
  const box = async (sel) => q.locator(sel).first().boundingBox()
  const [co, gr, de, ca, he] = [await box('.copy'), await box('.greet'), await box('.demo'), await box('.card-wrap'), await box('.hero')]
  const gap = ca.y - (gr.y + gr.height)
  ok(`${w}×${h} 构图线：问候与左侧文案同底、问候紧挨卡片（≤48px）、演示窗与卡片同顶、首屏等于视口、卡片 ≥${minCard}`,
    Math.abs(co.y + co.height - gr.y - gr.height) <= 8 && gap <= 48 && Math.abs(de.y - ca.y) <= 6 && Math.abs(he.height - h) <= 2 && de.y + de.height <= h - 20 && ca.width >= minCard,
    `copy 底 ${Math.round(co.y + co.height)} greet 底 ${Math.round(gr.y + gr.height)} 间距 ${Math.round(gap)} demo ${Math.round(de.y)}–${Math.round(de.y + de.height)} card ${Math.round(ca.y)} w${Math.round(ca.width)} hero ${Math.round(he.height)}`)
  { const hv = await halves(q); ok(`${w}×${h} 左右两半平均亮度差 ≤8，没有比按钮大的深色块面`, hv.diff <= 8 && hv.big === 0, `diff=${hv.diff.toFixed(1)} big=${hv.big}`) }
  await q.screenshot({ path: `${out}/${w}-login.png` })
  await c.close()
}
{
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'zh-CN', isMobile: true, hasTouch: true, deviceScaleFactor: 2 })
  const q = await c.newPage(); await q.goto(BASE + '/login'); await q.waitForTimeout(1500)
  const titleC = await q.locator('h1.title').evaluate((el) => getComputedStyle(el).color)
  const hv = await halves(q)
  ok('390：没有深色上半屏，标题深色字', lum(titleC) < 0.3 && hv.big === 0, `title=${titleC} big=${hv.big}`)
  await q.screenshot({ path: `${out}/390-login.png` })
  await c.close()
}

// 10 减少动态
const rctx = await b.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
const r = await rctx.newPage()
await r.goto(BASE + '/login'); await r.waitForTimeout(1200)
const anims = await r.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running' && (a.effect?.getTiming().iterations === Infinity)).length)
const rc = await r.locator('.tilt').boundingBox()
await r.mouse.move(rc.x + 20, rc.y + 20, { steps: 10 }); await r.waitForTimeout(300)
const rt = await r.locator('.tilt').evaluate((el) => getComputedStyle(el).transform)
ok('减少动态：无循环动画、卡片不倾斜', anims === 0 && (rt === 'none' || rt === 'matrix(1, 0, 0, 1, 0, 0)'), `loops=${anims} transform=${rt}`)
await rctx.close()
await b.close()
const fail = res.filter((x) => !x.pass).length
console.log(`\n${res.length - fail}/${res.length} passed`)
writeFileSync(`${out}/verify.json`, JSON.stringify(res, null, 2))
process.exit(fail ? 1 : 0)
