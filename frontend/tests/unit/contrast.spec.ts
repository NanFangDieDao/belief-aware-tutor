// TC-070（部分）：设计令牌的对比度（DOC-07 2.2 第 7 节）。浅色与深色两套分别检查：
// 正文与语义文字色 ≥ 4.5:1；text-dim 只用于非必要信息，≥ 3:1；只用于图形的语义色 ≥ 3:1；主按钮与学生气泡上的文字 ≥ 4.5:1。
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const css = readFileSync(resolve(__dirname, '../../src/styles/tokens.css'), 'utf-8')
const lightBlock = css.slice(css.indexOf(':root {'), css.indexOf('@media (prefers-color-scheme: dark)'))
const darkStart = css.indexOf('@media (prefers-color-scheme: dark)')
const moreStart = css.indexOf('@media (prefers-contrast: more) {')
const moreDarkStart = css.indexOf('@media (prefers-contrast: more) and (prefers-color-scheme: dark)')
const darkBlock = css.slice(darkStart, moreStart)
const moreLight = css.slice(moreStart, moreDarkStart)
const moreDark = css.slice(moreDarkStart, css.indexOf('@media (prefers-reduced-transparency'))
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

const TEXT = ['text', 'text-2', 'text-muted', 'tint', 'violet', 'evidence', 'pressure', 'both-soft', 'drift-soft', 'fix', 'hold', 'question-soft']
const MARKS = ['both', 'drift', 'question', 'series-1', 'bar']
for (const [name, block] of [['浅色', lightBlock], ['深色', darkBlock]] as const) {
  const t = (n: string) => token(block, n, lightBlock)
  describe(`${name}外观的对比度`, () => {
    const grounds = ['bg', 'surface', 'surface-2']
    it.each(TEXT)('%s 作为文字 ≥ 4.5:1', (fg) => {
      for (const g of grounds) expect(ratio(t(fg), t(g))).toBeGreaterThanOrEqual(4.5)
    })
    it.each(MARKS)('%s 作为图形 ≥ 3:1', (fg) => {
      for (const g of ['bg', 'surface']) expect(ratio(t(fg), t(g))).toBeGreaterThanOrEqual(3)
    })
    it('text-dim ≥ 3:1（只用于非必要信息）', () => {
      for (const g of grounds) expect(ratio(t('text-dim'), t(g))).toBeGreaterThanOrEqual(3)
    })
    it('主按钮与学生气泡上的文字 ≥ 4.5:1', () => {
      expect(ratio(t('on-tint'), t('tint'))).toBeGreaterThanOrEqual(4.5)
      expect(ratio(t('on-bubble-me'), t('bubble-me'))).toBeGreaterThanOrEqual(4.5)
    })
    it('导师气泡上的正文 ≥ 4.5:1', () => {
      for (const fg of ['text', 'text-muted', 'drift-soft']) expect(ratio(t(fg), t('bubble-tutor'))).toBeGreaterThanOrEqual(4.5)
    })
  })
}

// 提高对比度（color.md › Best practices：为强调色与语义色准备提高对比度的版本）：说明文字与强调色、语义文字色 ≥ 7:1
const MORE = ['text-muted', 'tint', 'violet', 'evidence', 'pressure', 'drift-soft', 'fix']
for (const [name, block, base] of [['浅色', moreLight, lightBlock], ['深色', moreDark, darkBlock]] as const) {
  const t = (n: string) => token(block, n, base.includes(`--${n}:`) ? base : lightBlock)
  describe(`${name}外观提高对比度`, () => {
    it.each(MORE)('%s ≥ 7:1', (fg) => {
      for (const g of ['bg', 'surface']) expect(ratio(t(fg), t(g))).toBeGreaterThanOrEqual(7)
    })
    it('series-1 与 bar 作为图形 ≥ 4.5:1', () => {
      for (const fg of ['series-1', 'bar']) expect(ratio(t(fg), t('surface'))).toBeGreaterThanOrEqual(4.5)
    })
  })
}
