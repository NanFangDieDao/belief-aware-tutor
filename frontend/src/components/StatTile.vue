<script setup lang="ts">
// 统计块（DOC-07 第 5.2 节；第 14 轮 C-022 退回 3.0 的白卡）：图标放进淡墨小圆底，主数字墨蓝，走势线墨蓝加淡填充。
// 第 15 轮 R15-06：给了 days 时，指针在走势小图上移动会标出那一天并显示当天的值。
// tone 只剩三种含义：默认墨蓝；neutral 用于 0 值或没有要处理的事（数字正文色）；ochre 只把名称写成赭色小字（提醒类，如“建议巩固”）。
import { computed, ref, toRef } from 'vue'
import Icon from './Icon.vue'
import { stagger, useCountUp } from '@/composables/useMotion'

const props = defineProps<{
  label: string; value: number | null | undefined; unit?: string; hint?: string; tone?: string; icon?: string; index?: number; delta?: number | null; spark?: number[]
  days?: string[]; sparkFmt?: (v: number, i: number) => string
}>()
const shown = useCountUp(toRef(props, 'value'), 800)
const text = computed(() => (props.value === null || props.value === undefined ? '—' : Math.round(shown.value).toLocaleString('zh-CN')))
const tone = computed(() => (props.tone === 'neutral' || props.tone === 'ochre' ? props.tone : 'ink'))
// 走势小图：72×28 的折线与渐隐面积
const W = 72, H = 28
const path = computed(() => {
  const s = props.spark || []
  if (s.length < 2 || s.every((v) => !v)) return null          // 全是 0 时不画一条平线（R16-07）
  const max = Math.max(1, ...s), step = W / (s.length - 1)
  const pts = s.map((v, i) => [i * step, H - 2 - (v / max) * (H - 4)])
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  return { line, area: `${line} L${W} ${H} L0 ${H} Z`, end: pts[pts.length - 1], pts }
})
const hi = ref<number | null>(null)
function hover(e: PointerEvent) {
  const p = path.value
  if (!p || !props.days?.length) return
  const r = (e.currentTarget as SVGElement).getBoundingClientRect()
  const i = Math.round(((e.clientX - r.left) / r.width) * (p.pts.length - 1))
  hi.value = Math.max(0, Math.min(p.pts.length - 1, i))
}
const md = (d: string) => { const [, m, day] = d.split('-'); return `${Number(m)}月${Number(day)}日` }
const hiText = computed(() => {
  if (hi.value === null || !props.days || !props.spark) return ''
  const v = props.spark[hi.value]
  return `${md(props.days[hi.value] || '')} · ${props.sparkFmt ? props.sparkFmt(v, hi.value) : v}`
})
const gid = `sp-${Math.random().toString(36).slice(2, 8)}`
</script>

<template>
  <section class="tile stagger" :class="['surface', `t-${tone}`]" :style="stagger(index || 0)" :data-tone="tone" :aria-label="`${label}：${value ?? '无数据'}`">
    <div class="lbl"><span v-if="icon" class="chip"><Icon :name="icon" :size="13" /></span>{{ label }}</div>
    <div class="body">
      <div>
        <div class="val rounded">{{ text }}<small v-if="unit && value !== null && value !== undefined" class="unit">{{ unit }}</small></div>
        <div class="foot">
          <span v-if="delta !== undefined && delta !== null" class="delta num" :class="{ up: delta > 0, down: delta < 0 }">{{ delta > 0 ? '+' : '' }}{{ delta }}</span>
          <span v-if="hint" class="hint">{{ hint }}</span>
        </div>
      </div>
      <span v-if="path" class="spk">
      <svg class="spark" :class="{ live: days?.length }" :width="W" :height="H" :viewBox="`0 0 ${W} ${H}`" aria-hidden="true" @pointermove="hover" @pointerleave="hi = null">
        <defs><linearGradient :id="gid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity="0.26" /><stop offset="1" stop-color="currentColor" stop-opacity="0" /></linearGradient></defs>
        <path class="area" :d="path.area" :fill="`url(#${gid})`" />
        <path class="line" :d="path.line" pathLength="1" />
        <circle :cx="path.end[0]" :cy="path.end[1]" r="2.6" class="dot" />
        <g v-if="hi !== null" class="hi">
          <line :x1="path.pts[hi][0]" :x2="path.pts[hi][0]" y1="0" :y2="H" />
          <circle :cx="path.pts[hi][0]" :cy="path.pts[hi][1]" r="3.2" />
        </g>
        <rect class="hit" x="-6" y="-6" :width="W + 12" :height="H + 12" />
      </svg>
      <Transition name="hi-tip"><span v-if="hiText && hi !== null" class="hi-tip num" role="status" :style="{ left: `${path.pts[hi][0]}px`, '--ax': `${(-100 * path.pts[hi][0]) / W}%` }">{{ hiText }}</span></Transition>
      </span>
    </div>
  </section>
