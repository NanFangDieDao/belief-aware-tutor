// 第 13 轮 U13-01：登录页交互逐项验证 + 录屏（TC-216）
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

// 1 舞台：右侧约 40%，深色
const st = await p.locator('.stage').boundingBox()
ok('深墨舞台占右侧约 40%，从顶到底', st && Math.abs(st.x + st.width - 1440) < 2 && st.width / 1440 > 0.36 && st.width / 1440 < 0.52 && st.y <= 0 && st.height >= 900, JSON.stringify(st))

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
await p.keyboard.type('X', { delay: 100 }); await pause(500)  // 8 格，但码是错的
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
await pause(600)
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

// 7 “没有邀请码？”弹层
await p.locator('[data-test=no-code]').click(); await pause(400)
const popText = await p.locator('.pop, [role=dialog], [role=tooltip]').filter({ hasText: '向老师索取' }).count()
ok('“没有邀请码？”弹层', popText > 0)
await p.keyboard.press('Escape'); await pause(300)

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
await p.locator('[data-test=login-go]').click()
let veilSeen = false
for (let i = 0; i < 20; i++) { await pause(50); if (await p.evaluate(() => [...document.body.children].some((e) => e.style?.position === 'fixed' && e.style.zIndex === '9999'))) { veilSeen = true; break } }
await p.waitForURL(/\/learn/, { timeout: 8000 }).catch(() => {})
await pause(1400)
const veilLeft = await p.evaluate(() => [...document.body.children].some((e) => e.style?.zIndex === '9999'))
ok('成功：墨色从按钮化开铺满，进入系统后淡出', veilSeen && /\/learn/.test(p.url()) && !veilLeft, `veil=${veilSeen} url=${p.url()} left=${veilLeft}`)
await pause(800)
const vpath = await p.video().path()
await ctx.close()
renameSync(vpath, `${out}/login-interactions.webm`)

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
