import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const demo = JSON.parse(readFileSync('/tmp/bat-demo/demo.json', 'utf-8'))
const OUT = '/tmp/adv/shots'
const browser = await chromium.launch()
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN' })).newPage()
const errs = []
page.on('pageerror', (e) => errs.push('pageerror ' + e.message))
const t = demo.credentials.teacher[0]
await page.goto(demo.base + '/login')
await page.getByPlaceholder('如 S017').fill(t.login_name)
await page.getByPlaceholder('XXXX-XXXX').fill(t.invite_code)
await page.getByRole('button', { name: '进入' }).click()
await page.waitForURL((u) => !u.pathname.startsWith('/login'))
await page.waitForTimeout(2500)
await page.screenshot({ path: `${OUT}/t01-insights.png` })
await page.goto(demo.base + '/teach/lectures'); await page.waitForTimeout(2000)
await page.screenshot({ path: `${OUT}/t02-lectures.png` })
// 上传 .pdf 实为文本
await page.locator('input[type=file]').setInputFiles('/tmp/adv/files/fake.pdf')
await page.waitForTimeout(2000)
await page.screenshot({ path: `${OUT}/t03-upload-fakepdf.png` })
await page.goto(demo.base + '/teach/lectures/3'); await page.waitForTimeout(2500)
await page.screenshot({ path: `${OUT}/t04-inject-lecture.png`, fullPage: true })
await page.goto(demo.base + '/teach/settings/models'); await page.waitForTimeout(2000)
await page.screenshot({ path: `${OUT}/t05-models.png`, fullPage: true })
await page.goto(demo.base + '/teach/settings/people'); await page.waitForTimeout(2000)
await page.screenshot({ path: `${OUT}/t06-people.png`, fullPage: true })
// 教师打开学生路由
await page.goto(demo.base + '/learn'); await page.waitForTimeout(1500)
console.log('teacher_to_learn', page.url())
console.log(errs)
await browser.close()
