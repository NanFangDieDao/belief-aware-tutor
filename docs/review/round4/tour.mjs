// 第 4 轮：逐页截图巡查（桌面 1440×900 与手机 390×844），记录控制台错误
import { createRequire } from 'node:module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
import { readFileSync, mkdirSync } from 'fs'
const demo = JSON.parse(readFileSync(process.env.DEMO || '/tmp/bat-demo5/demo.json', 'utf-8'))
const OUT = process.env.OUT || '/tmp/adv/r4/tour'
mkdirSync(OUT, { recursive: true })
const cred = Object.fromEntries(Object.values(demo.credentials).flat().map((x) => [x.login_name, x.invite_code]))
const browser = await chromium.launch()
const errs = []

async function login(ctx, name) {
  const page = await ctx.newPage()
  page.on('console', (m) => { if (m.type() === 'error') errs.push(`${name} ${page.url()} ${m.text()}`) })
  page.on('pageerror', (e) => errs.push(`${name} ${page.url()} PAGEERROR ${e.message}`))
  await page.goto(demo.base + '/login')
  await page.waitForTimeout(800)
  await page.getByLabel(/账号/).fill(name)
  await page.getByLabel(/邀请码/).fill(cred[name])
  await page.keyboard.press('Enter')
  await page.waitForTimeout(2500)
  return page
}

const T = ['/teach', '/teach/lectures', '/teach/lectures/' + demo.lecture_id, '/teach/students', '/teach/students/__S', '/teach/conversations',
  '/teach/conversations/' + demo.sessions[0], '/teach/settings', '/teach/settings/models', '/teach/settings/checkups/' + demo.checkup_id,
  '/teach/settings/people', '/teach/settings/export']
const S = ['/learn', '/learn/c/' + demo.sessions[0], '/learn/progress']

for (const [vp, tag] of [[{ width: 1440, height: 900 }, 'd'], [{ width: 390, height: 844 }, 'm']]) {
  const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 1 })
  if (tag === 'd') {
    const lp = await ctx.newPage(); await lp.goto(demo.base + '/login'); await lp.waitForTimeout(1500)
    await lp.screenshot({ path: `${OUT}/${tag}-login.png` }); await lp.close()
  }
  const tp = await login(ctx, 'T01')
  await tp.screenshot({ path: `${OUT}/${tag}-t-landing.png` })
  let sid = null
  for (const r of T) {
    let url = r
    if (r.includes('__S')) {
      await tp.goto(demo.base + '/teach/students'); await tp.waitForTimeout(1500)
      const a = tp.locator('a[href*="/teach/students/"]').first()
      sid = (await a.count()) ? await a.getAttribute('href') : null
      if (!sid) continue
      url = sid
    }
    await tp.goto(demo.base + url); await tp.waitForTimeout(2200)
    const name = url.replace(/\//g, '_').replace(/^_/, '')
    await tp.screenshot({ path: `${OUT}/${tag}-${name}.png`, fullPage: true })
  }
  await ctx.close()
  const ctx2 = await browser.newContext({ viewport: vp, deviceScaleFactor: 1 })
  const sp = await login(ctx2, 'S001')
  await sp.screenshot({ path: `${OUT}/${tag}-s-landing.png` })
  for (const r of S) {
    await sp.goto(demo.base + r); await sp.waitForTimeout(2200)
    await sp.screenshot({ path: `${OUT}/${tag}-${r.replace(/\//g, '_').replace(/^_/, '')}.png`, fullPage: true })
  }
  await ctx2.close()
}
console.log(JSON.stringify(errs, null, 1))
await browser.close()
