// 第 13 轮验收测量：正文内容占宽比例、有色像素比例（审查与开发共用口径）
// 用法：node measure.mjs <base> <role:teacher|student> <login> <code> <宽x高> <路径...>
// 例：node measure.mjs http://127.0.0.1:8765 teacher T01 XXXX-XXXX 1290x800 /teach /teach/courses
// 环境变量 SIDEBAR=0 时先收起边栏（用户常这样用）；宽度只量页面大标题以下的内容
import { createRequire } from 'module'
const require = createRequire(process.cwd() + '/package.json')
const { chromium } = require('playwright')
const [base, , name, code, size, ...paths] = process.argv.slice(2)
const [w, h] = size.split('x').map(Number)
const b = await chromium.launch()
const p = await (await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })).newPage()
await p.goto(base + '/login'); await p.waitForTimeout(800)
await p.evaluate(async ([n, c]) => { await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' }, body: JSON.stringify({ login_name: n, invite_code: c }) }) }, [name, code])
if (process.env.SIDEBAR === '0') await p.evaluate(() => localStorage.setItem('bat.sidebar', '0'))
for (const path of paths) {
  await p.goto(base + path); await p.waitForTimeout(2000)
  // 宽度：main 内可见的“有形”元素（有底色、描边、阴影，或直接含文字）合起来的横向跨度 / main 内容宽度
  const width = await p.evaluate(() => {
    const main = document.querySelector('main') || document.body
    const mr = main.getBoundingClientRect(); const cs = getComputedStyle(main)
    const L = mr.left + parseFloat(cs.paddingLeft), R = mr.right - parseFloat(cs.paddingRight)
    const h1 = main.querySelector('h1'); const top = h1 ? h1.getBoundingClientRect().bottom + 24 : 0
    let lo = Infinity, hi = -Infinity
    for (const el of main.querySelectorAll('*')) {
      const r = el.getBoundingClientRect(); if (r.width < 8 || r.height < 8 || r.top < top || r.top > innerHeight) continue
      const s = getComputedStyle(el); if (s.visibility === 'hidden' || s.opacity === '0') continue
      const boxed = (s.backgroundColor !== 'rgba(0, 0, 0, 0)' && s.backgroundColor !== 'transparent') || parseFloat(s.borderTopWidth) > 0 || s.boxShadow !== 'none'
      const texty = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
      if (!boxed && !texty) continue
      lo = Math.min(lo, r.left); hi = Math.max(hi, r.right)
    }
    return Math.round(100 * (hi - lo) / (R - L))
  })
  const buf = await p.screenshot()
  const color = await p.evaluate(async (b64) => {
    const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode()
    const c = document.createElement('canvas'); c.width = img.width / 4 | 0; c.height = img.height / 4 | 0
    const g = c.getContext('2d'); g.drawImage(img, 0, 0, c.width, c.height)
    const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0
    for (let i = 0; i < d.length; i += 4) {
      const r = d[i] / 255, gg = d[i + 1] / 255, bb = d[i + 2] / 255, mx = Math.max(r, gg, bb), mn = Math.min(r, gg, bb), l = (mx + mn) / 2
      const s = mx === mn ? 0 : (l > 0.5 ? (mx - mn) / (2 - mx - mn) : (mx - mn) / (mx + mn))
      if (s > 0.35 && l > 0.12 && l < 0.88) n++
    }
    return Math.round(1000 * n / (d.length / 4)) / 10
  }, buf.toString('base64'))
  console.log(`${size}\t${path}\t宽度 ${width}%\t有色 ${color}%`)
}
await b.close()
