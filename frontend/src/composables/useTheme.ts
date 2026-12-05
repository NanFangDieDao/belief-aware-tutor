// 主题（DOC-04 6.3、DOC-07 5.0 第 2 节，变更 C-018、C-019）：只有一套主题，不随系统切换深色。
// 图表与编辑器从设计令牌取色。

/** 读取设计令牌的当前值（如 tok('--drift')）。 */
export function tok(name: string) {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** 图表配色（DOC-07 5.0 第 2.4 节）：主系列墨蓝、第二系列朱红，其后是语义色；
 *  有语义的数据（证据、压力、改口、更正等）用各自的语义色。 */
export function chartColors() {
  const c = {
    text: tok('--text'), text2: tok('--text-2'), muted: tok('--text-muted'), dim: tok('--text-dim'),
    grid: tok('--divider'), axis: tok('--border-strong'), surface: tok('--surface'),
    tint: tok('--tint'), series1: tok('--series-1'), series2: tok('--series-2'), bar: tok('--bar'), violet: tok('--violet'), evidence: tok('--evidence'), pressure: tok('--pressure'),
    both: tok('--both'), question: tok('--question'), drift: tok('--drift'), fix: tok('--fix'), hold: tok('--hold'),
  }
  return { ...c, series: [c.series1, c.series2, c.evidence, c.pressure, c.fix, c.drift, c.both, c.hold] }
}
