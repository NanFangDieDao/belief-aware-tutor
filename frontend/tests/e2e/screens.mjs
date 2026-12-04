// 界面冒烟与截图（TC-002、012、041、051、052、057 的界面部分）：读取 tools/demo.py 写出的 demo.json，
// 以三种角色登录，逐页打开，检查没有控制台错误，并保存截图。
// 用法：node tests/e2e/screens.mjs <demo.json> <截图目录>；环境变量 SCHEME=dark 时以深色外观截图（DOC-07 2.0：外观随系统）
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const SCHEME = process.env.SCHEME === 'dark' ? 'dark' : 'light'
const results = []

async function session(cred, scale = 2) {
  const browser = await chromium.launch()
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: scale, locale: 'zh-CN', colorScheme: SCHEME })
  const page = await ctx.newPage()
  page.on('console', (m) => {
    // 未登录时 /me 返回 401 属预期
    if (m.type() === 'error' && !(page.url().endsWith('/login') && m.text().includes('401'))) errors.push(`${page.url()}: ${m.text()}`)
  })
  page.on('pageerror', (e) => errors.push(`${page.url()}: ${e.message}`))
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return { browser, page }
}
async function shot(page, name, path, check) {
  if (path) await page.goto(demo.base + path)
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(2200)
  if (check) await check(page)
  await page.screenshot({ path: `${outDir}/${name}.png`, fullPage: false })
  results.push(name)
}

