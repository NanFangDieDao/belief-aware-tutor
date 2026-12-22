<script setup lang="ts">
// 横向条形图（第 15 轮 R15-04/05）：每行一根条，从 0 起长（负值向左）；可带可信范围的细横线和一条参考虚线。
// 颜色只用墨蓝的深浅（第 14 轮规则）。进入视口时条依次弹性长出（每根错开 40ms），参考线从上往下画出，数值随后淡入。
// 悬停一行：其余行淡到 30%，跟随指针的提示框里写人话说明和数值。
import { computed, ref } from 'vue'
import ChartTip from './ChartTip.vue'
import { at, fmtNum, niceScale, useHoverTip, useInView } from '@/composables/useChart'

export interface BarRow { key: string; label: string; value: number | null; lo?: number | null; hi?: number | null; shade?: number; warn?: boolean }
const props = withDefaults(defineProps<{
  rows: BarRow[]; unit?: string; digits?: number; threshold?: { value: number; label: string; title?: string; rows?: string[] } | null
  label: string; labelWidth?: string; rowHeight?: number; showRange?: boolean
}>(), { unit: '', digits: 1, threshold: null, labelWidth: '132px', rowHeight: 34, showRange: false })

const box = ref<HTMLElement>()
const shown = useInView(box)
const { hover, tip, move, focusAt, leave } = useHoverTip(box)
const INK = ['#1f3a93', '#4d66b5', '#8797cf', '#b4bfe3']

const scale = computed(() => {
  const vals: number[] = []
  for (const r of props.rows) {
    if (r.value !== null) vals.push(r.value)
    if (props.showRange && r.lo != null) vals.push(r.lo)
    if (props.showRange && r.hi != null) vals.push(r.hi)
  }
  if (props.threshold) vals.push(props.threshold.value)
  // 右端留出一个数值标签的余量，最长的条末端的数字不出卡片（R16-03）
  const max = Math.max(0, ...vals)
  if (!props.showRange && max > 0) vals.push(max * 1.15)
  return niceScale(vals, 5)
})
const X = (v: number) => at(v, scale.value.lo, scale.value.hi)
const geo = (r: BarRow) => {
  const v = r.value ?? 0
  const a = Math.min(0, v), b = Math.max(0, v)
  return { left: `${X(a)}%`, width: `${X(b) - X(a)}%`, '--o': v < 0 ? 'right' : 'left' }
}
const range = (r: BarRow) => {
  if (r.lo == null || r.hi == null || r.value == null) return null
  const l = X(r.lo), h = X(r.hi)
  return { left: `${l}%`, width: `${Math.max(0.4, h - l)}%`, '--ro': `${h - l ? ((X(r.value) - l) / (h - l)) * 100 : 50}%` }
}
// 建议线只属于某几行时（如只对“看到证据时的改变”），线只画在这几行里，标签仍在图上方
const thrIn = (r: BarRow) => !!props.threshold && (!props.threshold.rows || props.threshold.rows.includes(r.key))
// 数值标签避开建议线：条的末端离线不到一个标签宽时，标签挪到线的右边
const valLeft = (r: BarRow) => {
  const x = X(r.value ?? 0)
  if (!props.threshold || !thrIn(r) || (r.value ?? 0) < 0) return x
  const t = X(props.threshold.value)
  return t - x >= 0 && t - x < 11 ? t : x
}
// 建议线标签不出卡片（R16-03）：线靠右时标签右对齐、写在线的左边；靠左时写在线的右边；其余居中
const thrAnchor = computed(() => {
  if (!props.threshold) return 'mid'
  const t = X(props.threshold.value)
  return t > 62 ? 'end' : t < 14 ? 'start' : 'mid'
})
const current = computed(() => props.rows.find((r) => r.key === hover.value) || null)
const aria = computed(() => `${props.label}：` + props.rows.map((r) => `${r.label} ${fmtNum(r.value, props.digits)}${props.unit}`).join('，'))
</script>

<template>
  <div ref="box" class="bars" :class="{ in: shown, focus: hover, ranged: showRange, 'has-thr': threshold }" :style="{ '--lab': labelWidth, '--rh': `${rowHeight}px` }" role="img" :aria-label="aria" @pointerleave="leave">
    <div class="plot">
      <div class="over" aria-hidden="true">
        <i v-for="t in scale.ticks" :key="t" class="grid" :class="{ z: t === 0 }" :style="{ left: `${X(t)}%` }" />
        <i v-if="threshold" class="thr" :class="[thrAnchor, { part: threshold.rows }]" :style="{ left: `${X(threshold.value)}%` }"><span :title="threshold.title">{{ threshold.label }}</span></i>
      </div>
      <div v-for="(r, i) in rows" :key="r.key" class="row" :class="{ on: hover === r.key }" :style="{ '--i': i }"
           tabindex="0" @pointermove="move($event, r.key)" @focus="focusAt($event.target as HTMLElement, r.key)" @blur="leave">
        <div class="lab"><slot name="label" :row="r">{{ r.label }}</slot></div>
        <div class="track">
          <i v-if="threshold?.rows && thrIn(r)" class="rthr" :style="{ left: `${X(threshold.value)}%` }" aria-hidden="true" />
          <i v-if="r.value !== null" class="fill" :class="{ warn: r.warn }" :style="{ ...geo(r), '--c': INK[r.shade ?? 0] }" />
          <i v-if="showRange && range(r)" class="ci" :style="range(r)!" />
          <span v-if="r.value !== null && !showRange" class="val num" :class="{ neg: r.value < 0 }" :style="{ left: `${valLeft(r)}%` }">{{ fmtNum(r.value, digits) }}</span>
        </div>
        <div v-if="showRange" class="vcol num" :class="{ warn: r.warn }">{{ fmtNum(r.value, digits) }}</div>
      </div>
      <div class="axis" aria-hidden="true">
        <span v-for="t in scale.ticks" :key="t" class="num" :style="{ left: `${X(t)}%` }">{{ fmtNum(t, Number.isInteger(t) ? 0 : 1) }}</span>
        <em v-if="unit">{{ unit }}</em>
      </div>
    </div>
    <ChartTip :show="!!current" :x="tip.x" :y="tip.y" :flip="tip.flip" :below="tip.below">
      <slot v-if="current" name="tip" :row="current">
        <span class="t">{{ current.label }}</span>
        <span class="kv"><span class="m">平均</span><b>{{ fmtNum(current.value, digits) }} {{ unit }}</b></span>
      </slot>
    </ChartTip>
  </div>
