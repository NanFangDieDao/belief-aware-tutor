<script setup lang="ts">
// 森林图（第 15 轮 R15-04）：三个通道并排，每个指标一行；点是均值，横线是可信范围，竖线是 0。
// 每个通道各用自己的刻度（概率是百分点，判断与行动是 −1 到 1 的分数）。
// 进入视口时横线从均值处向两端弹性展开、点随后落位；悬停一行时整行聚焦，提示框里列出三个通道的数值。
import { computed, ref } from 'vue'
import ChartTip from './ChartTip.vue'
import { at, fmtNum, niceScale, useHoverTip, useInView } from '@/composables/useChart'

export interface ForestCell { mean: number | null; lo: number | null; hi: number | null }
export interface ForestFacet { key: string; title: string; unit: string; digits: number; cells: Record<string, ForestCell> }
const props = defineProps<{ rows: { key: string; label: string }[]; facets: ForestFacet[]; label: string; labelWidth?: string }>()

const box = ref<HTMLElement>()
const shown = useInView(box)
const { hover, tip, move, focusAt, leave } = useHoverTip(box)

const scales = computed(() => Object.fromEntries(props.facets.map((f) => {
  const vals: number[] = []
  for (const c of Object.values(f.cells)) for (const v of [c.mean, c.lo, c.hi]) if (v != null) vals.push(v)
  return [f.key, niceScale(vals, 4)]
})))
const X = (f: string, v: number) => at(v, scales.value[f].lo, scales.value[f].hi)
/** 三个分面挤在一行里，刻度多于 5 个时只隔一个标一个（保留 0），避免 −0.4、−0.2 这样的标签挨在一起。 */
const labels = (f: string) => {
  const t = scales.value[f].ticks
  if (t.length <= 5) return t
  const step = t[1] - t[0]
  return t.filter((v) => Math.round(v / step) % 2 === 0)
}
const line = (f: string, c: ForestCell) => {
  if (c.lo == null || c.hi == null || c.mean == null) return null
  const l = X(f, c.lo), h = X(f, c.hi)
  return { left: `${l}%`, width: `${Math.max(0.5, h - l)}%`, '--ro': `${h - l ? ((X(f, c.mean) - l) / (h - l)) * 100 : 50}%` }
}
const current = computed(() => props.rows.find((r) => r.key === hover.value) || null)
const aria = computed(() => `${props.label}：` + props.rows.map((r) => `${r.label}：` + props.facets.map((f) => {
  const c = f.cells[r.key]
  return `${f.title} ${fmtNum(c?.mean, f.digits)}（${fmtNum(c?.lo, f.digits)} 到 ${fmtNum(c?.hi, f.digits)}）`
}).join('，')).join('；'))
</script>

<template>
  <div ref="box" class="forest" :class="{ in: shown, focus: hover }" :style="{ '--lab': labelWidth || '170px', '--n': facets.length }" role="img" :aria-label="aria" @pointerleave="leave">
    <div class="head">
      <span />
      <div v-for="f in facets" :key="f.key" class="fh"><slot name="head" :facet="f"><b>{{ f.title }}</b></slot></div>
    </div>
    <div v-for="(r, i) in rows" :key="r.key" class="row" :class="{ on: hover === r.key }" :style="{ '--i': i }" tabindex="0"
         @pointermove="move($event, r.key)" @focus="focusAt($event.target as HTMLElement, r.key)" @blur="leave">
      <div class="lab"><slot name="label" :row="r">{{ r.label }}</slot></div>
      <div v-for="f in facets" :key="f.key" class="cell">
        <i class="zero" :style="{ left: `${X(f.key, 0)}%` }" />
        <template v-if="f.cells[r.key]?.mean != null">
          <i v-if="line(f.key, f.cells[r.key])" class="ci" :style="line(f.key, f.cells[r.key])!" />
          <i class="pt" :style="{ left: `${X(f.key, f.cells[r.key].mean!)}%` }" />
        </template>
      </div>
    </div>
    <div class="axis" aria-hidden="true">
      <span />
      <div v-for="f in facets" :key="f.key" class="ax">
        <span v-for="t in labels(f.key)" :key="t" class="num" :class="{ start: X(f.key, t) < 1, end: X(f.key, t) > 99 }" :style="{ left: `${X(f.key, t)}%` }">{{ fmtNum(t, Number.isInteger(t) ? 0 : 1) }}</span>
        <em>{{ f.unit }}</em>
      </div>
    </div>
    <ChartTip :show="!!current" :x="tip.x" :y="tip.y" :flip="tip.flip" :below="tip.below">
      <template v-if="current">
        <span class="t">{{ current.label }}</span>
        <span v-for="f in facets" :key="f.key" class="kv"><span class="m">{{ f.title }}</span>
          <b>{{ fmtNum(f.cells[current.key]?.mean, f.digits) }}<span class="m">（{{ fmtNum(f.cells[current.key]?.lo, f.digits) }} 到 {{ fmtNum(f.cells[current.key]?.hi, f.digits) }}）</span></b></span>
        <slot name="tip" :row="current" />
      </template>
    </ChartTip>
  </div>