// 登录页
{
  const browser = await chromium.launch()
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: SCHEME })).newPage()
  await page.goto(demo.base + '/login')
  await shot(page, '01-login')
  await browser.close()
}
// 学生端
{
  const { browser, page } = await session(demo.credentials.student[0])
  await shot(page, '02-learn-home', null, async (p) => { await p.getByText('全部单元').waitFor() })
  await shot(page, '03-session', `/learn/session/${demo.sessions[0]}`, async (p) => { await p.locator('.msg.tutor .bubble').first().waitFor() })
  // TC-012：含显式修正的回复在顶部显示“更正”引用块（有旧说法时以删除线显示）
  if (!(await page.locator('.msg.tutor .fix').count())) errors.push('会话页没有显示更正标记')
  // 发送一条消息，截处理卡片
  await page.getByRole('textbox', { name: '消息' }).fill('那为什么文档里说默认值只求值一次？')
  await page.getByRole('button', { name: '发送' }).click()
  await page.locator('.think').waitFor({ timeout: 5000 })
  await page.locator('.think').scrollIntoViewIfNeeded({ timeout: 2000 }).catch(() => {})   // 模拟模型回复很快时卡片可能已收起
  await page.waitForTimeout(400)
  await page.screenshot({ path: `${outDir}/04-thinking.png` })
  results.push('04-thinking')
  await page.locator('.think').waitFor({ state: 'detached', timeout: 60000 })
  // 学生视图不应出现教师端信息
  const html = await page.content()
  for (const w of ['被拦下', '拦截', '压力', '路由']) if (html.includes(w)) errors.push(`学生页面出现教师端信息：${w}`)
  // TC-002：学生打开其他端的路由被送回学习页
  for (const path of ['/teach', '/teach/settings/models', '/admin/models']) {
    await page.goto(demo.base + path)
    await page.waitForURL((u) => u.pathname === '/learn')
  }
  await browser.close()
}
// 教师端
{
  const { browser, page } = await session(demo.credentials.teacher[0])
  await shot(page, '05-dashboard', '/teach', async (p) => { await p.locator('.tile').first().waitFor() })
  // 外观随系统：页面底色与当前外观一致（深色外观下为深色）
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  const dark = bg.match(/\d+/g).slice(0, 3).reduce((a, b) => a + Number(b), 0) < 120
  if (dark !== (SCHEME === 'dark')) errors.push(`页面底色 ${bg} 与外观 ${SCHEME} 不一致`)
  // 导航：边栏可以收起再展开
  await page.getByRole('button', { name: '隐藏边栏' }).click()
  await page.locator('nav.sb').waitFor({ state: 'detached', timeout: 3000 }).catch(() => errors.push('隐藏边栏后边栏仍在'))
  await page.getByRole('button', { name: '显示边栏' }).click()
  await page.locator('nav.sb').waitFor()
  await shot(page, '06-events', '/teach/events')
  await shot(page, '07-replay', `/teach/session/${demo.sessions[0]}`, async (p) => { await p.locator('.turn').first().waitFor() })
  await page.screenshot({ path: `${outDir}/07b-replay-full.png`, fullPage: true })
  const auditBtn = page.locator('.audit-ref button').first()
  if (await auditBtn.count()) {
    await auditBtn.click()
    await page.locator('.audit').waitFor()
    await page.waitForTimeout(1200)
    await page.screenshot({ path: `${outDir}/08-audit.png` })
    results.push('08-audit')
    await page.keyboard.press('Escape')
  }
  await shot(page, '09-sessions', '/teach/sessions')
  await page.goto(demo.base + '/teach/sessions')
  await page.getByRole('tab', { name: '学生' }).click()
  const sid = await page.locator('td a.num').first().getAttribute('href')
  await shot(page, '10-student', sid)
  await shot(page, '11-lectures', '/teach/lectures', async (p) => { await p.locator('.lrow').first().waitFor() })
  await shot(page, '11b-lecture', `/teach/lectures/${demo.lecture_id}`, async (p) => {
    await p.locator('.tile').first().waitFor()
    await p.getByRole('tab', { name: /知识点/ }).click()
    await p.locator('.disc').first().click()
    await p.locator('.tp').first().waitFor()
  })
  await shot(page, '11c-pending', null, async (p) => {
    await p.getByRole('tab', { name: /待确认/ }).click()
    await p.locator('.tp').first().waitFor()
  })
  // 旧的知识库地址重定向到讲义与知识
  await page.goto(demo.base + '/teach/kb')
  await page.waitForURL((u) => u.pathname === '/teach/lectures')
  await browser.close()
}
// 教师端设置（2.0 起原管理端并入教师端；协作教师与原教师同权）
{
  const { browser, page } = await session(demo.credentials.teacher[1])
  await shot(page, '12-models', '/teach/settings/models', async (p) => { await p.locator('.card').first().waitFor() })
  await shot(page, '13-checkup', `/teach/settings/checkups/${demo.checkup_id}`, async (p) => { await p.getByText('三通道画像').waitFor() })
  await page.screenshot({ path: `${outDir}/13b-checkup-full.png`, fullPage: true })
  await shot(page, '14-compare', '/teach/settings/compare')
  await shot(page, '15-course', '/teach/settings', async (p) => { await p.getByText('体检建议').waitFor() })
  await shot(page, '16-people', '/teach/settings/people', async (p) => { await p.getByText('协作教师').first().waitFor() })
  await shot(page, '17-export', '/teach/settings/export')
  // 1.x 管理端地址重定向到教师端设置
  await page.goto(demo.base + '/admin/models')
  await page.waitForURL((u) => u.pathname === '/teach/settings/models')
  await browser.close()
}
// TC-070：只用键盘完成登录；“减少动态效果”设置下页面没有循环动效
{
  const browser = await chromium.launch()
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })
  const page = await ctx.newPage()
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').waitFor()
  await page.evaluate(() => document.activeElement?.blur())
  const cred = demo.credentials.teacher[0]
  let found = false
  for (let i = 0; i < 12 && !found; i++) {
    await page.keyboard.press('Tab')
    found = await page.evaluate(() => document.activeElement?.placeholder === '如 S017')
  }
  if (!found) errors.push('键盘无法聚焦到账号输入框')
  await page.keyboard.type(cred.login_name)
  await page.keyboard.press('Tab')
  await page.keyboard.type(cred.invite_code)
  await page.keyboard.press('Enter')
  await page.waitForURL((u) => u.pathname === '/teach', { timeout: 10000 }).catch(() => errors.push('键盘登录未进入教师端'))
  for (const path of ['/teach', `/teach/session/${demo.sessions[0]}`]) {
    await page.goto(demo.base + path)
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(800)
    const loops = await page.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect?.getTiming().iterations === Infinity).length)
    if (loops) errors.push(`减少动态效果时 ${path} 仍有 ${loops} 个循环动效`)
  }
  await browser.close()
}
// 窄屏
{
  const { browser, page } = await session(demo.credentials.teacher[0])
  await page.setViewportSize({ width: 390, height: 844 })
  await shot(page, '18-dashboard-mobile', '/teach')
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
  if (overflow) errors.push('窄屏下看板出现横向滚动')
  await browser.close()
}

console.log(JSON.stringify({ screenshots: results, errors }, null, 1))
process.exit(errors.length ? 1 : 0)
