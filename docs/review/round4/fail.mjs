import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { execSync } from 'node:child_process'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync('/tmp/bat-demo5/demo.json', 'utf-8'))
const cred = Object.fromEntries(Object.values(demo.credentials).flat().map((x) => [x.login_name, x.invite_code]))
const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage()
await page.goto(demo.base + '/login'); await page.waitForTimeout(800)
await page.getByLabel(/账号/).fill('S003'); await page.getByLabel(/邀请码/).fill(cred.S003); await page.keyboard.press('Enter'); await page.waitForTimeout(2500)
execSync('kill -STOP ' + execSync('pgrep -f tools/mock_api.py').toString().split(/\s+/)[0])
const box = page.getByRole('textbox', { name: '消息' })
await box.fill('浅拷贝和深拷贝有什么区别？'); await box.press('Enter')
const t0 = Date.now()
for (let i = 0; i < 40; i++) { await page.waitForTimeout(3000); if (await page.getByRole('button', { name: '重发' }).count()) break }
console.log('fail_shown_after_s', Math.round((Date.now() - t0) / 1000))
await page.screenshot({ path: '/tmp/adv/r4/fail.png' })
console.log(JSON.stringify(await page.locator('.think, .err, [role=alert]').allInnerTexts()))
execSync('kill -CONT ' + execSync('pgrep -f tools/mock_api.py').toString().split(/\s+/)[0])
const r = page.getByRole('button', { name: '重发' })
if (await r.count()) { await r.click(); await page.locator('.think').waitFor({ state: 'detached', timeout: 90000 }).catch(() => {}); await page.waitForTimeout(800); await page.screenshot({ path: '/tmp/adv/r4/fail-resend.png' }) }
await b.close()
