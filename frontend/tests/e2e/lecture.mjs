// 讲义导入的界面流程（DOC-04 6.5；TC-075、080、081 的界面部分）：教师上传一份 Markdown 讲义，等待导入完成，选开放给谁，
// 在“待确认”里确认一条说法，再一键处理其余的并接受（N8-07）；再在“章节”里把一节拆开并应用（N8-04）。读取 tools/demo.py 写出的 demo.json。
// 用法：node tests/e2e/lecture.mjs <demo.json> <截图目录>
import { mkdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const [, , demoPath, outDir = 'screenshots'] = process.argv
const demo = JSON.parse(readFileSync(demoPath, 'utf-8'))
mkdirSync(outDir, { recursive: true })
const errors = []

const file = { name: `列表与字典-${Date.now()}.md`, mimeType: 'text/markdown', buffer: Buffer.from('# 第 5 章 容器\n\n## 5.1 列表\n\n列表是可变序列。可以用 append 在末尾添加元素。切片会得到一个新的列表。\n\n## 5.2 字典\n\n字典按键存取值。键必须是可哈希的对象。从 Python 3.7 起字典保持插入顺序。\n\n<!-- ' + Date.now() + ' -->\n') }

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

await page.goto(demo.base + '/teach/lectures')
await page.locator('input[type=file]').setInputFiles(file)
await page.waitForURL((u) => /\/teach\/lectures\/\d+$/.test(u.pathname), { timeout: 30000 })
await page.screenshot({ path: `${outDir}/L1-importing.png` })
await page.locator('.tile').first().waitFor({ timeout: 120000 })                // 导入完成后出现质量摘要
// 新讲义默认不开放（N8-05）：导入完成后页首问开放给谁，选“全体学生”保存
await page.locator('[data-test=scope-panel]').waitFor({ timeout: 10000 })
await page.screenshot({ path: `${outDir}/L1b-scope.png` })
await page.locator('[data-test=scope-save]').click()
await page.locator('[data-test=scope-line]').waitFor({ timeout: 10000 })
if (!(await page.locator('[data-test=scope-line]').textContent()).includes('全体学生')) errors.push('保存后没有显示开放给全体学生')
await page.getByRole('tab', { name: /待确认/ }).click()
const confirm = page.getByRole('button', { name: '确认', exact: true }).first()
await confirm.waitFor({ timeout: 10000 })
const before = await page.getByRole('button', { name: '确认', exact: true }).count()
await confirm.click()
await page.getByText('已确认', { exact: true }).first().waitFor({ timeout: 10000 })
await page.waitForTimeout(600)
const after = await page.getByRole('button', { name: '确认', exact: true }).count()
if (after >= before) errors.push(`确认后待确认条目没有减少：${before} → ${after}`)
await page.screenshot({ path: `${outDir}/L2-confirmed.png` })

// 一键处理（N8-07）：模型给出处理意见，过目后接受
const left0 = await page.getByRole('button', { name: '确认', exact: true }).count()
await page.locator('[data-test=review-start]').click()
await page.locator('[data-test=review-accept]').waitFor({ timeout: 120000 })
await page.waitForTimeout(700)
// R8-05：处理意见打开时下面的待确认列表收起；每条可看原文
if (await page.getByRole('button', { name: '确认', exact: true }).count()) errors.push('处理意见打开时待确认列表没有收起')
const quote = page.locator('[data-test=claim-review] [data-test=source-quote] button').first()
if (await quote.count()) { await quote.click(); await page.waitForTimeout(300) } else errors.push('处理意见没有原文')
await page.screenshot({ path: `${outDir}/L2b-review.png`, fullPage: true })
await page.locator('[data-test=review-accept]').click()
await page.getByText(/条已生效/).first().waitFor({ timeout: 10000 })
await page.waitForTimeout(900)
const left1 = await page.getByRole('button', { name: '确认', exact: true }).count()
if (left1 >= left0) errors.push(`接受处理意见后待确认没有减少：${left0} → ${left1}`)
await page.screenshot({ path: `${outDir}/L2c-reviewed.png` })

// 调整切分（N8-04）：两小节合成了一节，用“拆开…”在“5.2 字典”前拆开，应用后生成新版本
await page.getByRole('tab', { name: /章节/ }).click()
const rows0 = await page.locator('[data-test=section-row]').count()
await page.locator('[data-test=section-more]').first().click()
await page.locator('[data-test=op-split]').click()
await page.locator('[data-test=cut-at]').nth(1).click()
await page.locator('[data-test=adjust-bar]').waitFor()
await page.screenshot({ path: `${outDir}/L3-adjust.png` })
if (await page.locator('[data-test=section-row]').count() !== rows0 + 1) errors.push('拆开后章节数没有加一')
await page.locator('[data-test=apply-layout]').click()
await page.getByText('第 2 版', { exact: false }).first().waitFor({ timeout: 120000 })
await page.locator('.tile').first().waitFor({ timeout: 120000 })
await page.waitForTimeout(800)
const titles = await page.locator('[data-test=section-row] .st-title').allTextContents()
if (!titles.some((t) => t.includes('（续）'))) errors.push(`拆开后的章节标题不对：${titles.join(' / ')}`)
await page.screenshot({ path: `${outDir}/L4-adjusted.png` })
await browser.close()

if (errors.length) { console.error('发现问题：\n' + errors.join('\n')); process.exit(1) }
console.log('讲义导入流程通过')
