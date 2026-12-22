// 文字出框扫描（R16-03）：逐页、逐个宽度检查每一段文字（HTML 文字与 SVG <text>）是否在所在卡片之内，
// 并检查页面有没有横向滚动。图表进入视口才画，扫描前先把所有可滚动区域滚到底再滚回顶，等动画结束。
//
// 用法（frontend 目录下，先启动演示环境或测试环境）：
//   BASE=http://127.0.0.1:8765 LOGIN=T01 CODE=XXXX-XXXX node scripts/overflow-scan.mjs <输出目录> "/teach|学情" "/teach/courses/1|课程" ...
// 可选：WIDTHS=1440,1280,1024,390（默认），SHOTS=0 不截图。
// 输出：<输出目录>/report.md（每页每个宽度的结果与问题清单）、<输出目录>/<宽度>-<页名>-<n>.png（每张图表所在卡片的截图）。
// 有问题时退出码为 1。
//
// “卡片”= 文字往上最近的、有底色或边框或阴影的元素（不含页面根背景）。
// 判定：文字的实际范围（按文字节点量，不按元素盒子）超出卡片 1px 以上算“出框”；
// 被祖先 overflow:hidden 截掉且没有省略号的算“被截断”；可横向滚动的表格等（overflow:auto/scroll）不算。
import { mkdirSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const [, , out, ...pages] = process.argv
if (!out || !pages.length) {
  console.error('用法：node scripts/overflow-scan.mjs <输出目录> "/路径|页名" ...')
  process.exit(2)
}
const BASE = process.env.BASE || 'http://127.0.0.1:8765'
const WIDTHS = (process.env.WIDTHS || '1440,1280,1024,390').split(',').map(Number)
const HEIGHT = { 390: 844 }
const SHOTS = process.env.SHOTS !== '0'
mkdirSync(out, { recursive: true })

async function settle(p) {
  await p.evaluate(async () => {
    const wait = (ms) => new Promise((r) => setTimeout(r, ms))
    const boxes = [document.scrollingElement, ...document.querySelectorAll('*')].filter((el) => {
      if (!el) return false
      const s = getComputedStyle(el)
      return el === document.scrollingElement || (/(auto|scroll)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 4)
    })
    for (const el of boxes) {
      for (let y = 0; y <= el.scrollHeight; y += Math.max(200, el.clientHeight * 0.6)) { el.scrollTop = y; await wait(120) }
      el.scrollTop = 0
    }
    await wait(1400)                                // 图表长出与数值淡入
  })
}

function scan() {
  const solid = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return false; const a = m[1].split(',').map((x) => parseFloat(x)); return a.length < 4 || a[3] > 0.02 }
  const isCard = (el) => {
    if (!el || el === document.body || el === document.documentElement) return false
    const s = getComputedStyle(el)
    if (el.clientWidth < 40 || el.clientHeight < 16 || /^(TR|TBODY|THEAD|TD|TH)$/.test(el.tagName)) return false   // 线、点、表格行的悬停底色不是卡片
    if (s.position === 'fixed' && el.clientWidth >= window.innerWidth - 2) return false
    const border = ['Top', 'Right', 'Bottom', 'Left'].every((k) => parseFloat(s[`border${k}Width`]) > 0 && solid(s[`border${k}Color`]))
    return solid(s.backgroundColor) || border || (s.boxShadow && s.boxShadow !== 'none')
  }
  const hidden = (el) => {
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      const s = getComputedStyle(e)
      if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) < 0.05) return true
      if (s.clip !== 'auto' && s.position === 'absolute') return true            // 只给读屏的文字
      if (e.getAttribute('aria-hidden') === 'true' && e.closest('[role="tooltip"]')) return true
    }
    return false
  }
  const name = (el) => {
    const parts = []
    for (let e = el; e && parts.length < 4 && e !== document.body; e = e.parentElement) {
      const c = [...e.classList].filter((x) => !/^(in|on|focus)$/.test(x)).slice(0, 2).join('.')
      parts.unshift(e.tagName.toLowerCase() + (c ? '.' + c : ''))
    }
    return parts.join(' > ')
  }
  const issues = []
  let count = 0
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
  })
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement
    if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|OPTION)$/.test(el.tagName) || hidden(el)) continue
    const r = document.createRange(); r.selectNodeContents(n)
    const rects = [...r.getClientRects()].filter((x) => x.width > 0.5 && x.height > 0.5)
    if (!rects.length) continue
    count++
    const box = { l: Math.min(...rects.map((x) => x.left)), r: Math.max(...rects.map((x) => x.right)),
                  t: Math.min(...rects.map((x) => x.top)), b: Math.max(...rects.map((x) => x.bottom)) }
    let card = null, clip = null
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e)
      if (!(e instanceof SVGElement) || e instanceof SVGSVGElement) {
        if (!clip && /(hidden|clip)/.test(s.overflowX + s.overflowY) && !(e instanceof SVGSVGElement)) clip = e
        if (/(auto|scroll)/.test(s.overflowX)) { card = null; clip = 'scroll'; break }
      }
      if (e !== el && isCard(e)) { card = e; break }
    }
    if (clip === 'scroll') continue
    const text = n.nodeValue.trim().slice(0, 40)
    if (card) {
      const c = card.getBoundingClientRect()
      const over = Math.max(c.left - box.l, box.r - c.right, c.top - box.t, box.b - c.bottom)
      if (over > 1 && (!clip || !card.contains(clip) || clip === card)) {
        issues.push({ kind: '出框', text, over: Math.round(over), where: name(el), card: name(card) })
        continue
      }
    }
    if (clip && clip !== 'scroll') {
      const c = clip.getBoundingClientRect()
      const over = Math.max(c.left - box.l, box.r - c.right)
      const ell = getComputedStyle(clip).textOverflow === 'ellipsis' || getComputedStyle(el).textOverflow === 'ellipsis' ||
        parseInt(getComputedStyle(clip).webkitLineClamp || getComputedStyle(el).webkitLineClamp || '0') > 0
      if (over > 1 && !ell) issues.push({ kind: '被截断', text, over: Math.round(over), where: name(el), card: name(clip) })
    }
  }
  const sw = document.scrollingElement.scrollWidth
  if (sw > window.innerWidth + 1) issues.push({ kind: '页面横向滚动', text: `${sw}px > ${window.innerWidth}px`, over: sw - window.innerWidth, where: 'document', card: '' })
  return { count, issues }
}

