<script setup lang="ts">
// 误解时间线（第 15 轮 R15-06）：一行一个误解，横轴按日期排开的对话（同一天里有几段对话就并排几列）。
// 某段对话里估计过这个误解就打一个点：赭色实心表示那时还在，墨蓝空心表示那时已经消除；同一行的点之间连一条淡线。
// 悬停一个点写出是哪段对话、什么时候、当时怎样；点一下进入那段对话的那一轮。进入视口时点从左到右依次出现，连线随后描出。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ChartTip from './ChartTip.vue'
import { useHoverTip, useInView } from '@/composables/useChart'

type Pt = { conversation_id: number; seq: number; level: number; at: string }
const props = defineProps<{
  rows: { key: string; label: string; active: boolean; where?: string; points: Pt[] }[]
  conversations: { id: number; title: string }[]
  threshold?: number
}>()
const router = useRouter()
const THR = computed(() => props.threshold ?? 0.5)
const box = ref<HTMLElement>()
const shown = useInView(box)
const { hover, tip, move, focusAt, leave } = useHoverTip(box)

// 本地时间的日期和时刻（与页面其他时间一致）
const p2 = (n: number) => String(n).padStart(2, '0')
const dayOf = (iso: string) => { const d = new Date(iso); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}` }
const hm = (iso: string) => { const d = new Date(iso); return `${p2(d.getHours())}:${p2(d.getMinutes())}` }
const md = (d: string) => { const [, m, day] = d.split('-'); return `${Number(m)}月${Number(day)}日` }

// 列：按时间排好的（日期, 对话）
const cols = computed(() => {
  const m = new Map<string, { key: string; day: string; cid: number; at: string }>()
  for (const r of props.rows) for (const p of r.points) {
    const k = `${dayOf(p.at)}#${p.conversation_id}`
    const c = m.get(k)
    if (!c || p.at < c.at) m.set(k, { key: k, day: dayOf(p.at), cid: p.conversation_id, at: p.at })
  }
  return [...m.values()].sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : a.cid - b.cid))
})
const colIdx = computed(() => new Map(cols.value.map((c, i) => [c.key, i])))
const X = (i: number) => ((i + 0.5) / Math.max(1, cols.value.length)) * 100
// 日期分段：每天占哪几列
const days = computed(() => {
  const out: { day: string; from: number; to: number }[] = []
  cols.value.forEach((c, i) => {
    const last = out[out.length - 1]
    if (last && last.day === c.day) last.to = i
    else out.push({ day: c.day, from: i, to: i })
  })
  return out
})
const seps = computed(() => days.value.slice(1).map((d) => (d.from / Math.max(1, cols.value.length)) * 100))
// 横轴只标日期（R15-09）：按轨道实际宽度决定写“12月16日”还是“12/16”，放不下的日期跳过，不重叠也不截断
const axTrack = ref<HTMLElement>()
const axW = ref(0)
let ro: ResizeObserver | undefined
watch(axTrack, (el) => {
  ro?.disconnect()
  if (!el || typeof ResizeObserver === 'undefined') return
  ro = new ResizeObserver(([e]) => { axW.value = e.contentRect.width })
  ro.observe(el)
}, { flush: 'post' })
onBeforeUnmount(() => ro?.disconnect())
/** 点的可点区域不超过一列宽（最小 12px），对话多、列窄时相邻两个点的可点区域不互相盖住。 */
const hit = computed(() => `${Math.max(12, Math.min(24, Math.floor((axW.value || 300) / Math.max(1, cols.value.length))))}px`)
const sd = (d: string) => { const [, m, day] = d.split('-'); return `${Number(m)}/${Number(day)}` }
const dayLabels = computed(() => {
  const n = Math.max(1, cols.value.length), W = axW.value || 300
  const FONT = 12
  const longW = (t: string) => [...t].reduce((a, ch) => a + (/[\x00-\x7f]/.test(ch) ? FONT * 0.6 : FONT), 0)
  const fmt = days.value.every((d) => ((d.to - d.from + 1) / n) * W >= longW(md(d.day)) + 10) ? md : sd
  const out: { day: string; text: string; left: number; anchor: 'start' | 'mid' | 'end' }[] = []
  let prevRight = -Infinity
  for (const d of days.value) {
    const text = fmt(d.day), w = longW(text)
    let c = ((d.from + d.to + 1) / 2 / n) * W
    let anchor: 'start' | 'mid' | 'end' = 'mid'
    if (c - w / 2 < 0) { c = 0; anchor = 'start' } else if (c + w / 2 > W) { c = W; anchor = 'end' }
    const l = anchor === 'start' ? c : anchor === 'end' ? c - w : c - w / 2
    if (l < prevRight + 8) continue
    prevRight = l + w
    out.push({ day: d.day, text, left: (c / W) * 100, anchor })
  }
  return out
})
const title = (cid: number) => props.conversations.find((c) => c.id === cid)?.title || `对话 ${cid}`

