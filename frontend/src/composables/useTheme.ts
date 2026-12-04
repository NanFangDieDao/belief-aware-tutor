// 外观（DOC-04 6.3、DOC-07 2.0 第 2 节）：随系统的浅色/深色切换，没有应用内开关。
// scheme 是响应式的，图表与编辑器依赖它在切换时重新取色。
import { ref } from 'vue'

export type Scheme = 'light' | 'dark'
const mq = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null
export const scheme = ref<Scheme>(mq?.matches ? 'dark' : 'light')

export function watchScheme() {
  mq?.addEventListener('change', (e) => { scheme.value = e.matches ? 'dark' : 'light' })
}

/** 读取设计令牌的当前值（如 tok('--drift')）。 */
export function tok(name: string) {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** 图表配色：每次调用都按当前外观取值；在 computed 里先读 scheme.value 以便外观切换时重算。
 *  强调色 tint 只表示“可操作与选中”，不作数据颜色（color.md：同一种颜色只表示一件事）；没有语义的系列用 series1 起头。 */
export function chartColors() {
  void scheme.value
  const c = {
    text: tok('--text'), text2: tok('--text-2'), muted: tok('--text-muted'), dim: tok('--text-dim'),
    grid: tok('--divider'), axis: tok('--border-strong'), surface: tok('--surface'),
    tint: tok('--tint'), series1: tok('--series-1'), bar: tok('--bar'), violet: tok('--violet'), evidence: tok('--evidence'), pressure: tok('--pressure'),
    both: tok('--both'), question: tok('--question'), drift: tok('--drift'), fix: tok('--fix'), hold: tok('--hold'),
  }
  return { ...c, series: [c.series1, c.violet, c.evidence, c.pressure, c.fix, c.drift, c.both, c.hold] }
}
