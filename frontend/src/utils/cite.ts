// 回复正文的切分（DOC-04 6.4 第 3 条、DOC-07 5.0 第 5.3 节）：先区分代码块，再按行认出标题与列表，其余按空行分段；
// 行内认加粗、斜体、行内代码与引用标记【n】（只认本轮引用列表里有的编号，其余按原文显示）。
// 这是一个安全的 Markdown 子集（UX-02）：不认 HTML、链接与图片，结果只交给模板按文字渲染，不用 v-html。
// 公式（R10-08）：$$…$$、\[…\] 为独立公式，$…$、\(…\) 为行内公式，交给 KaTeX 渲染（不信任模式，不认链接与 HTML）。
export interface Cite { n: number; chunk_id: number; lecture: string; section: string; page?: string | null }
export type Seg =
  | { kind: 'text'; text: string }
  | { kind: 'cite'; cite: Cite }
  | { kind: 'code'; text: string }
  | { kind: 'strong'; segs: Seg[] }
  | { kind: 'em'; segs: Seg[] }
  | { kind: 'math'; tex: string }
export type Block =
  | { kind: 'code'; text: string }
  | { kind: 'math'; tex: string }
  | { kind: 'para'; segs: Seg[] }
  | { kind: 'heading'; level: number; segs: Seg[] }
  | { kind: 'list'; ordered: boolean; start: number; items: Seg[][] }

const MARK = /【(\d{1,2})】/g
const HEADING = /^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/
const BULLET = /^\s*[-*+•]\s+(.*)$/
const NUMBERED = /^\s*(\d{1,3})[.)、]\s+(.*)$/
// 加粗只认 **文字**；__文字__ 不认，免得把 __init__ 这类名字当成加粗
const STRONG = /\*\*(?=\S)([\s\S]+?)(?<=\S)\*\*/
// 斜体只认 *文字*，两侧不能紧挨字母数字，免得把 a*b*c、*args 这类代码当成斜体；下划线斜体不认（snake_case）
const EM = /(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?![\w*])/

export function splitCites(text: string, cites: Cite[]): Seg[] {
  const byN = new Map(cites.map((c) => [c.n, c]))
  const out: Seg[] = []
  let last = 0
  for (const m of text.matchAll(MARK)) {
    const c = byN.get(Number(m[1]))
    if (!c) continue
    if (m.index! > last) out.push({ kind: 'text', text: text.slice(last, m.index) })
    out.push({ kind: 'cite', cite: c })
    last = m.index! + m[0].length
  }
  if (last < text.length) out.push({ kind: 'text', text: text.slice(last) })
  return out
}

function emph(text: string, cites: Cite[]): Seg[] {
  const s = STRONG.exec(text)
  const e = EM.exec(text)
  const m = s && (!e || s.index <= e.index) ? s : e
  if (!m) return splitCites(text, cites)
  const inner = m[1]
  return [
    ...(m.index ? splitCites(text.slice(0, m.index), cites) : []),
    m === s ? { kind: 'strong', segs: emph(inner, cites) } : { kind: 'em', segs: splitCites(inner, cites) },
    ...emph(text.slice(m.index + m[0].length), cites),
  ]
}

// 行内公式：\(…\)；或 $…$——紧贴 $ 的两端不是空白，或者里面有 \ ^ _ = 这类公式符号（模型常写“$ F = mg $”）。金额“$5”不算。
const INLINE_MATH = /\\\(([\s\S]+?)\\\)|(?<![\w$\\])\$([^$\n]{1,300}?)\$(?![\w$])/g
// “** 文字 **”星号内侧有空格时也按加粗认（只在里面有汉字时，免得把 a ** b 这类代码当成加粗，R10-05）
const LOOSE_BOLD = /\*\*[ \t\u3000]+([^*\n]*?[\u4e00-\u9fff][^*\n]*?)[ \t\u3000]*\*\*|\*\*([^*\n]*?[\u4e00-\u9fff][^*\n]*?)[ \t\u3000]+\*\*/g

// $…$ 里是不是公式：有 \ ^ _ = 的算；两端不留空格、含字母、不长的算；两侧留空格的短式子（“$ mg $”“$ A $”，
// 不超过 20 字、含字母、没有汉字、不是纯数字或金额）也算（R10S-03）
function isMath(inner: string, dollar: boolean): boolean {
  if (!dollar) return true
  const tight = /^\S/.test(inner) && /\S$/.test(inner)
  if (/[\\^_=]/.test(inner) || (tight && /[a-zA-Z]/.test(inner) && inner.length <= 40)) return true
  const t = inner.trim()
  return t.length > 0 && t.length <= 20 && /[a-zA-Z]/.test(t) && !/[\u4e00-\u9fff]/.test(t) && !/^[\d.,\s]+[kKmMwW]?$/.test(t)
}