// 每行每列取那段对话里最后一次估计
const dots = computed(() => props.rows.map((r) => {
  const by = new Map<number, Pt>()
  for (const p of r.points) {
    const i = colIdx.value.get(`${dayOf(p.at)}#${p.conversation_id}`)!
    const cur = by.get(i)
    if (!cur || p.seq >= cur.seq) by.set(i, p)
  }
  const list = [...by.entries()].sort((a, b) => a[0] - b[0]).map(([i, p]) => ({ i, p, on: p.level >= THR.value, id: `${r.key}@${i}` }))
  return { row: r, list, span: list.length > 1 ? [X(list[0].i), X(list[list.length - 1].i)] : null }
}))
const current = computed(() => {
  if (!hover.value) return null
  for (const d of dots.value) for (const x of d.list) if (x.id === hover.value) return { row: d.row, x }
  return null
})
const focusRow = computed(() => current.value?.row.key ?? null)
function open(p: Pt) { router.push({ path: `/teach/conversations/${p.conversation_id}`, hash: `#t${p.seq}` }) }
const aria = computed(() => '误解变化：' + props.rows.map((r) => `${r.label}，${r.active ? '仍有' : '已消除'}`).join('；'))
</script>

<template>
  <div ref="box" class="mt" :class="{ in: shown, focus: focusRow }" :style="{ '--hit': hit }" @pointerleave="leave">
    <div class="legend" aria-hidden="true">
      <span><i class="dot on" />那时还在</span>
      <span><i class="dot" />那时已消除</span>
    </div>
    <div class="plot" role="list" :aria-label="aria">
      <div v-for="(d, ri) in dots" :key="d.row.key" class="row" :class="{ on: focusRow === d.row.key }" role="listitem" :style="{ '--r': ri }">
        <span class="lab" :title="d.row.where ? `${d.row.label}（${d.row.where}）` : d.row.label">
          <i class="state" :class="{ on: d.row.active }" aria-hidden="true" /><span class="tx" :class="{ gone: !d.row.active }">{{ d.row.label }}</span><em v-if="!d.row.active" class="gone-tag">已消除</em>
        </span>
        <span class="track">
          <i v-for="l in seps" :key="l" class="sep" :style="{ left: `${l}%` }" aria-hidden="true" />
          <i v-if="d.span" class="link" :style="{ left: `${d.span[0]}%`, width: `${d.span[1] - d.span[0]}%` }" />
          <button v-for="x in d.list" :key="x.id" type="button" class="pt" :style="{ left: `${X(x.i)}%`, '--c': x.i }"
                  :aria-label="`${title(x.p.conversation_id)}，${md(dayOf(x.p.at))} ${hm(x.p.at)}，${x.on ? '还在' : '已消除'}`"
                  @pointermove="move($event, x.id)" @focus="focusAt($event.target as HTMLElement, x.id)" @blur="leave" @click="open(x.p)">
            <i class="dot" :class="{ on: x.on }" />
          </button>
        </span>
      </div>
      <div class="axis" aria-hidden="true">
        <span class="lab" />
        <span ref="axTrack" class="track">
          <i v-for="l in seps" :key="l" class="sep" :style="{ left: `${l}%` }" />
          <span v-for="d in dayLabels" :key="d.day" class="day num" :class="d.anchor" :style="{ left: `${d.left}%` }">{{ d.text }}</span>
        </span>
      </div>
    </div>
    <ChartTip :show="!!current" :x="tip.x" :y="tip.y" :flip="tip.flip" :below="tip.below">
      <template v-if="current">
        <span class="t">{{ title(current.x.p.conversation_id) }}</span>
        <span class="ln m">{{ md(dayOf(current.x.p.at)) }} {{ hm(current.x.p.at) }} · 第 {{ current.x.p.seq }} 轮</span>
        <span class="ln" :class="current.x.on ? 'warn' : ''">{{ current.x.on ? '那时还持有这个误解' : '那时已经消除' }}</span>
      </template>
    </ChartTip>
  </div>