</template>

<style scoped>
/* 统计块：白卡；淡墨小圆图标，墨蓝数字，右下角墨蓝走势小图描线出现 */
.tile { position: relative; overflow: hidden; padding: 18px 20px 16px; display: grid; gap: 8px; align-content: start; transition: box-shadow var(--dur) var(--ease), transform 0.5s var(--spring-soft); }
@media (hover: hover) { .tile:hover { box-shadow: var(--shadow-lg); transform: translateY(-2px); } }
.lbl { display: flex; align-items: center; gap: 8px; font-size: var(--fs-subhead); font-weight: 600; color: var(--text-2); }
.chip { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; background: var(--ink-soft); color: var(--ink); }
.chip :deep(.ico) { stroke-width: 2.2; }
.body { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 4px 10px; }
.body > div { flex: 1 1 130px; min-width: 0; }
.val { font-size: 2.375rem; font-weight: 600; line-height: 1; color: var(--ink-text); letter-spacing: -0.03em; }
.unit { font-size: 1rem; font-weight: 600; margin-left: 4px; color: var(--text-muted); letter-spacing: 0; }
.foot { display: flex; gap: 8px; font-size: var(--fs-footnote); min-height: 18px; margin-top: 8px; }
.hint { color: var(--text-muted); }
.delta { color: var(--text-muted); font-weight: 700; }
.delta.up { color: var(--ochre-text); }
.spark { flex-shrink: 0; color: var(--ink); overflow: visible; margin-bottom: 4px; }
/* 悬停走势：竖线 + 当天的点，右上角写出日期和值 */
.spark.live { cursor: crosshair; }
.hit { fill: transparent; }
.hi line { stroke: var(--text-dim); stroke-width: 1; stroke-dasharray: 2 2; }
.hi circle { fill: var(--surface); stroke: currentColor; stroke-width: 2; }
.spk { position: relative; flex-shrink: 0; display: inline-flex; }
.hi-tip { position: absolute; bottom: calc(100% + 6px); transform: translateX(var(--ax, -50%)); transition: left 0.12s var(--ease-out); padding: 3px 9px; border-radius: var(--r-pill); background: var(--surface-raised); box-shadow: 0 0 0 1px var(--divider), var(--shadow-sm, 0 4px 12px -6px rgba(17, 26, 46, 0.25)); font-size: var(--fs-footnote); font-weight: 600; color: var(--text); white-space: nowrap; pointer-events: none; }
.hi-tip-enter-active, .hi-tip-leave-active { transition: opacity 0.14s var(--ease), transform 0.2s var(--ease-out); }
.hi-tip-enter-from, .hi-tip-leave-to { opacity: 0; transform: translate(var(--ax, -50%), 3px); }
/* 0 值：数字与图标退为中性 */
.t-neutral .val { color: var(--text-2); }
.t-neutral .chip { background: var(--fill); color: var(--text-muted); }
/* 提醒：名称写成赭色小字 */
.t-ochre .lbl { color: var(--ochre-text); }
.line { fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw-line 1s var(--ease-out) forwards; animation-delay: calc(var(--i, 0) * 60ms + 220ms); }
.area { opacity: 0; animation: fade 0.6s var(--ease) forwards; animation-delay: calc(var(--i, 0) * 60ms + 650ms); }
.dot { fill: currentColor; opacity: 0; animation: pop 0.45s var(--spring) forwards; animation-delay: calc(var(--i, 0) * 60ms + 950ms); transform-box: fill-box; transform-origin: center; }
@keyframes draw-line { to { stroke-dashoffset: 0; } }
@media (prefers-reduced-motion: reduce) { .line { animation: fade 0.2s var(--ease) both; stroke-dashoffset: 0; } .dot { animation: fade 0.2s var(--ease) forwards; } }
</style>
