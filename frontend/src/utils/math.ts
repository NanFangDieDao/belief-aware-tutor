// 公式渲染（R10-08）：KaTeX 随包离线；不信任模式（不认 \href、\url 与 HTML），出错时按原文显示。
import katex from 'katex'
import 'katex/dist/katex.min.css'

const cache = new Map<string, string>()

export function texHtml(tex: string, display = false): string {
  const key = (display ? 'D' : 'I') + tex
  let html = cache.get(key)
  if (html === undefined) {
    html = katex.renderToString(tex, { displayMode: display, throwOnError: false, trust: false, strict: 'ignore', output: 'htmlAndMathml' })
    if (cache.size > 500) cache.clear()
    cache.set(key, html)
  }
  return html
}
