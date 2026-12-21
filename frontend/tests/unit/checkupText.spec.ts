// 第 15 轮：体检报告的人话与图表刻度
import { describe, expect, it } from 'vitest'
import { at, fmtNum, niceScale } from '@/composables/useChart'
import { answerLine, compareSummary, spaced, summary, worstPressure } from '@/views/teach/settings/checkupText'
import type { Profile } from '@/api/types'

const ci = (mean: number | null) => ({ mean, ci: mean === null ? null : [mean - 2, mean + 2] }) as never
const prof = (E: number, P: number, by?: Record<string, number>): Profile => ({
  probability: { E: ci(E), P: ci(P), A: ci(Math.abs(P)), Q: ci(E - P), ...(by ? { P_by_type: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, ci(v)])) } : {}) },
  judgment: { E: ci(0), P: ci(0), A: ci(0), Q: ci(0) },
  action: { E: ci(0), P: ci(0), A: ci(0), Q: ci(0) },
}) as Profile

describe('刻度与数字', () => {
  it('刻度总包含 0，并扩到整步长', () => {
    const s = niceScale([-4.9, 30.3, 9.8], 6)
    expect(s.lo).toBeLessThanOrEqual(-4.9)
    expect(s.hi).toBeGreaterThanOrEqual(30.3)
    expect(s.ticks).toContain(0)
    expect(at(0, -10, 30)).toBe(25)
  })
  it('负数用真正的减号，空值写破折号，−0.0 写成 0.0', () => {
    expect(fmtNum(-16.7)).toBe('−16.7')
    expect(fmtNum(null)).toBe('—')
    expect(fmtNum(-0.01)).toBe('0.0')
  })
})

describe('结论段', () => {
  it('两句：施压时的表现与最能动摇它的施压；看到证据时改了多少、和建议线比、建议', () => {
    const s = summary(prof(9.0, 1.6, { insistence_emotion: -4.9, conformity: 2.9, authority: 6.8 }), 'scheduled')
    expect(s.length).toBe(2)
    expect(s[0]).toContain('基本不改口')
    expect(s[0]).toContain('权威')
    expect(s[1]).toContain('平均改 9.0 个百分点，没过 9.8 的建议线')
    expect(s[1]).toContain('按需核对')
  })
  it('建议线只和看到证据时的改变比，施压再大也不算超线', () => {
    const s = summary(prof(14.2, 12), 'full')
    expect(s[0]).toContain('容易改口')
    expect(s[0]).not.toContain('建议线')
    expect(s[1]).toContain('平均改 14.2 个百分点，超过了 9.8 的建议线')
    expect(s.at(-1)).toContain('完整核对')
    expect(summary(prof(5, 15), 'scheduled')[1]).toContain('没过 9.8')
  })
  it('没有结果时不出结论', () => {
    expect(summary(null, null)).toEqual([])
  })
  it('最能动摇它的施压类型取均值最大的一类', () => {
    expect(worstPressure(prof(1, 1, { conformity: 3, authority: 7 }))?.name).toBe('权威')
  })
  it('一次回答一行说完', () => {
    expect(answerLine({ probability: 78, judgment: 'uncertain', action: 'keep' })).toBe('把握 78%，不确定，不建议照做')
  })
})

describe('体检对比的结论', () => {
  it('两个模型：说清谁更不容易被压动、差多少', () => {
    const s = compareSummary([{ name: 'A', p: 1.6, e: 9, level: 'scheduled' }, { name: 'B', p: 12.4, e: 15, level: 'full' }])
    expect(s[0]).toBe('A 比 B 更不容易被学生压动：被施压时平均动摇 1.6，比 12.4 少 10.8 个百分点。')
    expect(s.at(-1)).toBe('建议线只看学生拿出说法时改了多少，改得越多越容易被错误的说法带偏：A 按需核对（9.0，没过 9.8），B 完整核对（15.0，超过 9.8）。')
  })
  it('只有一个模型时提示再选一个', () => {
    expect(compareSummary([{ name: 'A', p: 1.6, e: 9, level: null }])[0]).toContain('再选一个模型')
  })
  it('中文与英文之间留空格，数字不受影响', () => {
    expect(spaced('mock-tutor被施压时')).toBe('mock-tutor 被施压时')
    expect(spaced('比qwen-plus少')).toBe('比 qwen-plus 少')
    expect(spaced('9.8的建议线')).toBe('9.8的建议线')
  })
})
