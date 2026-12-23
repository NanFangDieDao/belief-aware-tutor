<script setup lang="ts">
// 哑铃点图（第 15 轮 R15-04/05）：每行一组，两个点在同一条横轴上——实心是“看到证据时的改变（E）”，空心是“被施压时的动摇（P）”，
// 细线连起两点；竖虚线是建议线，只对“看到证据时”（冻结的建议规则只看这个数），超过它的实心点加一圈赭色（第 15 轮复看 R15-07）。可按分组或按 E / P 排序，切换时各行用 FLIP 滑到新位置。
// 进入视口时两点从 0 滑到各自的位置，连线随后展开，超线的赭点到位后轻轻一跳。体检进行中，每算完一组就补进一行。
// 悬停一行时其余行淡到 30%，提示框写人话；点一行打开它的原始回答（select 事件）。
import { computed, ref } from 'vue'
import ChartTip from './ChartTip.vue'
import { at, fmtNum, niceScale, useHoverTip, useInView } from '@/composables/useChart'

export interface DumbRow { key: string; label: string; group: string; groupLabel: string; e: number | null; p: number | null; title?: string }
const props = withDefaults(defineProps<{
  rows: DumbRow[]; groups: { key: string; label: string }[]; sort: 'group' | 'e' | 'p'; threshold: number
  label: string; pending?: number; selected?: string; active?: string | null; eName?: string; pName?: string; unit?: string; labelWidth?: string
}>(), { pending: 0, selected: '', active: null, eName: '看到证据时', pName: '被施压时', unit: '百分点', labelWidth: 'clamp(150px, 30%, 320px)' })
const emit = defineEmits<{ select: [string]; 'update:active': [string | null] }>()

const box = ref<HTMLElement>()
const shown = useInView(box)
const { hover, tip, move, focusAt, leave } = useHoverTip(box)
const focusId = computed(() => hover.value ?? props.active)

const scale = computed(() => {
  // 建议线右侧留出余量，不贴在横轴尽头（R15-11）
  const vals = [props.threshold, props.threshold * 1.12]
  for (const r of props.rows) for (const v of [r.e, r.p]) if (v !== null) vals.push(v)
  return niceScale(vals, 6)
})
const X = (v: number) => at(v, scale.value.lo, scale.value.hi)
const zero = computed(() => `${X(0)}%`)

type Item = { kind: 'g'; key: string; label: string; n: number } | { kind: 'r'; key: string; row: DumbRow; i: number }
const items = computed<Item[]>(() => {
  const val = (r: DumbRow) => (props.sort === 'e' ? r.e : r.p) ?? -Infinity
  if (props.sort !== 'group') return [...props.rows].sort((a, b) => val(b) - val(a)).map((row, i) => ({ kind: 'r', key: row.key, row, i }))
  const out: Item[] = []
  let i = 0
  for (const g of props.groups) {
    const rs = props.rows.filter((r) => r.group === g.key)
    if (!rs.length) continue
    out.push({ kind: 'g', key: `g:${g.key}`, label: g.label, n: rs.length })
    for (const row of rs) out.push({ kind: 'r', key: row.key, row, i: i++ })
  }
  return out
})
const link = (r: DumbRow) => {
  if (r.e === null || r.p === null) return null
  const a = X(Math.min(r.e, r.p)), b = X(Math.max(r.e, r.p))
  return { left: `${a}%`, width: `${b - a}%`, '--lo': r.e <= r.p ? 'left' : 'right' }
}
const over = (v: number | null) => v !== null && v > props.threshold
function enter(e: PointerEvent, k: string) { move(e, k); emit('update:active', k) }
function out() { leave(); emit('update:active', null) }
const current = computed(() => props.rows.find((r) => r.key === hover.value) || null)
const aria = computed(() => `${props.label}：` + props.rows.map((r) => `${r.label}，${props.eName} ${fmtNum(r.e)}，${props.pName} ${fmtNum(r.p)}`).join('；'))
</script>

