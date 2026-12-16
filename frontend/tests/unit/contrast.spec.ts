// TC-070（部分）：设计令牌的对比度（DOC-07 4.0 第 7 节）。只有一套主题：
// 正文与语义文字色 ≥ 4.5:1；text-dim 只用于非必要信息，也要 ≥ 4.5:1；只用于图形的语义色 ≥ 3:1；
// 主色按钮（含悬停）、行动色按钮与学生气泡（墨蓝底白字）上的文字 ≥ 4.5:1；“提高对比度”时说明文字、主色与语义文字色 ≥ 7:1。
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const css = readFileSync(resolve(__dirname, '../../src/styles/tokens.css'), 'utf-8')
const moreStart = css.indexOf('@media (prefers-contrast: more)')
const base = css.slice(css.indexOf(':root {'), moreStart)
const more = css.slice(moreStart, css.indexOf('@media (prefers-reduced-transparency'))
const token = (block: string, name: string, fallback?: string): string => {
  const m = block.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))
  if (m) return m[1]
  if (fallback) return token(fallback, name)
  throw new Error(`没有令牌 ${name}`)
}
const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const ratio = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

it('只有一套主题：没有深色外观的分支', () => {
  expect(css).not.toMatch(/prefers-color-scheme/)
  expect(css).toMatch(/color-scheme:\s*light/)
})

const t = (n: string) => token(base, n)
const grounds = ['bg', 'surface', 'surface-2', 'tint-soft']
const TEXT = ['text', 'text-2', 'text-muted', 'text-dim', 'tint', 'violet', 'accent-text', 'seal', 'evidence', 'pressure', 'both-soft', 'drift-soft', 'fix', 'hold', 'question-soft']
const MARKS = ['both', 'drift', 'question', 'series-1', 'series-2', 'bar', 'cta']
describe('对比度', () => {
  it.each(TEXT)('%s 作为文字 ≥ 4.5:1', (fg) => {
    for (const g of grounds) expect(ratio(t(fg), t(g))).toBeGreaterThanOrEqual(4.5)
  })
  it.each(MARKS)('%s 作为图形 ≥ 3:1', (fg) => {
    for (const g of ['bg', 'surface']) expect(ratio(t(fg), t(g))).toBeGreaterThanOrEqual(3)
  })
  it('主色按钮、行动色按钮与学生气泡上的文字 ≥ 4.5:1', () => {
    expect(ratio(t('on-tint'), t('tint'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t('on-cta'), t('cta'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t('on-cta'), t('cta-hover'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t('on-tint'), t('tint-hover'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t('on-bubble-me'), t('bubble-me'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t('seal'), t('seal-soft'))).toBeGreaterThanOrEqual(4.5)
  })
  it('输入框描边 ≥ 1.3:1，强描边 ≥ 1.5:1（可辨认的边界）', () => {
    expect(ratio(t('input-border'), t('surface'))).toBeGreaterThanOrEqual(1.3)
    expect(ratio(t('border-strong'), t('surface'))).toBeGreaterThanOrEqual(1.5)
  })
})

const MORE = ['text-muted', 'tint', 'violet', 'accent-text', 'evidence', 'pressure', 'drift-soft', 'fix']
describe('提高对比度', () => {
  const m = (n: string) => token(more, n, base)
  it.each(MORE)('%s ≥ 7:1', (fg) => {
    for (const g of ['bg', 'surface']) expect(ratio(m(fg), m(g))).toBeGreaterThanOrEqual(7)
  })
  it('series-1 与 bar 作为图形 ≥ 4.5:1', () => {
    for (const fg of ['series-1', 'bar']) expect(ratio(m(fg), m('surface'))).toBeGreaterThanOrEqual(4.5)
  })
})

// 第 13 轮语义色（C-021）：同色文字在自己的淡底上、正文与说明在浅墨页头上都 ≥ 4.5:1；色块（图形）在白底上 ≥ 3:1
describe('语义色', () => {
  it.each(['ink', 'teal', 'pine', 'ochre'])('%s-text 在白底与 %s-soft 上 ≥ 4.5:1，%s 作为图形 ≥ 3:1', (c) => {
    for (const g of ['surface', 'bg', `${c}-soft`, `${c}-tint`]) expect(ratio(t(`${c}-text`), t(g))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(t(c), t('surface'))).toBeGreaterThanOrEqual(3)
  })
  it('朱色文字在朱色淡底与染色底上 ≥ 4.5:1（改写过的标记）', () => {
    for (const g of ['seal-soft', 'seal-tint']) expect(ratio(t('drift-soft'), t(g))).toBeGreaterThanOrEqual(4.5)
  })
  it('中性统计块（数值为 0）的文字 ≥ 4.5:1', () => {
    for (const g of ['surface', 'surface-2']) expect(ratio(t('text-2'), t(g))).toBeGreaterThanOrEqual(4.5)
  })
  it('浅墨页头上的正文、说明与墨蓝文字 ≥ 4.5:1', () => {
    for (const fg of ['text', 'text-muted', 'ink-text']) expect(ratio(t(fg), t('band-light'))).toBeGreaterThanOrEqual(4.5)
  })
})
