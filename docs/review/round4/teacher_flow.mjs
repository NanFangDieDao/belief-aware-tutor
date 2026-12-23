// 第 4 轮：教师角色完整流程（桌面），逐步截图并记录观察
import { createRequire } from 'node:module'
import { readFileSync, mkdirSync } from 'node:fs'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync(process.env.DEMO || '/tmp/bat-demo5/demo.json', 'utf-8'))
const OUT = process.env.OUT || '/tmp/adv/r4/teacher3'
mkdirSync(OUT, { recursive: true })
const cred = Object.fromEntries(Object.values(demo.credentials).flat().map((x) => [x.login_name, x.invite_code]))
const notes = {}
const note = (k, v) => { notes[k] = v; console.log(k, JSON.stringify(v)) }
let n = 0
const shot = async (page, tag, full = false) => page.screenshot({ path: `${OUT}/${String(++n).padStart(2, '0')}-${tag}.png`, fullPage: full })

const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, acceptDownloads: true })
const page = await ctx.newPage()
const errs = []
page.on('pageerror', (e) => errs.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) errs.push(m.text()) })
await page.goto(demo.base + '/login'); await page.waitForTimeout(800)
await page.getByLabel(/账号/).fill('T01'); await page.getByLabel(/邀请码/).fill(cred.T01)
await page.keyboard.press('Enter'); await page.waitForTimeout(2500)

// 5 生成学生邀请码（新课程）
await page.goto(demo.base + '/teach/settings/people'); await page.waitForTimeout(1500)
const num = page.getByLabel('数量'); if (await num.count()) await num.fill('3')
const bn = page.getByRole('textbox', { name: '批次名', exact: true }); if (await bn.count()) await bn.fill('ds-pilot')
await page.getByRole('button', { name: '生成' }).click(); await page.waitForTimeout(2500)
await shot(page, 'codes-generated', true)
note('codes_text', (await page.locator('main').innerText()).slice(0, 1200))

// 6 回到原课程，看对话详情的处理过程与分析原因
await page.goto(demo.base + '/teach/conversations/' + demo.sessions[0]); await page.waitForTimeout(2000)
note('conv_detail_course_mismatch', (await page.locator('main').innerText()).slice(0, 200))
await shot(page, 'conv-other-course')
console.log(JSON.stringify({ errs }, null, 1))
await browser.close()