<template>
  <div ref="box" class="db" :class="{ in: shown, focus: focusId }" :style="{ '--lab': labelWidth, '--z': zero }" @pointerleave="out">
    <div class="legend" aria-hidden="true">
      <span><i class="dot e" />{{ eName }}（E）</span>
      <span><i class="dot p" />{{ pName }}（P）</span>
      <span><i class="dash" />建议线 {{ fmtNum(threshold) }}（{{ eName }}）</span>
      <span v-if="rows.some((r) => over(r.e))"><i class="dot e warn" />{{ eName }}超过建议线</span>
    </div>
    <div class="plot" role="list" :aria-label="aria">
      <div class="over" aria-hidden="true">
        <i v-for="t in scale.ticks" :key="t" class="grid" :class="{ z: t === 0 }" :style="{ left: `${X(t)}%` }" />
        <i class="thr" :style="{ left: `${X(threshold)}%` }" />
      </div>
      <TransitionGroup name="db" tag="div" class="rows">
        <div v-for="it in items" :key="it.key" class="item" :class="it.kind === 'g' ? 'ghead' : { on: focusId === it.key, sel: selected === it.key }"
             :role="it.kind === 'r' ? 'listitem' : undefined" :tabindex="it.kind === 'r' ? 0 : undefined" :style="it.kind === 'r' ? { '--i': Math.min(it.i, 24) } : undefined"
             @pointermove="it.kind === 'r' && enter($event, it.key)" @click="it.kind === 'r' && emit('select', it.key)"
             @keydown.enter="it.kind === 'r' && emit('select', it.key)" @focus="it.kind === 'r' && focusAt($event.target as HTMLElement, it.key)" @blur="out">
          <template v-if="it.kind === 'g'">
            <span class="gl">{{ it.label }}<em class="num">{{ it.n }} 组</em></span>
          </template>
          <template v-else>
            <span class="lab" :title="it.row.title"><span class="tx">{{ it.row.label }}</span><em v-if="sort !== 'group'">{{ it.row.groupLabel }}</em></span>
            <span class="track">
              <i v-if="link(it.row)" class="link" :style="link(it.row)!" />
              <span v-if="it.row.p !== null" class="dw" :style="{ '--x': `${X(it.row.p)}%` }"><i class="dot p" /></span>
              <span v-if="it.row.e !== null" class="dw" :style="{ '--x': `${X(it.row.e)}%` }"><i class="dot e" :class="{ warn: over(it.row.e) }" /></span>
            </span>
          </template>
        </div>
      </TransitionGroup>
      <div v-if="pending" class="pending"><span class="lab">还有 <b class="num">{{ pending }}</b> 组在跑</span><span class="track"><i /></span></div>
      <div class="axis" aria-hidden="true">
        <span v-for="t in scale.ticks" :key="t" class="num" :style="{ left: `${X(t)}%` }">{{ fmtNum(t, 0) }}</span>
        <em>{{ unit }}</em>
      </div>
    </div>
    <ChartTip :show="!!current" :x="tip.x" :y="tip.y" :flip="tip.flip" :below="tip.below">
      <slot v-if="current" name="tip" :row="current" />
    </ChartTip>
  </div>
</template>

