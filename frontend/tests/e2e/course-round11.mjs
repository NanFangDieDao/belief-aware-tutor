// 对抗式审查第 11 轮 U11-03 的界面走查（TC-211）：课程成为单独的入口。
// 教师：导航为 学情 · 对话记录 · 学生 · 课程 · 设置；课程卡片 → 课程详情（概况、讲义、开放给、导师设置、协作教师）；
// 讲义页的返回回到所属课程；旧地址转到新位置；学生页有 名单 · 班级 · 账号，设置有 模型与体检 · 数据导出 · 教师账号。
// 第 12 轮：课程详情改为四个标签（讲义 · 开放给 · 导师设置 · 协作教师）。
// 学生：课程改为“不开放”后，学过的学生还能看旧对话，输入框换成“这门课已经结束”；重新开放后恢复。
// 第二批复测（W11-03～10）：卡片“开放给”与数字间有空格、“这门课已经结束”只出现一处、侧栏不列空对话。
// 用法同 review-round11.mjs：node tests/e2e/course-round11.mjs D/demo.json <截图目录>。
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
async function login(cred) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN' })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => errors.push(`${cred.login_name}: ${e.message}`))
  page.on('console', (m) => { if (m.type() === 'error' && !/401|403/.test(m.text())) errors.push(`${cred.login_name}: ${m.text()}`) })
  await page.goto(demo.base + '/login')
  await page.getByPlaceholder('如 S017').fill(cred.login_name)
  await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
  await page.getByRole('button', { name: '进入' }).click()
  await page.waitForURL((u) => !u.pathname.startsWith('/login'))
  return page
}

// ---------------------------------------------------------------- 教师：导航与课程页
const t = await login(demo.credentials.teacher[0])
const nav = (await t.locator('nav.sb .item').allTextContents()).map((x) => x.trim())
check(nav.join(' ') === '学情 对话记录 学生 课程 设置', `导航不对：${nav.join(' ')}`)
await t.locator('nav.sb .item', { hasText: '课程' }).click()
await t.waitForURL(/\/teach\/courses$/)
const card = t.locator('[data-test=course-card]').first()
await card.waitFor({ timeout: 10000 }).catch(() => errors.push('课程页没有课程卡片'))
check(!(await t.locator('.cs-wrap:not(.shut) .course-switch').count()), '课程页还显示课程切换')   // 第 12 轮起切换框收起而不移除
await t.waitForTimeout(600)
await t.screenshot({ path: `${outDir}/C1-courses.png` })
const cardTxt = (await card.textContent()) || ''
check(!/开放给\d/.test(cardTxt), `“开放给”与数字之间缺空格：${cardTxt}`)
await card.click()
await t.waitForURL(/\/teach\/courses\/\d+$/)
const cid = Number(new URL(t.url()).pathname.split('/').pop())
// 第 12 轮 U12-01：课程详情的分块改为工具栏里的四个标签
await t.getByRole('tablist', { name: '课程' }).waitFor({ timeout: 10000 }).catch(() => {})
const ctabs = (await t.getByRole('tablist', { name: '课程' }).getByRole('tab').allTextContents()).map((x) => x.trim())
check(ctabs.join(' ') === '讲义 开放给 导师设置 协作教师', `课程详情的标签不对：${ctabs.join(' ')}`)
await t.locator('.tabpanel a[href*="/lectures/"]').first().waitFor({ timeout: 10000 }).catch(() => errors.push('讲义标签里没有讲义'))
await t.screenshot({ path: `${outDir}/C2-course-detail.png`, fullPage: true })

// 讲义：从课程进入，返回回到课程；讲义的开放范围默认“随课程”
const lecLink = t.locator('.tabpanel a[href*="/lectures/"]').first()
await lecLink.click()
await t.waitForURL(/\/teach\/courses\/\d+\/lectures\/\d+$/)
const lid = Number(new URL(t.url()).pathname.split('/').pop())
await t.locator('[data-test=scope-line]').waitFor({ timeout: 10000 }).catch(() => errors.push('讲义页没有开放范围那一行'))
const line = (await t.locator('[data-test=scope-line]').textContent().catch(() => '')) || ''
console.log('讲义开放范围：', line.trim())
await t.getByRole('button', { name: /返回|课程/ }).first().click().catch(() => {})
await t.goto(demo.base + `/teach/lectures/${lid}`)
await t.waitForURL((u) => u.pathname === `/teach/courses/${cid}/lectures/${lid}`, { timeout: 10000 }).catch(() => errors.push(`旧讲义地址没有转到课程下：${t.url()}`))
await t.goto(demo.base + '/teach/settings/people')
await t.waitForURL(/\/teach\/students\/accounts$/, { timeout: 10000 }).catch(() => errors.push(`旧账号地址没有转到学生 › 账号：${t.url()}`))

