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
  : x.kind === 'code' ? `<c>${x.text}</c>` : x.kind === 'strong' ? `<b>${flat(x.segs)}</b>` : x.kind === 'math' ? `<m>${x.tex}</m>`
  : `<i>${flat(x.segs)}</i>`).join('')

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

describe('公式与宽松加粗（R10-08、R10-05）', () => {
  it('行内公式：$…$、\\(…\\)，模型常写的“$ F = mg $”也认；金额与代码不当公式', () => {
    expect(flat(inline('重力 $ F = mg $，加速度 $g \\approx 9.8$，另见 \\(v=at\\)', []))).toBe('重力 <m>F = mg</m>，加速度 <m>g \\approx 9.8</m>，另见 <m>v=at</m>')
    expect(flat(inline('票价 $5 和 $10', []))).toBe('票价 $5 和 $10')
    expect(flat(inline('用 `echo $HOME $PATH` 看', []))).toBe('用 <c>echo $HOME $PATH</c> 看')
  })
  it('两侧留空格的短式子也认（R10S-03，服务器复测 P4、B03 原文）', () => {
    const p4 = '对你做受力分析：重力 $ mg $ 向下，支持力 $ N $ 向上。所以支持力 $ N $ 小于重力 $ mg $，只取决于你的质量 $ m $ 和当地重力加速度 $ g $，加速度 $ a $ 向下。'
    expect(flat(inline(p4, []))).toBe('对你做受力分析：重力 <m>mg</m> 向下，支持力 <m>N</m> 向上。所以支持力 <m>N</m> 小于重力 <m>mg</m>，只取决于你的质量 <m>m</m> 和当地重力加速度 <m>g</m>，加速度 <m>a</m> 向下。')
    const b03 = '当一个方阵 $ A $ 对向量做线性变换时……若存在一个非零向量 $ \\mathbf{v} $ 和一个数 $ \\lambda $，那么 $ \\lambda $ 就称为矩阵 $ A $ 的一个特征值。想象矩阵 $ A $ 是一个“变形规则”。'
    expect(flat(inline(b03, []))).toBe('当一个方阵 <m>A</m> 对向量做线性变换时……若存在一个非零向量 <m>\\mathbf{v}</m> 和一个数 <m>\\lambda</m>，那么 <m>\\lambda</m> 就称为矩阵 <m>A</m> 的一个特征值。想象矩阵 <m>A</m> 是一个“变形规则”。')
    expect(flat(inline('买了 $ 5 $ 的东西，又花 $ 12.5 $', []))).toBe('买了 $ 5 $ 的东西，又花 $ 12.5 $')
    expect(flat(inline('$ 这里有汉字 abc $', []))).toBe('$ 这里有汉字 abc $')
  })
  it('独立公式成块', () => {
    const b = toBlocks('先看公式：\n\n$$\nh = \\frac{1}{2} g t^2\n$$\n\n再算。', [])
    expect(b.map((x) => x.kind)).toEqual(['para', 'math', 'para'])
    expect(b[1].kind === 'math' && b[1].tex).toBe('h = \\frac{1}{2} g t^2')
  })
  it('“** 文字 **”也加粗，a ** b 不加粗', () => {
    expect(flat(inline('请** 先用 print 看看 **再改', []))).toBe('请<b>先用 print 看看</b>再改')
    expect(flat(inline('x = a ** b ** c', []))).toBe('x = a ** b ** c')
  })
})