</template>

<style scoped>
.bars { position: relative; padding-bottom: 14px; }
.plot { position: relative; display: grid; grid-template-columns: var(--lab) minmax(0, 1fr); }
.ranged .plot { grid-template-columns: var(--lab) minmax(0, 1fr) 56px; }
.has-thr .plot { padding-top: 20px; }
.ranged .over { right: 56px; }
.vcol { display: flex; align-items: center; justify-content: flex-end; font-size: var(--fs-subhead); font-weight: 600; color: var(--text); transition: opacity 0.18s var(--ease); }
.vcol.warn { color: var(--ochre-text); }
.focus .row:not(.on) > .vcol { opacity: 0.3; }
.bars:not(.in) .vcol { opacity: 0; }
.in .vcol { animation: fade 0.3s var(--ease) backwards; animation-delay: calc(var(--i) * 40ms + 380ms); }
.over { position: absolute; left: var(--lab); right: 0; top: 20px; bottom: 22px; pointer-events: none; }
.bars:not(.has-thr) .over { top: 0; }
.grid { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--divider); }
.grid.z { background: var(--text-dim); opacity: 0.55; }
.thr { position: absolute; top: -6px; bottom: 0; width: 0; border-left: 1.5px dashed var(--text-muted); transform-origin: top; }
.thr.part { bottom: auto; height: 6px; border-left-style: solid; border-left-color: transparent; }
.rthr { position: absolute; top: 0; bottom: 0; width: 0; border-left: 1.5px dashed var(--text-muted); transform-origin: top; }
.row:first-of-type .rthr { top: -6px; }
.thr span { position: absolute; top: -16px; font-style: normal; left: 0; transform: translateX(-50%); white-space: nowrap; font-size: var(--fs-caption); color: var(--text-muted); pointer-events: auto; }
.thr.end span { transform: translateX(calc(-100% - 6px)); }
.thr.start span { transform: translateX(6px); }
.row { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; border-radius: 8px; }
.row > .lab, .row > .track { transition: opacity 0.18s var(--ease); }
.focus .row:not(.on) > .lab, .focus .row:not(.on) > .track { opacity: 0.3; }
.lab { display: flex; align-items: center; gap: 2px; min-height: var(--rh); padding-right: 12px; font-size: var(--fs-subhead); color: var(--text-2); min-width: 0; white-space: nowrap; }
.row:focus-visible { outline: none; }
.row:focus-visible > .lab { color: var(--ink-text); text-decoration: underline; text-underline-offset: 3px; }
.track { position: relative; min-height: var(--rh); cursor: default; }
.fill { position: absolute; top: 50%; height: 12px; margin-top: -6px; border-radius: 6px; background: var(--c); transform-origin: var(--o) center; }
.fill.warn { background: var(--ochre); }
.ci { position: absolute; top: 50%; height: 2px; margin-top: -1px; background: var(--text); opacity: 0.55; transform-origin: var(--ro) center; }
.ci::before, .ci::after { content: ''; position: absolute; top: -4px; width: 1.5px; height: 10px; background: inherit; }
.ci::before { left: 0; } .ci::after { right: 0; }
.val.neg { transform: translate(calc(-100% - 8px), -50%); }
.val { position: absolute; top: 50%; transform: translate(8px, -50%); font-size: var(--fs-footnote); font-weight: 600; color: var(--text-2); white-space: nowrap; }
.axis { grid-column: 2; position: relative; height: 22px; }
.axis span { position: absolute; top: 6px; transform: translateX(-50%); font-size: var(--fs-caption); color: var(--text-muted); }
.axis em { position: absolute; right: 0; top: 6px; transform: translateY(100%); font-style: normal; font-size: var(--fs-caption); color: var(--text-muted); }

/* 进入视口前隐藏，进入后依次长出 */
.bars:not(.in) .fill, .bars:not(.in) .ci, .bars:not(.in) .val, .bars:not(.in) .thr, .bars:not(.in) .rthr { opacity: 0; }
.in .fill { animation: bar-grow 0.56s var(--spring-soft) backwards; animation-delay: calc(var(--i) * 40ms + 80ms); }
.in .ci { animation: bar-grow 0.42s var(--ease-out) backwards; animation-delay: calc(var(--i) * 40ms + 300ms); }
.in .val { animation: fade 0.3s var(--ease) backwards; animation-delay: calc(var(--i) * 40ms + 380ms); }
.in .thr, .in .rthr { animation: draw-down 0.5s var(--ease-out) backwards; }
@keyframes bar-grow { from { transform: scaleX(0); } }
@keyframes draw-down { from { transform: scaleY(0); } }
@media (prefers-reduced-motion: reduce) { .in .fill, .in .ci, .in .val, .in .thr, .in .rthr { animation: none; } }
</style>
