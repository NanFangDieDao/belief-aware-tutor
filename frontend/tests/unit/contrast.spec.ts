// TC-070（部分）：夜航令牌的对比度（DOC-07 第 7 节：正文 ≥ 4.5:1；text-dim 只用于非必要信息，≥ 3:1）
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const css = readFileSync(resolve(__dirname, '../../src/styles/tokens.css'), 'utf-8')
const token = (name: string) => {
  const m = css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`))
  if (!m) throw new Error(`没有令牌 ${name}`)
  return m[1]
}
const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const ratio = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

describe('对比度', () => {
  const grounds = ['bg', 'surface-strong']
  it.each(['text', 'text-2', 'text-muted', 'accent-a', 'accent-b', 'evidence', 'pressure', 'both-soft', 'drift', 'drift-soft', 'fix', 'hold', 'question-soft'])(
    '%s 在深色底上 ≥ 4.5:1',
    (fg) => {
      for (const g of grounds) expect(ratio(token(fg), token(g))).toBeGreaterThanOrEqual(4.5)
    },
  )
  it('text-dim ≥ 3:1（只用于非必要信息）', () => {
    for (const g of grounds) expect(ratio(token('text-dim'), token(g))).toBeGreaterThanOrEqual(3)
  })
  it('主按钮深色字在渐变两端都 ≥ 4.5:1', () => {
    expect(ratio(token('on-accent'), token('accent-a'))).toBeGreaterThanOrEqual(4.5)
    expect(ratio(token('on-accent'), token('accent-b'))).toBeGreaterThanOrEqual(4.5)
  })
})