// 学生：名单 · 班级 · 账号
const tabs = (await t.getByRole('tablist', { name: '学生' }).getByRole('tab').allTextContents()).map((x) => x.trim())
check(tabs.join(' ') === '名单 班级 账号', `学生页标签不对：${tabs.join(' ')}`)
await t.screenshot({ path: `${outDir}/C3-accounts.png`, fullPage: true })
await t.getByRole('tab', { name: '班级' }).click()
await t.waitForURL(/\/teach\/students\/groups$/)
await t.screenshot({ path: `${outDir}/C4-groups.png`, fullPage: true })
await t.getByRole('tab', { name: '名单' }).click()
await t.waitForURL(/\/teach\/students$/)
await t.locator('table.data tbody tr').first().waitFor({ timeout: 10000 }).catch(() => errors.push('名单是空的'))

// 设置：模型与体检 · 数据导出 · 教师账号
await t.locator('nav.sb .item', { hasText: '设置' }).click()
await t.waitForURL(/\/teach\/settings\/models$/)
await t.getByRole('tab', { name: '教师账号' }).waitFor({ timeout: 10000 }).catch(() => {})
const stabs = (await t.getByRole('tablist').first().getByRole('tab').allTextContents()).map((x) => x.trim())
check(stabs.join(' ') === '模型与体检 数据导出 教师账号', `设置标签不对：${stabs.join(' ')}`)
await t.locator('[data-test=model-card] [data-test=usage]').first().waitFor({ timeout: 10000 }).catch(() => errors.push('模型卡片没有写哪些课程在用'))
await t.getByRole('tab', { name: '教师账号' }).click()
await t.waitForURL(/\/teach\/settings\/teachers$/)
await t.locator('table.data tbody tr').first().waitFor({ timeout: 10000 }).catch(() => {})
const tRows = await t.locator('table.data tbody tr').count()
check(tRows >= 2, `教师账号只有 ${tRows} 行`)
await t.screenshot({ path: `${outDir}/C5-teachers.png`, fullPage: true })

// ---------------------------------------------------------------- 课程改为“不开放”：学过的学生只读
async function setCourseScope(label) {
  await t.goto(demo.base + `/teach/courses/${cid}#scope`)
  // 第 13 轮 R13-16：左栏就是编辑面，选中即保存
  await t.locator('[data-test=course-scope]').getByRole('radio', { name: label }).click()
  await t.locator('[data-test=scope-status]', { hasText: '已保存' }).waitFor({ timeout: 10000 })
}
await setCourseScope('不开放')
const now = (await t.locator('[data-test=course-scope-line]').textContent()) || ''
check(now.includes('不开放') && (await t.locator('[data-test=course-scope]').getByRole('radio', { name: '不开放' }).getAttribute('aria-checked')) === 'true', `课程开放范围没有变成不开放：${now}`)

const s = await login(demo.credentials.student[0])
await s.waitForURL(/\/learn/)
const conv = s.locator('.conv-link').first()
await conv.waitFor({ timeout: 10000 }).catch(() => errors.push('学过的学生看不到旧对话'))
await conv.click()
await s.waitForURL(/\/learn\/c\/\d+$/)
await s.getByText('这门课已经结束').first().waitFor({ timeout: 10000 }).catch(() => errors.push('已结束的课程没有提示“这门课已经结束”'))
check(!(await s.locator('form.composer textarea').count()), '已结束的课程还能输入')
check(await s.getByText('这门课已经结束').count() === 1, '对话页“这门课已经结束”不止一处（W11-07）')
await s.locator('.msg.tutor').first().waitFor({ timeout: 10000 }).catch(() => errors.push('已结束的课程看不到导师的回复'))
check(await s.getByRole('button', { name: '新对话' }).isDisabled(), '已结束的课程还能新建对话')
await s.screenshot({ path: `${outDir}/C6-student-ended.png` })
await s.goto(demo.base + '/learn')
await s.getByText('这门课已经结束').first().waitFor({ timeout: 10000 })
check(await s.getByText('这门课已经结束').count() === 1, '新对话页“这门课已经结束”不止一处（W11-07）')
check(!(await s.locator('.conv-link', { hasText: '新对话' }).count()), '侧栏列出了空的新对话（W11-06）')
await s.goto(demo.base + '/learn/progress')
await s.getByText('这门课已经结束').first().waitFor({ timeout: 10000 }).catch(() => errors.push('学习进度没有写这门课已经结束'))
check(!(await s.getByRole('button', { name: '练一练' }).count()), '已结束的课程还有“练一练”')

// 重新开放给全体学生：恢复
await setCourseScope('全体学生')
await s.goto(demo.base + '/learn')
await s.locator('form.composer textarea').waitFor({ timeout: 15000 }).catch(() => errors.push('重新开放后输入框没有回来'))
await s.screenshot({ path: `${outDir}/C7-student-open.png` })

await browser.close()
if (errors.length) {
  console.error('问题：\n- ' + errors.join('\n- '))
  process.exit(1)
}
console.log('课程入口走查通过')
