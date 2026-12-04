import { describe, expect, it } from 'vitest'
import { groupByAge, splitCites, toBlocks } from '@/utils/cite'

const C = [{ n: 1, chunk_id: 11, lecture: '讲义', section: '默认参数' }, { n: 2, chunk_id: 12, lecture: '讲义', section: '列表' }]

describe('引用标记的解析', () => {
  it('只把本轮引用列表里的编号切成上标', () => {
    const s = splitCites('默认值只求值一次【1】，列表是可变的【2】。另见【9】', C)
    expect(s.map((x) => (x.kind === 'cite' ? `#${x.cite.n}` : x.text))).toEqual(['默认值只求值一次', '#1', '，列表是可变的', '#2', '。另见【9】'])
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

describe('对话列表分组', () => {
  it('分为今天、本周与更早，空组不出现', () => {
    const now = new Date('2026-12-04T15:00:00')
    const rows = [{ id: 1, last_active_at: '2026-12-04T09:00:00' }, { id: 2, last_active_at: '2026-12-01T09:00:00' },
      { id: 3, last_active_at: '2026-11-01T09:00:00' }, { id: 4, last_active_at: '2026-12-04T01:00:00' }]
    expect(groupByAge(rows, now).map((g) => [g.label, g.items.map((r) => r.id)])).toEqual([['今天', [1, 4]], ['本周', [2]], ['更早', [3]]])
    expect(groupByAge([rows[2]], now).map((g) => g.label)).toEqual(['更早'])
  })
})