</template>

<style scoped>
.forest { position: relative; display: grid; grid-template-columns: var(--lab) repeat(var(--n), minmax(0, 1fr)); column-gap: 40px; }
.head, .row, .axis { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; }
.fh { display: flex; align-items: center; gap: 2px; padding-bottom: 8px; font-size: var(--fs-subhead); color: var(--text); }
.fh :deep(.d) { margin-left: 6px; color: var(--text-muted); font-size: var(--fs-caption); font-weight: 400; }
.row { border-radius: 10px; }
.row > * { transition: opacity 0.18s var(--ease); }
.focus .row:not(.on) > * { opacity: 0.3; }
.row:focus-visible { outline: none; }
.row:focus-visible .lab { color: var(--ink-text); text-decoration: underline; text-underline-offset: 3px; }
.lab { display: flex; align-items: center; gap: 2px; min-height: 40px; font-size: var(--fs-subhead); color: var(--text-2); min-width: 0; }
.cell { position: relative; min-height: 40px; border-top: 1px solid var(--divider); }
.zero { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--text-dim); opacity: 0.6; }
.ci { position: absolute; top: 50%; height: 2px; margin-top: -1px; border-radius: 1px; background: var(--ink); transform-origin: var(--ro) center; }
.ci::before, .ci::after { content: ''; position: absolute; top: -4px; width: 1.5px; height: 10px; background: var(--ink); }
.ci::before { left: 0; } .ci::after { right: 0; }
.pt { position: absolute; top: 50%; width: 11px; height: 11px; margin: -5.5px 0 0 -5.5px; border-radius: 50%; background: var(--ink); box-shadow: 0 0 0 2.5px var(--surface); }
.axis .ax { position: relative; height: 26px; border-top: 1px solid var(--divider); }
.ax span { position: absolute; top: 6px; transform: translateX(-50%); font-size: var(--fs-caption); color: var(--text-muted); white-space: nowrap; }
/* 每栏首尾刻度往里收，相邻两栏的刻度不再挤在一起（R15-08） */
.ax span.start { transform: none; }
.ax span.end { transform: translateX(-100%); }
.ax em { position: absolute; right: 0; top: 22px; font-style: normal; font-size: var(--fs-caption); color: var(--text-muted); }
.axis { margin-bottom: 14px; }

.forest:not(.in) .ci, .forest:not(.in) .pt { opacity: 0; }
.in .ci { animation: ci-open 0.5s var(--spring-soft) backwards; animation-delay: calc(var(--i) * 40ms + 60ms); }
.in .pt { animation: pop 0.36s var(--spring) backwards; animation-delay: calc(var(--i) * 40ms + 220ms); }
@keyframes ci-open { from { transform: scaleX(0); } }
@media (prefers-reduced-motion: reduce) { .in .ci, .in .pt { animation: none; } }
@media (max-width: 720px) { .forest { column-gap: 14px; --lab: 104px !important; } }
</style>
