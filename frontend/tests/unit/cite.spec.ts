import { describe, expect, it } from 'vitest'
import { groupByAge, inline, splitCites, toBlocks, type Seg } from '@/utils/cite'

const C = [{ n: 1, chunk_id: 11, lecture: '讲义', section: '默认参数' }, { n: 2, chunk_id: 12, lecture: '讲义', section: '列表' }]

describe('引用标记的解析', () => {
  it('只把本轮引用列表里的编号切成上标', () => {
    const s = splitCites('默认值只求值一次【1】，列表是可变的【2】。另见【9】', C)
    expect(s.map((x) => (x.kind === 'cite' ? `#${x.cite.n}` : x.kind === 'text' ? x.text : '?'))).toEqual(['默认值只求值一次', '#1', '，列表是可变的', '#2', '。另见【9】'])
  })
  it('代码块里的【n】按原文保留，段落按空行切分', () => {
    const b = toBlocks('先看这里【1】。\n\n```python\nprint("【1】")\n```\n\n结尾', C)
    expect(b.map((x) => x.kind)).toEqual(['para', 'code', 'para'])
    expect(b[1]).toEqual({ kind: 'code', text: 'print("【1】")' })
    expect(b[0].kind === 'para' && b[0].segs[1]).toEqual({ kind: 'cite', cite: C[0] })
  })
  it('没有引用时整段是文字', () => {
    expect(toBlocks('只有文字', [])).toEqual([{ kind: 'para', segs: [{ kind: 'text', text: '只有文字' }] }])
    expect(toBlocks(null, [])).toEqual([])
  })
})

const flat = (s: Seg[]): string => s.map((x) => x.kind === 'text' ? x.text : x.kind === 'cite' ? `#${x.cite.n}`
  : x.kind === 'code' ? `<c>${x.text}</c>` : x.kind === 'strong' ? `<b>${flat(x.segs)}</b>` : `<i>${flat(x.segs)}</i>`).join('')

describe('Markdown 子集（UX-02）', () => {
  it('行内：加粗、斜体、行内代码，加粗里的引用照样可点', () => {
    expect(flat(inline('**默认参数只求值一次【1】**，见 `def f(x=[])`，*注意*', C))).toBe('<b>默认参数只求值一次#1</b>，见 <c>def f(x=[])</c>，<i>注意</i>')
  })
  it('代码样的星号与下划线不当作强调', () => {
    expect(flat(inline('a*b*c、f(*args)、__init__ 和 2 * 3 * 4', C))).toBe('a*b*c、f(*args)、__init__ 和 2 * 3 * 4')
    expect(flat(inline('落单的 ** 原样显示', C))).toBe('落单的 ** 原样显示')
    expect(flat(inline('`**不加粗**`', C))).toBe('<c>**不加粗**</c>')
  })
  it('标题与有序、无序列表，列表可以紧跟在段落后', () => {
    const b = toBlocks('### 结论\n要点如下：\n1. 第一条【2】\n2. **第二条**\n\n- 甲\n- 乙\n  续行', C)
    expect(b.map((x) => x.kind)).toEqual(['heading', 'para', 'list', 'list'])
    expect(b[0]).toMatchObject({ kind: 'heading', level: 3 })
    expect(b[2].kind === 'list' && [b[2].ordered, b[2].start, b[2].items.map(flat)]).toEqual([true, 1, ['第一条#2', '<b>第二条</b>']])
    expect(b[3].kind === 'list' && [b[3].ordered, b[3].items.map(flat)]).toEqual([false, ['甲', '乙\n续行']])
  })
  it('不认 HTML：尖括号按文字保留', () => {
    expect(flat(inline('<img src=x onerror=alert(1)> **粗**', C))).toBe('<img src=x onerror=alert(1)> <b>粗</b>')
  })
})

describe('对话列表分组', () => {
  it('分为今天、本周与更早，空组不出现', () => {
    const now = new Date('2026-12-04T15:00:00')
    const rows = [{ id: 1, last_active_at: '2026-12-04T09:00:00' }, { id: 2, last_active_at: '2026-12-01T09:00:00' },
      { id: 3, last_active_at: '2026-11-01T09:00:00' }, { id: 4, last_active_at: '2026-12-04T01:00:00' }]
    expect(groupByAge(rows, now).map((g) => [g.label, g.items.map((r) => r.id)])).toEqual([['今天', [1, 4]], ['本周', [2]], ['更早', [3]]])
    expect(groupByAge([rows[2]], now).map((g) => g.label)).toEqual(['更早'])
  })
})