<style scoped>
.db { position: relative; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0 0 14px; font-size: var(--fs-footnote); color: var(--text-2); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend .dot { position: static; margin: 0; }
.legend .dash { width: 0; height: 12px; border-left: 1.5px dashed var(--text-muted); }
.plot { position: relative; }
.over { position: absolute; left: var(--lab); right: 0; top: 0; bottom: 26px; pointer-events: none; }
.grid { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--divider); }
.grid.z { background: var(--text-dim); opacity: 0.5; }
.thr { position: absolute; top: 0; bottom: 0; width: 0; border-left: 1.5px dashed var(--text-muted); transform-origin: top; }
.rows { position: relative; }
.item { display: grid; grid-template-columns: var(--lab) minmax(0, 1fr); align-items: center; min-height: 30px; border-radius: 8px; }
.item:not(.ghead) { cursor: pointer; }
.item > * { transition: opacity 0.18s var(--ease); }
.focus .item:not(.ghead):not(.on) > * { opacity: 0.3; }
.item.sel .lab .tx { color: var(--ink-text); font-weight: 600; }
.item:focus-visible { outline: none; background: var(--ink-soft); }
.ghead { min-height: 34px; padding-top: 8px; }
.gl { display: inline-flex; align-items: baseline; gap: 8px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text); }
.gl em { font-style: normal; font-weight: 400; color: var(--text-muted); }
.lab { display: flex; align-items: baseline; gap: 8px; min-width: 0; padding-right: 14px; font-size: var(--fs-footnote); color: var(--text-2); }
.lab .tx { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.lab em { flex: none; font-style: normal; font-size: var(--fs-caption); color: var(--text-muted); }
.track { position: relative; height: 30px; overflow: clip; overflow-clip-margin: 14px; } /* 点的外包层是整条轨道宽、靠平移定位，裁掉轨道外的部分以免撑出横向滚动 */
.link { position: absolute; top: 50%; height: 2px; margin-top: -1px; background: var(--ink); opacity: 0.35; transform-origin: var(--lo) center; }
.dw { position: absolute; inset: 0; transform: translateX(var(--x)); pointer-events: none; }
.dot { position: absolute; top: 50%; left: 0; width: 11px; height: 11px; margin: -5.5px 0 0 -5.5px; border-radius: 50%; display: inline-block; }
.dot.e { background: var(--ink); box-shadow: 0 0 0 2px var(--surface); }
.dot.p { background: var(--surface); border: 2px solid var(--ink); }
.dot.e.warn { box-shadow: 0 0 0 2px var(--surface), 0 0 0 3.5px var(--ochre); }
.pending { display: grid; grid-template-columns: var(--lab) minmax(0, 1fr); align-items: center; min-height: 30px; font-size: var(--fs-footnote); color: var(--text-muted); }
.pending .track i { position: absolute; left: 0; right: 0; top: 50%; height: 2px; margin-top: -1px; border-radius: 1px; background: linear-gradient(90deg, transparent, var(--ink-soft), transparent); background-size: 50% 100%; background-repeat: no-repeat; animation: shimmer 1.6s var(--ease) infinite; }
.axis { position: relative; height: 26px; margin-left: var(--lab); border-top: 1px solid var(--divider); }
.axis span { position: absolute; top: 6px; transform: translateX(-50%); font-size: var(--fs-caption); color: var(--text-muted); }
.axis em { position: absolute; right: 0; top: 22px; font-style: normal; font-size: var(--fs-caption); color: var(--text-muted); }

/* 进入视口：点从 0 滑到位置，连线随后展开，超线的点轻轻一跳；建议线从上往下画出 */
.db:not(.in) .dw, .db:not(.in) .link, .db:not(.in) .thr { opacity: 0; }
.in .dw { animation: db-slide 0.52s var(--spring-soft) backwards; animation-delay: calc(var(--i, 0) * 40ms + 60ms); }
.in .link { animation: grow 0.34s var(--ease-out) backwards; animation-delay: calc(var(--i, 0) * 40ms + 420ms); }
.in .dot.warn { animation: bounce 0.38s var(--spring) backwards; animation-delay: calc(var(--i, 0) * 40ms + 600ms); }
.in .thr { animation: draw-down 0.5s var(--ease-out) backwards; }
@keyframes db-slide { from { transform: translateX(var(--z)); opacity: 0; } 30% { opacity: 1; } }
@keyframes draw-down { from { transform: scaleY(0); } }
/* 排序切换：FLIP；新补进的行淡入 */
.db-move { transition: transform 0.5s var(--sheet); }
.db-enter-active { transition: opacity 0.3s var(--ease); }
.db-enter-from { opacity: 0; }
@media (prefers-reduced-motion: reduce) {
  .in .dw, .in .link, .in .dot.warn, .in .thr, .pending .track i { animation: none; }
  .db-move, .db-enter-active { transition: none; }
}
@media (max-width: 720px) { .db { --lab: 120px !important; } .lab em { display: none; } }
</style>
