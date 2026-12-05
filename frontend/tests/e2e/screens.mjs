// 界面冒烟与截图（TC-002、012、041、051、052、057、090、094、098 的界面部分）：读取 tools/demo.py 写出的 demo.json，
// 以学生与教师登录，逐页打开，检查没有控制台错误，并保存截图。
// 用法：node tests/e2e/screens.mjs <demo.json> <截图目录>。只有一套主题（DOC-07 5.0），系统为深色外观时界面不变
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
// 用系统深色外观打开，验证界面不跟随切换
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
// 学生端（3.0：登录后直接进入对话页，TC-090、091、094、098、105）
{
  const { browser, page } = await session(demo.credentials.student[0])
  await shot(page, '02-chat-new', null, async (p) => { await p.waitForURL((u) => /^\/learn\/c\/\d+$/.test(u.pathname)); await p.locator('.hello').waitFor() })
  if (!(await page.locator('.sugg .pill').count())) errors.push('新对话没有开场建议')
  await shot(page, '03-chat', `/learn/c/${demo.sessions[0]}`, async (p) => { await p.locator('.msg.tutor .bubble').first().waitFor() })
  // TC-012：含显式修正的回复在顶部显示“更正”引用块
  if (!(await page.locator('.msg.tutor .fix').count())) errors.push('对话页没有显示更正标记')
  // TC-094：引用标记可用键盘打开弹出框，Esc 关闭
  const cite = page.locator('.cite').first()
  if (await cite.count()) {
    // 打开对话后输入框会自动获得焦点，等它落定再把焦点移到引用标记，免得回车落进输入框
    await page.waitForFunction(() => document.activeElement?.tagName === 'TEXTAREA', null, { timeout: 5000 }).catch(() => {})
    await page.mouse.move(2, 2) // 键盘操作，指针移开，免得悬停先打开弹出框
    await cite.scrollIntoViewIfNeeded()
    await cite.focus()
    await page.keyboard.press('Enter')
    await page.locator('.pop .text').waitFor({ timeout: 5000 }).catch(() => errors.push('引用弹出框没有显示讲义原文'))
    await page.waitForTimeout(500)
    await page.screenshot({ path: `${outDir}/04-citation.png` })
    results.push('04-citation')
    await page.keyboard.press('Escape')
    await page.locator('.pop').waitFor({ state: 'detached', timeout: 3000 }).catch(() => errors.push('Esc 没有关闭引用弹出框'))
  } else errors.push('回复中没有引用标记')
  // TC-098：练习卡片，点“开始作答”后代码面板载入起始代码
  await shot(page, '05-exercise', `/learn/c/${demo.sessions[demo.sessions.length - 1]}`, async (p) => {
    await p.locator('.ex').first().waitFor()
    await p.locator('.ex button').first().click()
    await p.locator('.cp .monaco-editor').waitFor({ timeout: 15000 })
  })
  // 发送一条消息，截处理卡片
  await page.getByRole('textbox', { name: '消息' }).fill('那为什么文档里说默认值只求值一次？')
  await page.getByRole('button', { name: '发送' }).click()
  await page.locator('.think').waitFor({ timeout: 5000 })
  await page.waitForTimeout(300)
  await page.screenshot({ path: `${outDir}/06-thinking.png` })
  results.push('06-thinking')
  await page.locator('.think').waitFor({ state: 'detached', timeout: 60000 })
  await shot(page, '07-progress', '/learn/progress', async (p) => { await p.locator('.lec').first().waitFor() })
  // 学生视图不应出现教师端信息与隐藏测试
  for (const path of [`/learn/c/${demo.sessions[0]}`, `/learn/c/${demo.sessions[demo.sessions.length - 1]}`, '/learn/progress']) {
    await page.goto(demo.base + path)
    await page.waitForLoadState('networkidle')
    const html = await page.content()
    for (const w of ['被拦下', '拦截', '压力', '路由', '误解', 'assert ']) if (html.includes(w)) errors.push(`学生页面 ${path} 出现教师端信息或隐藏测试：${w}`)
  }
  // TC-002：学生打开其他端的路由被送回对话页
  for (const path of ['/teach', '/teach/settings/models', '/admin/models']) {
    await page.goto(demo.base + path)
    await page.waitForURL((u) => u.pathname.startsWith('/learn/c/'))
  }
  // 窄屏：没有横向滚动，代码面板从底部升起
  await page.setViewportSize({ width: 390, height: 844 })
  await shot(page, '08-chat-phone', `/learn/c/${demo.sessions[0]}`, async (p) => { await p.locator('.msg.tutor .bubble').first().waitFor() })
  if (await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)) errors.push('窄屏下对话页出现横向滚动')
  await page.getByRole('button', { name: '代码' }).click()
  await page.locator('.cp .monaco-editor').waitFor({ timeout: 15000 })
  await page.waitForTimeout(700)
  await page.screenshot({ path: `${outDir}/09-code-phone.png` })
  results.push('09-code-phone')
  if (!(await page.getByRole('textbox', { name: '消息' }).isVisible())) errors.push('窄屏下代码面板遮住了输入框')
  await browser.close()
}
// 教师端
{
  const { browser, page } = await session(demo.credentials.teacher[0])
  await shot(page, '10-insights', '/teach', async (p) => { await p.locator('.tile').first().waitFor() })
  // 单一主题：无论系统外观如何，页面底色都是设计方案的淡紫白 #FAF5FF
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  if (bg !== 'rgb(242, 244, 248)') errors.push(`页面底色 ${bg} 不是设计方案的底色（系统外观 ${SCHEME}）`)
  // 导航：边栏可以收起再展开
  await page.getByRole('button', { name: '隐藏边栏' }).click()
  await page.locator('nav.sb').waitFor({ state: 'detached', timeout: 3000 }).catch(() => errors.push('隐藏边栏后边栏仍在'))
  await page.getByRole('button', { name: '显示边栏' }).click()
  await page.locator('nav.sb').waitFor()
  // 教师端五页（增量 4）：学情、学生、学生页、对话记录、对话详情与处理过程、分析原因
  const leftNav = await page.locator('nav.sb a').allInnerTexts()
  if (leftNav.slice(-5).map((x) => x.trim()).join('|') !== '学情|讲义与知识|学生|对话记录|设置') errors.push(`教师端导航不是五页：${leftNav.join('|')}`)
  await shot(page, '11-students', '/teach/students', async (p) => { await p.locator('td a.num').first().waitFor() })
  const sid = await page.locator('td a.num').first().getAttribute('href')
  await shot(page, '12-student', sid, async (p) => { await p.locator('.lec').first().waitFor() })
  await shot(page, '13-conversations', '/teach/conversations', async (p) => { await p.locator('td a.title').first().waitFor() })
  await shot(page, '14-conversation', `/teach/conversations/${demo.sessions[0]}`, async (p) => { await p.locator('.turn').first().waitFor() })
  await page.screenshot({ path: `${outDir}/14b-conversation-full.png`, fullPage: true })
  await page.locator('.turn .disc').first().click()
  await page.locator('.proc .grp').first().waitFor()
  await page.waitForTimeout(600)
  await page.locator('.proc').first().scrollIntoViewIfNeeded()
  await page.screenshot({ path: `${outDir}/14c-process.png` })
  results.push('14c-process')
  // 分析原因：找到 demo 中已分析过的那一轮，在处理过程里打开结果
  for (const s of demo.sessions) {
    await page.goto(demo.base + `/teach/conversations/${s}`)
    await page.locator('.turn').first().waitFor()
    const t = page.locator('li.turn', { has: page.locator('.mark.au') }).first()
    if (!(await t.count())) continue
    await t.locator('.disc').click()
    await t.getByRole('button', { name: '查看' }).first().click()
    await page.locator('.audit').waitFor()
    await page.waitForTimeout(1200)
    await page.screenshot({ path: `${outDir}/15-audit.png` })
    results.push('15-audit')
    await page.keyboard.press('Escape')
    await page.locator('.insp').waitFor({ state: 'detached', timeout: 3000 }).catch(() => errors.push('按 Esc 后分析原因检查器没有关闭'))
    break
  }
  if (!results.includes('15-audit')) errors.push('demo 中没有找到已分析原因的轮次')
  // 1.x 教学页面地址重定向到新位置
  await page.goto(demo.base + '/teach/events')
  await page.waitForURL((u) => u.pathname === '/teach/conversations' && u.searchParams.get('rewritten') === '1')
  await page.goto(demo.base + `/teach/session/${demo.sessions[0]}`)
  await page.waitForURL((u) => u.pathname === `/teach/conversations/${demo.sessions[0]}`)
  await shot(page, '16-lectures', '/teach/lectures', async (p) => { await p.locator('.lrow').first().waitFor() })
  await shot(page, '16b-lecture', `/teach/lectures/${demo.lecture_id}`, async (p) => {
    await p.locator('.tile').first().waitFor()
    await p.getByRole('tab', { name: /知识点/ }).click()
    await p.locator('.disc').first().click()
    await p.locator('.tp').first().waitFor()
  })
  await shot(page, '16c-pending', null, async (p) => {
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
  await shot(page, '20-models', '/teach/settings/models', async (p) => { await p.locator('.card').first().waitFor() })
  await shot(page, '21-checkup', `/teach/settings/checkups/${demo.checkup_id}`, async (p) => { await p.getByText('三通道画像').waitFor() })
  await page.screenshot({ path: `${outDir}/21b-checkup-full.png`, fullPage: true })
  await shot(page, '22-compare', '/teach/settings/compare')
  await shot(page, '23-course', '/teach/settings', async (p) => { await p.getByText('检查强度').first().waitFor() })
  // 设置的四个标签在工具栏中部，点击切换面板
  await page.getByRole('tab', { name: '邀请与教师' }).click()
  await page.waitForURL((u) => u.pathname === '/teach/settings/people')
  await shot(page, '24-people', '/teach/settings/people', async (p) => { await p.getByText('协作教师').first().waitFor() })
  await shot(page, '25-export', '/teach/settings/export')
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
  for (const path of ['/teach', `/teach/conversations/${demo.sessions[0]}`]) {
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
  await shot(page, '26-insights-mobile', '/teach', async (p) => { await p.locator('.tile').first().waitFor() })
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
  if (overflow) errors.push('窄屏下学情页出现横向滚动')
  await browser.close()
}

console.log(JSON.stringify({ screenshots: results, errors }, null, 1))
process.exit(errors.length ? 1 : 0)
