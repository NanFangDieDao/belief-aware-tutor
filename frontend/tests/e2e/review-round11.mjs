// 对抗式审查第 11 轮的界面复核（TC-203）。
// U11-01、W11-01/02：教师上传一份多节讲义后停在讲义页不动，每 0.5 秒读一次进度：x/x 至少涨三次、横条变宽、进行中有流动光泽，章节行与“知识点 N”跟着更新，不离开页面就走到完成。
// R11-02、R11-03：一键处理后“讲义这里可能写错了”“这次没处理成”单列；选“按建议改”立即生效；“再处理一次”只跑那几条。
// 用法：先 python tools/demo.py --data D --exit 灌数据，再 python tools/demo.py --data D --serve --mock-delay 0.3,0.8，
// 然后 node tests/e2e/review-round11.mjs D/demo.json <截图目录>。
import { mkdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []

const N = 14
const body = Array.from({ length: N }, (_, i) => `## 第 ${i + 1} 节 ${['列表', '元组', '字典', '集合', '字符串', '切片', '推导式'][i % 7]}${i + 1}\n\n`
  + `这一节讲第 ${i + 1} 个话题。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落，内容只用来测试进度显示。\n`).join('\n')
const file = { name: `进度-${Date.now()}.md`, mimeType: 'text/markdown', buffer: Buffer.from(`# 进度测试讲义\n\n${body}\n<!-- ${Date.now()} -->\n`) }
const marked = { name: `标记-${Date.now()}.md`, mimeType: 'text/markdown',
  buffer: Buffer.from('# 标记讲义\n\n## 庚组【写错】\n\n这一节讲的内容用来测试讲义本身写错的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。\n\n'
    + '## 己组【总漏】\n\n这一节讲的内容用来测试怎么问都漏掉的条目。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。\n'
    + `\n<!-- ${Date.now()} -->\n`) }

const browser = await chromium.launch()
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN' })).newPage()
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) errors.push(m.text()) })
const cred = demo.credentials.teacher[0]
await page.goto(demo.base + '/login')
await page.getByPlaceholder('如 S017').fill(cred.login_name)
await page.getByPlaceholder('XXXX-XXXX').fill(cred.invite_code)
await page.getByRole('button', { name: '进入' }).click()
await page.waitForURL((u) => !u.pathname.startsWith('/login'))

// ---------------------------------------------------------------- U11-01 停在页面上看进度
await page.goto(demo.base + '/teach/lectures')
await page.locator('input[type=file]').setInputFiles(file)
await page.waitForURL((u) => /\/lectures\/\d+$/.test(u.pathname), { timeout: 30000 })
const prog = page.locator('[data-test=import-progress]')
const seen = []
let glossed = false
const live = []
const t0 = Date.now()
while (Date.now() - t0 < 180000) {
  if (await page.locator('.tiles .tile').count()) break             // 导入完成后出现质量摘要（第 13 轮起课程页墨带里也有统计块，只认讲义页的）
  if (await prog.count()) {
    const txt = (await prog.locator('.step .what').textContent().catch(() => '')) || ''
    const num = (await prog.locator('.step .num').textContent().catch(() => '')) || ''
    const m = num.match(/(\d+)\/(\d+)/)
    const w = await prog.locator('.fill').evaluate((el) => el.getBoundingClientRect().width).catch(() => 0)
    if (m) seen.push({ done: Number(m[1]), total: Number(m[2]), w, txt: txt.trim() })
    if (await prog.locator('.fill.moving').count()) glossed = true
    // W11-01：导入中章节行与“知识点 N”跟着整理更新
    const tabTxt = (await page.getByRole('tab', { name: /知识点/ }).textContent().catch(() => '')) || ''
    const nTopic = Number((tabTxt.match(/\d+/) || ['0'])[0])
    const nDone = await page.locator('[data-test=section-row] [data-test=section-done]').count() // 第 12 轮起生效数不再用绿色标签
    if (m && Number(m[1]) < Number(m[2])) live.push({ nTopic, nDone })
    if (seen.length === 6) await page.screenshot({ path: `${outDir}/P1-progress.png` })
  }
  await page.waitForTimeout(500)
}
const dones = [...new Set(seen.map((x) => x.done))]
const rises = dones.filter((d, i) => i && d > dones[i - 1]).length
console.log('进度采样：', seen.map((x) => `${x.done}/${x.total}`).join(' '))
if (rises < 3) errors.push(`停在页面上进度只涨了 ${rises} 次：${dones.join(',')}`)
if (seen.length >= 2 && !(seen[seen.length - 1].w > seen[0].w)) errors.push('横条没有变宽')
if (!glossed) errors.push('进行中的横条没有流动光泽')
if (!seen.some((x) => /刚整理完：/.test(x.txt))) errors.push('没有显示刚整理完哪一节')
if (!live.some((x) => x.nTopic > 0) || !live.some((x) => x.nDone > 0)) errors.push(`导入中章节行与知识点数没有跟着更新：${JSON.stringify(live.slice(-3))}`)
console.log('导入中知识点数：', [...new Set(live.map((x) => x.nTopic))].join(','))
if (!(await page.locator('.tile').count())) errors.push('停在页面上没有等到导入完成')

// ---------------------------------------------------------------- R11-02、R11-03 一键处理的两组
await page.goto(demo.base + '/teach/lectures')
await page.locator('input[type=file]').setInputFiles(marked)
await page.waitForURL((u) => /\/lectures\/\d+$/.test(u.pathname), { timeout: 30000 })
await page.locator('.tile').first().waitFor({ timeout: 180000 })
const scope = page.locator('[data-test=scope-save]')
if (await scope.count()) { await scope.click(); await page.waitForTimeout(500) }
await page.getByRole('tab', { name: /待确认/ }).click()
await page.locator('[data-test=review-start]').click()
const rp = page.locator('[data-test=review-progress]')
await rp.waitFor({ timeout: 20000 }).catch(() => errors.push('一键处理没有显示进度'))
await page.locator('[data-test=review-accept]').waitFor({ timeout: 180000 })
const sus = page.locator('[data-test=review-group-suspect]')
const ret = page.locator('[data-test=review-group-retry]')
if (!(await sus.count())) errors.push('没有“讲义这里可能写错了”一组')
if (!(await ret.count())) errors.push('没有“这次没处理成”一组')
await page.screenshot({ path: `${outDir}/P2-held.png`, fullPage: true })
const nSus = await sus.locator('li').count()
await sus.locator('[data-test=decide-suggested]').first().click()
await page.getByText('已按建议改').first().waitFor({ timeout: 10000 }).catch(() => errors.push('按建议改之后没有提示'))
await page.waitForTimeout(600)
if (await sus.locator('li').count() !== nSus - 1) errors.push('按建议改之后这一条还在')
await page.locator('[data-test=review-accept]').click()
await page.getByText(/条已生效/).first().waitFor({ timeout: 60000 })
await page.waitForTimeout(800)
// 接受之后，两组仍留着，教师接着处理
if (!(await ret.count())) errors.push('接受之后“这次没处理成”不见了')
await ret.locator('[data-test=review-retry]').click()
await page.waitForTimeout(400)
await ret.waitFor({ timeout: 120000 })                                  // 【总漏】怎么问都漏，再处理一次之后仍在这一组
await page.screenshot({ path: `${outDir}/P3-retried.png`, fullPage: true })

await browser.close()
if (errors.length) {
  console.error('发现问题：\n' + errors.map((e) => ' - ' + e).join('\n'))
  process.exit(1)
}
console.log('第 11 轮界面复核通过')