</template>

<style scoped>
.mt { position: relative; --lab: minmax(120px, 52%); }
.legend { display: flex; gap: 16px; margin: 0 0 10px; font-size: var(--fs-footnote); color: var(--text-2); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.plot { position: relative; display: grid; grid-template-columns: var(--lab) minmax(0, 1fr); column-gap: 14px; }
.row, .axis { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; align-items: center; min-height: 34px; transition: opacity 0.2s var(--ease); }
.row + .row { border-top: 1px solid var(--divider); }
.focus .row:not(.on) { opacity: 0.3; }
.lab { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: var(--fs-subhead); color: var(--text); }
.tx { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tx.gone { color: var(--text-muted); }
.gone-tag { flex-shrink: 0; font-style: normal; font-size: var(--fs-caption); color: var(--text-muted); padding: 0 6px; border-radius: var(--r-tag); background: var(--fill); }
.state { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; background: var(--text-dim); }
.state.on { background: var(--ochre); }
.track { position: relative; height: 34px; }
.sep { position: absolute; top: 0; bottom: 0; border-left: 1px dashed var(--divider); }
.link { position: absolute; top: 50%; height: 2px; margin-top: -1px; border-radius: 1px; background: var(--ink-soft); transform-origin: left; transform: scaleX(0); }
.pt { position: absolute; top: 50%; width: var(--hit, 24px); height: 24px; margin: -12px 0 0 calc(var(--hit, 24px) / -2); padding: 0; border: none; background: none; display: grid; place-items: center; cursor: pointer; border-radius: 50%; }
.pt:focus-visible { outline: 2px solid var(--focus, var(--ink)); outline-offset: 0; }
.dot { width: 11px; height: 11px; border-radius: 50%; display: block; background: var(--surface); box-shadow: inset 0 0 0 2px var(--ink); }
.dot.on { background: var(--ochre); box-shadow: none; }
.legend .dot { width: 9px; height: 9px; }
.pt .dot { transform: scale(0); }
@media (hover: hover) { .pt:hover .dot { transform: scale(1.3) !important; } }
.pt .dot { transition: transform 0.2s var(--spring); }
.axis { min-height: 0; padding-top: 6px; border-top: 1px solid var(--divider); }
.axis .track { height: 24px; }
.day { position: absolute; top: 4px; transform: translateX(-50%); font-size: var(--fs-caption); color: var(--text-muted); font-weight: 600; white-space: nowrap; }
.day.start { transform: none; } .day.end { transform: translateX(-100%); }
/* 进入视口：点按列依次弹出（每列 40ms，每行再错开 30ms），连线在点之后描出 */
.in .pt .dot { animation: mt-pop 0.42s var(--spring) both; animation-delay: calc(var(--c) * 40ms + var(--r) * 30ms + 80ms); transform: none; }
.in .link { animation: mt-link 0.5s var(--ease-out) forwards; animation-delay: calc(var(--r) * 30ms + 320ms); }
@keyframes mt-pop { from { transform: scale(0); } to { transform: scale(1); } }
@keyframes mt-link { to { transform: scaleX(1); } }
@media (prefers-reduced-motion: reduce) {
  .pt .dot, .in .pt .dot { animation: none; transform: none; }
  .link, .in .link { animation: none; transform: none; }
}
</style>
