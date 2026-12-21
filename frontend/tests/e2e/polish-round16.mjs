// 第 16 轮 R16-08 的走查（TC-231）：网页标题、favicon、404 页、断网提示、登录失效。全程控制台 0 条错误与警告。
// 用法：BASE=http://127.0.0.1:8799 T=A01:<邀请码> S=S001:<邀请码> node tests/e2e/polish-round16.mjs <截图目录>
import { mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , out = 'screenshots/polish'] = process.argv
const BASE = process.env.BASE || 'http://127.0.0.1:8799'
const [TL, TC] = (process.env.T || '').split(':')
const [SL, SC] = (process.env.S || '').split(':')
mkdirSync(out, { recursive: true })
const b = await chromium.launch()
const errs = []
const offlineReq = []
const ok = (cond, msg) => { if (!cond) errs.push(msg) }

async function ctx(width = 1440) {
  const c = await b.newContext({ viewport: { width, height: width > 500 ? 900 : 844 }, locale: 'zh-CN' })
  const p = await c.newPage()
  p.on('pageerror', (e) => errs.push(`pageerror ${e.message}`))
  p.on('requestfailed', (r) => { if (r.failure()?.errorText.includes('INTERNET_DISCONNECTED')) offlineReq.push(r.url().replace(BASE, '')) })
  // 断网那几秒里浏览器自己报的资源加载失败（字体子集）不算页面的错误
  p.on('console', (m) => { if (['error', 'warning'].includes(m.type()) && !m.text().includes('ERR_INTERNET_DISCONNECTED')) errs.push(`console ${m.type()} ${m.text()}`) })
  return p
}
async function login(p, who, code) {
  await p.goto(BASE + '/login'); await p.waitForTimeout(600)
  await p.locator('[data-test="login-name"]').fill(who)
  await p.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(code)
  await p.keyboard.press('Enter'); await p.waitForTimeout(1500)
}

// 1. 登录页：标题、favicon、分享信息
let p = await ctx()
await p.goto(BASE + '/login'); await p.waitForTimeout(800)
ok(await p.title() === '登录 · 课程辅导', `登录页标题为“${await p.title()}”`)
const meta = await p.evaluate(() => ({
  scheme: document.querySelector('meta[name=color-scheme]')?.content,
  og: document.querySelector('meta[property="og:title"]')?.content,
  desc: document.querySelector('meta[name=description]')?.content,
  demo: document.querySelector('.win')?.getAttribute('aria-label') || '',
}))
ok(meta.scheme === 'light' && meta.og === '课程辅导' && !!meta.desc, `页面信息不全：${JSON.stringify(meta)}`)
ok(!meta.demo.startsWith('演示'), '登录页演示窗的读屏描述仍以“演示”开头')
const fav = await (await fetch(BASE + '/favicon.svg')).text()
ok(fav.includes('#1f3a93') && !fav.includes('#A78BFA'), 'favicon 仍是旧图形')

// 2. 未登录访问不存在的地址：404 页
await p.goto(BASE + '/no-such-page'); await p.waitForTimeout(800)
ok((await p.locator('h1').innerText()) === '页面不存在', '未登录时 404 页不对')
ok(await p.title() === '页面不存在 · 课程辅导', `404 页标题为“${await p.title()}”`)
await p.screenshot({ path: `${out}/01-404-guest.png` })
await p.context().close()

// 3. 教师：各页标题、登录后的 404、断网提示、登录失效
p = await ctx()
await login(p, TL, TC)
const TITLES = { '/teach': '学情', '/teach/conversations': '对话记录', '/teach/students': '学生', '/teach/students/accounts': '学生账号',
  '/teach/students/groups': '班级', '/teach/courses': '课程', '/teach/settings/models': '模型与体检', '/teach/settings/teachers': '教师账号',
  '/teach/settings/export': '数据导出' }
for (const [path, t] of Object.entries(TITLES)) {
  await p.goto(BASE + path); await p.waitForTimeout(900)
  ok(await p.title() === `${t} · 课程辅导`, `${path} 的标题为“${await p.title()}”`)
}
await p.screenshot({ path: `${out}/02-export.png`, fullPage: true })
// 没有课程时，设置与学生下的分页仍在
ok(await p.getByText('教师账号', { exact: true }).count() > 0, '没有课程时数据导出页缺少设置分页')
await p.goto(BASE + '/teach/students'); await p.waitForTimeout(900)
ok(await p.getByText('账号', { exact: true }).count() > 0, '没有课程时学生页缺少分页')
await p.screenshot({ path: `${out}/02b-students.png` })
await p.goto(BASE + '/teach/nothing'); await p.waitForTimeout(900)
ok((await p.locator('#main h1').innerText()) === '页面不存在', '登录后 404 页不在外壳里')
await p.screenshot({ path: `${out}/03-404-teacher.png` })
await p.goto(BASE + '/teach'); await p.waitForTimeout(900)
await p.context().setOffline(true)
await p.evaluate(() => window.dispatchEvent(new Event('offline'))); await p.waitForTimeout(400)
ok((await p.locator('.ob').innerText()).includes('网络已断开'), '断网时没有提示')
await p.screenshot({ path: `${out}/04-offline.png` })
await p.context().setOffline(false)
await p.evaluate(() => window.dispatchEvent(new Event('online'))); await p.waitForTimeout(400)
ok((await p.locator('.ob').innerText()).includes('网络已恢复'), '恢复后没有提示')
await p.screenshot({ path: `${out}/05-online.png` })
await p.waitForTimeout(2600)
ok(!(await p.locator('.ob').count()), '“网络已恢复”没有收起')
// 登录失效：清掉会话 cookie 后再操作
await p.context().clearCookies()
await p.goto(BASE + '/teach/courses'); await p.waitForTimeout(1200)
ok(new URL(p.url()).pathname === '/login', `会话失效后没有回到登录页：${p.url()}`)
await p.context().close()

// 4. 学生：标题
p = await ctx(390)
await login(p, SL, SC)
await p.goto(BASE + '/learn'); await p.waitForTimeout(900)
ok(await p.title() === '对话 · 课程辅导', `学生对话页标题为“${await p.title()}”`)
await p.goto(BASE + '/learn/progress'); await p.waitForTimeout(900)
ok(await p.title() === '学习进度 · 课程辅导', `学习进度标题为“${await p.title()}”`)
await p.goto(BASE + '/learn/x/y'); await p.waitForTimeout(900)
await p.screenshot({ path: `${out}/06-404-student-390.png` })
await p.context().close()

await b.close()
console.log('断网期间失败的请求：', offlineReq.length, [...new Set(offlineReq)].join(' '))
console.log(errs.length ? errs.join('\n') : '0 条错误、0 条警告')
process.exit(errs.length ? 1 : 0)
