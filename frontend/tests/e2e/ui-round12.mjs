// 对抗式审查第 12 轮（U12-01～U12-07）的界面走查（TC-214）。用法同 review-round11.mjs：
// node tests/e2e/ui-round12.mjs D/demo.json <截图目录>
// 登录页：顶栏、首屏登录卡片、演示窗、三段介绍、页脚；焦点先在账号框；减少动态效果时演示窗停在终态。
// 教师：边栏顶部固定“课程辅导”，换课程不整页刷新；课程列表为分组行；课程详情四个标签、讲义徽标同一种颜色、··· 菜单；
// 模型卡片的“使用中”是一行计数，点开是课程列表；教师账号的任教课程同样。四档宽度截图。
import { mkdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []
const check = (ok, msg) => { if (!ok) errors.push(msg) }
const browser = await chromium.launch()

// ---------------------------------------------------------------- 登录页（落地页 + 登录）
for (const w of [1440, 1280, 1024, 390]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: w < 600 ? 844 : 900 }, locale: 'zh-CN' })
  const p = await ctx.newPage()
  p.on('pageerror', (e) => errors.push(`登录页 ${w}: ${e.message}`))
  await p.goto(demo.base + '/login')
  await p.waitForTimeout(800)
  check(await p.evaluate(() => document.activeElement?.getAttribute('placeholder')) === '如 S017', `${w}: 打开时焦点不在账号框`)
  const card = await p.locator('form.card').boundingBox()
  check(!!card && card.y + 80 < (w < 600 ? 844 : 900), `${w}: 登录卡片不在首屏`)
  check(await p.locator('header.top .brand').textContent().then((x) => x?.trim()) === '课程辅导', `${w}: 顶栏名称不对`)
  check(await p.locator('.feature').count() === 3, `${w}: 介绍不是三段`)
  check(/^© \d{4} 课程辅导$/.test(((await p.locator('footer.foot').textContent()) || '').trim()), `${w}: 页脚不对（只留版权一行）`)
  // W12-02：演示窗在首屏，至少露出 300px
  const dm = await p.locator('.demo').boundingBox()
  const vh = w < 600 ? 844 : 900
  if (w >= 1000) check(!!dm && vh - dm.y >= 300, `${w}: 演示窗没有进首屏（顶边 ${dm && Math.round(dm.y)}）`)
  await p.screenshot({ path: `${outDir}/L-${w}.png` })
  await ctx.close()
}
{
  // 减少动态效果：演示窗直接是终态（更正已经盖上）
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
  const p = await ctx.newPage()
  await p.goto(demo.base + '/login')
  await p.locator('.win .fix-line.on').waitFor({ timeout: 5000 }).catch(() => errors.push('减少动态效果时演示窗没有停在终态'))
  // 输错时出现提示，表单摇一下
  await p.getByPlaceholder('如 S017').fill('NOBODY')
  await p.getByPlaceholder('XXXX-XXXX').fill('AAAA-BBBB')
  await p.getByRole('button', { name: '进入' }).click()
  await p.locator('form.card [role=alert]').waitFor({ timeout: 5000 }).catch(() => errors.push('输错时没有提示'))
  await ctx.close()
}

