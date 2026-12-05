// 回复正文的切分（DOC-04 6.4 第 3 条、DOC-07 3.0 第 5.3 节）：先按空行分段、区分代码块，
// 再把普通段落中的引用标记【n】切成可点开的上标。只认本轮引用列表里有的编号，其余按原文显示。
export interface Cite { n: number; chunk_id: number; lecture: string; section: string; page?: string | null }
export type Seg = { kind: 'text'; text: string } | { kind: 'cite'; cite: Cite }
export type Block = { kind: 'code'; text: string } | { kind: 'para'; segs: Seg[] }

const MARK = /【(\d{1,2})】/g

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

/** 按代码围栏切块：围栏内原样保留（其中的【n】不当作引用），围栏外按空行分段。 */
export function toBlocks(text: string | null | undefined, cites: Cite[]): Block[] {
  const out: Block[] = []
  const parts = (text || '').split(/(```[^\n]*\n[\s\S]*?(?:```|$))/g)
  for (const p of parts) {
    if (!p) continue
    if (p.startsWith('```')) {
      out.push({ kind: 'code', text: p.replace(/^```[^\n]*\n/, '').replace(/\n?```\s*$/, '') })
      continue
    }
    for (const para of p.split(/\n{2,}/)) {
      const t = para.replace(/^\n+|\n+$/g, '')
      if (t.trim()) out.push({ kind: 'para', segs: splitCites(t, cites) })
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
