// 对抗式审查第 6 轮（界面文字与退出登录）：U6-01 主动退出不出任何提示、不拿空课程号取数，真正失效时只提示“请重新登录”；
// U6-02~07 各页不再出现说明书腔、防御式、研究术语的句子。桌面与手机各截一套图。
// 用法：node tests/e2e/review-round6.mjs <demo.json> <截图目录>。需要 tools/demo.py 灌好的演示数据（模拟模型）。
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
const BANNED = ['从讲义出发', '导师先核对', '回答前先运行', '红笔', '欢迎回来', '也可能出错', '5 秒内', '512 MB', '只统计学生的真实使用', '北京时间',
  '匿名账号', '哈希', '系统把每一节', '系统在背后', '不含提示词', '不保存密钥', '系统管理教师登记', 'BCa', '三通道', '语义族', '冻结的规则', '网关优先级',
  '最低优先级', '持有程度', '达到虚线', '拦截漂移', '像是写给 AI', '每次保存生成一个新版本', '供评估分析使用', '登录已过期', '超过一分半',
  '找不到这个对话', '老师还在准备', '以这里为准', '这里纠正一个常见的误解', '请妥善保存', '建完即可使用']

const browser = await chromium.launch()
async function session(cred, opts = { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 }) {
  const ctx = await browser.newContext({ ...opts, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${page.url()}: ${e.message}`))
  await page.goto(demo.base + '/login')
  if (cred) {
    await page.getByPlaceholder('如 S017').fill(cred.login_name)
    await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
    await page.getByRole('button', { name: '进入' }).click()
    await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  }
  return page
}
const settle = async (page, ms = 1200) => { await page.waitForLoadState('networkidle'); await page.waitForTimeout(ms) }
const banned = async (page) => { const t = await page.locator('body').innerText(); return BANNED.filter((x) => t.includes(x)) }
const [T1] = demo.credentials.teacher
const [S1] = demo.credentials.student

// ---------------- 登录页（U6-02）
const lp = await session(null)
await settle(lp)
ok('U6-02 登录页标题', (await lp.locator('h1').innerText()).trim() === '登录')
ok('U6-02 登录页无宣传句', (await banned(lp)).length === 0, (await banned(lp)).join('、'))
await lp.screenshot({ path: `${outDir}/desk-login.png` })
await lp.context().close()

// ---------------- 退出登录（U6-01）
for (const [cred, path] of [[S1, '/learn'], [T1, '/teach'], [T1, '/teach/lectures'], [T1, '/teach/settings']]) {
  const p = await session(cred)
  await p.goto(demo.base + path); await settle(p)
  const bad = []
  p.on('request', (r) => { if (r.url().includes('/undefined')) bad.push(r.url().replace(demo.base, '')) })
  await p.locator('button[aria-haspopup="menu"]').last().click()
  await p.getByRole('menuitem', { name: '退出登录' }).click()
  await p.waitForURL((u) => u.pathname.startsWith('/login')); await settle(p, 1500)
  const toasts = await p.locator('.el-message').count()
  ok(`U6-01 ${path} 退出无提示`, toasts === 0 && bad.length === 0, `toasts=${toasts} ${bad.join(' ')}`)
  await p.context().close()
}
// 真正失效（会话被清掉）时：转到登录页，只提示“请重新登录”
{
  const p = await session(T1)
  await p.goto(demo.base + '/teach'); await settle(p)
  await p.context().clearCookies()
  await p.getByRole('link', { name: '学生' }).first().click()
  await p.waitForURL((u) => u.pathname.startsWith('/login'), { timeout: 10000 }).catch(() => {})
  await settle(p, 800)
  const msgs = await p.locator('.el-message').allInnerTexts()
  ok('U6-01 真正失效只提示请重新登录', p.url().includes('/login') && msgs.length === 1 && msgs[0].includes('请重新登录'), `${p.url()} ${msgs.join('|')}`)
  await p.context().close()
}

// ---------------- 学生端与教师端各页（U6-03~06），桌面与手机
for (const [kind, opts] of [['desk', { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 }], ['phone', devices['iPhone 13']]]) {
  const s = await session(S1, opts)
  for (const [n, u] of [['s-chat', '/learn'], ['s-progress', '/learn/progress']]) {
    await s.goto(demo.base + u); await settle(s)
    const hit = await banned(s)
    ok(`${kind} ${n} 文字`, hit.length === 0, hit.join('、'))
    await s.screenshot({ path: `${outDir}/${kind}-${n}.png`, fullPage: true })
  }
  await s.context().close()
  const t = await session(T1, opts)
  const pages = [['t-insights', '/teach'], ['t-lectures', '/teach/lectures'], ['t-conversations', '/teach/conversations'], ['t-students', '/teach/students'],
    ['t-course', '/teach/settings'], ['t-models', '/teach/settings/models'], ['t-people', '/teach/settings/people'], ['t-export', '/teach/settings/export'],
    ['t-checkup', `/teach/settings/checkups/${demo.checkup_id}`], ['t-compare', '/teach/settings/compare'], ['t-lecture', `/teach/lectures/${demo.lecture_id}`]]
  for (const [n, u] of pages) {
    await t.goto(demo.base + u); await settle(t)
    const hit = await banned(t)
    const sub = await t.locator('.page-head p').allInnerTexts()
    ok(`${kind} ${n} 文字`, hit.length === 0 && sub.every((x) => x.length <= 20), [...hit, ...sub.filter((x) => x.length > 20)].join('、'))
    await t.screenshot({ path: `${outDir}/${kind}-${n}.png`, fullPage: true })
  }
  await t.context().close()
}

await browser.close()
console.log(JSON.stringify({ checks, errors }, null, 1))
if (errors.length || Object.values(checks).some((v) => v !== 'ok')) process.exit(1)