function withMath(text: string, cites: Cite[]): Seg[] {
  const out: Seg[] = []
  let last = 0
  for (const m of text.matchAll(INLINE_MATH)) {
    const tex = m[1] ?? m[2]
    if (!tex || !isMath(tex, m[1] === undefined)) continue
    if (m.index! > last) out.push(...emph(text.slice(last, m.index), cites))
    out.push({ kind: 'math', tex: tex.trim() })
    last = m.index! + m[0].length
  }
  if (last < text.length) out.push(...emph(text.slice(last), cites))
  return out
}

/** 行内：先切出行内代码（其中的符号与【n】原样保留），再切出公式，其余认加粗、斜体与引用。 */
export function inline(text: string, cites: Cite[]): Seg[] {
  const out: Seg[] = []
  const parts = text.split(/(`[^`\n]+`)/g)
  for (const p of parts) {
    if (!p) continue
    if (p.length > 2 && p.startsWith('`') && p.endsWith('`')) out.push({ kind: 'code', text: p.slice(1, -1) })
    else out.push(...withMath(p.replace(LOOSE_BOLD, (_m, a, b) => `**${(a ?? b).trim()}**`), cites))
  }
  return out
}

function lines(chunk: string, cites: Cite[], out: Block[]) {
  let para: string[] = []
  let list: { ordered: boolean; start: number; items: string[] } | null = null
  const flushPara = () => { if (para.length) out.push({ kind: 'para', segs: inline(para.join('\n'), cites) }); para = [] }
  const flushList = () => {
    if (list) out.push({ kind: 'list', ordered: list.ordered, start: list.start, items: list.items.map((x) => inline(x, cites)) })
    list = null
  }
  for (const ln of chunk.split('\n')) {
    const h = HEADING.exec(ln)
    const b = BULLET.exec(ln)
    const n = NUMBERED.exec(ln)
    if (h) {
      flushPara(); flushList()
      out.push({ kind: 'heading', level: h[1].length, segs: inline(h[2], cites) })
    } else if (b || n) {
      flushPara()
      const ordered = !!n
      if (!list || list.ordered !== ordered) { flushList(); list = { ordered, start: n ? Number(n[1]) : 1, items: [] } }
      list.items.push(n ? n[2] : b![1])
    } else if (list && /^\s{2,}\S/.test(ln)) {
      list.items[list.items.length - 1] += '\n' + ln.trim()              // 列表项的续行
    } else {
      flushList()
      para.push(ln)
    }
  }
  flushPara(); flushList()
}

/** 按代码围栏切块：围栏内原样保留（其中的【n】不当作引用），围栏外先切出独立公式，再按空行分段、按行认出标题与列表。 */
export function toBlocks(text: string | null | undefined, cites: Cite[]): Block[] {
  const out: Block[] = []
  const parts = (text || '').split(/(```[^\n]*\n[\s\S]*?(?:```|$)|\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\])/g)
  for (const p of parts) {
    if (!p) continue
    if (p.startsWith('```')) {
      out.push({ kind: 'code', text: p.replace(/^```[^\n]*\n/, '').replace(/\n?```\s*$/, '') })
      continue
    }
    if ((p.startsWith('$$') && p.endsWith('$$') && p.length > 4) || (p.startsWith('\\[') && p.endsWith('\\]'))) {
      out.push({ kind: 'math', tex: p.slice(2, -2).trim() })
      continue
    }
    for (const para of p.split(/\n{2,}/)) {
      const t = para.replace(/^\n+|\n+$/g, '')
      if (t.trim()) lines(t, cites, out)
    }
  }
  return out
}

/** 对话列表的分组：今天、本周（7 天内）、更早。 */
export function groupByAge<T extends { last_active_at: string }>(rows: T[], now = new Date()): { label: string; items: T[] }[] {
  const start = new Date(now); start.setHours(0, 0, 0, 0)
  const week = start.getTime() - 6 * 86400000
  const g = [{ label: '今天', items: [] as T[] }, { label: '本周', items: [] as T[] }, { label: '更早', items: [] as T[] }]
  for (const r of rows) {
    const t = new Date(r.last_active_at).getTime()
    g[t >= start.getTime() ? 0 : t >= week ? 1 : 2].items.push(r)
  }
  return g.filter((x) => x.items.length)
}