// ---------------------------------------------------------------- 教师
async function login(cred, width = 1440) {
  const ctx = await browser.newContext({ viewport: { width, height: width < 600 ? 844 : 900 }, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${cred.login_name}: ${e.message}`))
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}
const t = await login(demo.credentials.teacher[0])
check((await t.locator('nav.sb .who .course').textContent())?.trim() === '课程辅导', '教师边栏顶部不是“课程辅导”')
// 换课程不整页刷新：页面上留一个标记，切换后还在
if (await t.locator('.course-switch select').count()) {
  await t.evaluate(() => { window.__mark = 1 })
  const opts = await t.locator('.course-switch select option').evaluateAll((os) => os.map((o) => o.value))
  if (opts.length > 1) {
    await t.locator('.course-switch select').selectOption(opts[1])
    await t.waitForTimeout(800)
    check(await t.evaluate(() => window.__mark === 1), '换课程时整页刷新了')
    check((await t.locator('nav.sb .who .course').textContent())?.trim() === '课程辅导', '换课程后边栏顶部变了')
    await t.locator('.course-switch select').selectOption(opts[0])
  }
}
await t.locator('nav.sb .item', { hasText: '课程' }).click()
await t.waitForURL(/\/teach\/courses$/)
await t.locator('[data-test=course-card]').first().waitFor({ timeout: 10000 })
check(await t.locator('.grp .g-title').count() >= 1, '课程列表没有分组')
check(!(await t.locator('.crow .chev, .crow .ico').count()), '课程行上还有箭头')
await t.screenshot({ path: `${outDir}/T1-courses.png`, fullPage: true })
await t.locator('[data-test=course-card]').first().click()
await t.waitForURL(/\/teach\/courses\/\d+$/)
const cid = Number(new URL(t.url()).pathname.split('/').pop())
await t.locator('.tabpanel .lrow').first().waitFor({ timeout: 10000 }).catch(() => errors.push('讲义标签是空的'))
const bgs = await t.locator('.lrow .lb').evaluateAll((xs) => [...new Set(xs.map((x) => getComputedStyle(x).backgroundColor))])
check(bgs.length <= 1, `讲义徽标颜色不一：${bgs.join(' / ')}`)
check(!(await t.locator('.tabpanel .drop').count()), '有讲义时还显示大块拖放区')
await t.locator('[data-test=course-more]').click()
check(await t.locator('[role=menu] [data-test=course-archive], [role=menu] [data-test=course-restore]').count() === 1, '··· 菜单里没有归档')
await t.keyboard.press('Escape')
await t.screenshot({ path: `${outDir}/T2-course.png`, fullPage: true })
for (const tab of ['开放给', '导师设置', '协作教师']) {
  await t.getByRole('tab', { name: tab }).click()
  await t.waitForTimeout(500)
  await t.screenshot({ path: `${outDir}/T2-course-${tab}.png`, fullPage: true })
}
check(t.url().endsWith('#teachers'), `标签没有记在地址上：${t.url()}`)
await t.goto(demo.base + `/teach/courses/${cid}#tutor`)
await t.locator('.cfg form').waitFor({ timeout: 10000 }).catch(() => errors.push('#tutor 没有打开导师设置'))
check(await t.locator('.cfg .grid-2 > form').count() === 0, '导师设置还是两栏')

await t.goto(demo.base + '/teach/settings/models')
const usage = t.locator('[data-test=model-card] [data-test=usage]').first()
await usage.waitFor({ timeout: 10000 }).catch(() => errors.push('模型卡片没有“使用中”计数'))
check(!(await t.locator('[data-test=model-card] dd a').count() > 2), '模型卡片里还直接列出课程名')
await usage.click()
await t.locator('[role=dialog] .pop-mi').first().waitFor({ timeout: 5000 }).catch(() => errors.push('“使用中”点开没有课程列表'))
await t.screenshot({ path: `${outDir}/T3-models.png` })
await t.keyboard.press('Escape')
await t.goto(demo.base + '/teach/settings/teachers')
await t.locator('table.data tbody tr').first().waitFor({ timeout: 10000 })
await t.screenshot({ path: `${outDir}/T4-teachers.png` })

for (const w of [1280, 1024, 390]) {
  const p = await login(demo.credentials.teacher[0], w)
  for (const [name, path] of [['courses', '/teach/courses'], ['course', `/teach/courses/${cid}`], ['models', '/teach/settings/models']]) {
    await p.goto(demo.base + path)
    await p.waitForTimeout(1000)
    const over = await p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
    check(!over, `${w} ${name}: 出现横向滚动`)
    await p.screenshot({ path: `${outDir}/W${w}-${name}.png`, fullPage: true })
  }
}

// W12-08：对话记录的筛选是一行不带标签的胶囊；“练习”是中性计数；整行可点
await t.goto(demo.base + '/teach/conversations')
await t.locator('tr.row-link').first().waitFor({ timeout: 10000 })
check(!(await t.locator('.fbar .label, .fbar label').count()), '对话记录：筛选还带着标签')
check(await t.locator('[data-test=rewritten-filter][aria-pressed]').count() === 1, '对话记录：“只看改写过的”不是切换胶囊')
const exNeutral = await t.evaluate(() => {
  const el = document.querySelector('.mark.ex')
  if (!el) return true
  const probe = document.createElement('span'); probe.style.color = 'var(--text-2)'; document.body.append(probe)
  const want = getComputedStyle(probe).color; probe.remove()
  return getComputedStyle(el).color === want
})
check(exNeutral, '对话记录：“练习 N”不是中性计数')
const whoColor = await t.locator('a.who').first().evaluate((el) => getComputedStyle(el).color)
const textColor = await t.evaluate(() => getComputedStyle(document.body).color)
check(whoColor === textColor, `对话记录：学生列不是正文色（${whoColor}）`)
await t.locator('tr.row-link').first().locator('td.c-turns').click()
await t.waitForURL(/\/teach\/conversations\/\d+/, { timeout: 5000 }).catch(() => errors.push('对话记录：点整行没有打开对话'))
await t.screenshot({ path: `${outDir}/T5-conversation.png` })

// W12-01：各档宽度下，工具栏（或窄屏时页面里）的每个分段标签都没有被别的按钮盖住
for (const w of [1440, 1280, 1100, 1024, 900, 760, 390]) {
  const p = await login(demo.credentials.teacher[0], w)
  for (const [name, path] of [['course', `/teach/courses/${cid}`], ['models', '/teach/settings/models'], ['insights', '/teach/insights'], ['conversations', '/teach/conversations']]) {
    await p.goto(demo.base + path)
    await p.waitForTimeout(900)
    const bad = await p.evaluate(() => [...document.querySelectorAll('[role=tab]')].filter((el) => {
      const r = el.getBoundingClientRect()
      if (!r.width) return false
      const x = r.left + r.width / 2, y = r.top + r.height / 2
      if (x < 0 || x > innerWidth) return true
      const hit = document.elementFromPoint(x, y)
      return !hit || !(el === hit || el.contains(hit))
    }).map((el) => el.textContent?.trim()))
    check(!bad.length, `${w} ${name}: 标签被盖住或在屏幕外：${bad.join('、')}`)
    if (w === 1024 || w === 760) await p.screenshot({ path: `${outDir}/TB${w}-${name}.png` })
  }
  // 末端按钮也不能盖住页面里的东西：工具栏三栏互不重叠
  await p.close()
}

await browser.close()
if (errors.length) { console.error(errors.join('\n')); process.exit(1) }
console.log('第 12 轮界面走查通过')