const b = await chromium.launch()
const lines = ['# 文字出框扫描', '', `- 地址：${BASE}`, `- 宽度：${WIDTHS.join('、')}`, `- 时间：${new Date().toISOString()}`, '']
const table = ['| 页面 | 宽度 | 文字段数 | 问题数 |', '|---|---|---|---|']
const details = []
let total = 0
for (const w of WIDTHS) {
  const ctx = await b.newContext({ viewport: { width: w, height: HEIGHT[w] || 900 }, locale: 'zh-CN', deviceScaleFactor: SHOTS ? 2 : 1 })
  const p = await ctx.newPage()
  await p.goto(BASE + '/login')
  const ok = await p.evaluate(async ([n, c]) => (await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' }, body: JSON.stringify({ login_name: n, invite_code: c }) })).ok, [process.env.LOGIN, process.env.CODE])
  if (!ok) { console.error('登录失败'); process.exit(2) }
  for (const spec of pages) {
    const [path, label] = spec.split('|')
    const nm = label || path
    await p.goto(BASE + path); await p.waitForTimeout(1500)
    await settle(p)
    const { count, issues } = await p.evaluate(scan)
    total += issues.length
    table.push(`| ${nm} | ${w} | ${count} | ${issues.length} |`)
    for (const it of issues) details.push(`| ${nm} | ${w} | ${it.kind} | ${it.text.replace(/\|/g, '｜')} | ${it.over}px | \`${it.where}\` | \`${it.card}\` |`)
    if (SHOTS) {                                    // 每张图表所在的卡片各截一张（同一张卡片只截一次）
      const n = await p.evaluate(() => {
        const cards = []
        for (const c of document.querySelectorAll('.bars, .db, .forest, .mt')) {
          const card = c.closest('.panel, .surface, [class*="card"]') || c
          if (!cards.includes(card) && card.getBoundingClientRect().height > 0) cards.push(card)
        }
        cards.forEach((c, i) => c.setAttribute('data-scan-shot', String(i)))
        return cards.length
      })
      for (let i = 0; i < n; i++) {
        const target = p.locator(`[data-scan-shot="${i}"]`)
        try { await target.scrollIntoViewIfNeeded(); await p.waitForTimeout(250); await target.screenshot({ path: `${out}/${w}-${nm}-${i + 1}.png` }) } catch { /* 不可见的图表跳过 */ }
      }
    }
    console.log(`${nm} @${w}: ${count} 段文字，${issues.length} 处问题`)
  }
  await ctx.close()
}
await b.close()
lines.push(...table, '', total ? '## 问题清单' : '## 没有发现出框、截断或横向滚动', '')
if (total) lines.push('| 页面 | 宽度 | 类型 | 文字 | 超出 | 位置 | 所在卡片 |', '|---|---|---|---|---|---|---|', ...details)
writeFileSync(`${out}/report.md`, lines.join('\n') + '\n')
console.log(`共 ${total} 处问题，报告：${out}/report.md`)
process.exit(total ? 1 : 0)
