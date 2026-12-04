<script setup lang="ts">
// 统计块（DOC-07 2.2 第 5 节）：仿“健康”App 的摘要卡。上方是同色的图标与名称，中间是圆体大数字，
// 下面是说明；给了 spark 时右下角画一条走势小图，进入时描线。颜色只标出指标的类别，数字本身用正文色。
import { computed, toRef } from 'vue'
import Icon from './Icon.vue'
import { stagger, useCountUp } from '@/composables/useMotion'

const props = defineProps<{
  label: string; value: number | null | undefined; unit?: string; hint?: string; tone?: string; icon?: string; index?: number; delta?: number | null; spark?: number[]
}>()
const shown = useCountUp(toRef(props, 'value'), 800)
const text = computed(() => (props.value === null || props.value === undefined ? '—' : Math.round(shown.value).toLocaleString('zh-CN')))
const TONE: Record<string, [string, string]> = {
  series: ['var(--series-1)', 'var(--series-1)'], drift: ['var(--drift)', 'var(--drift-soft)'], fix: ['var(--fix)', 'var(--fix)'],
  evidence: ['var(--evidence)', 'var(--evidence)'], pressure: ['var(--pressure)', 'var(--pressure)'], question: ['var(--question)', 'var(--question-soft)'],
}
const color = computed(() => TONE[props.tone || ''] || ['var(--violet)', 'var(--violet)'])
// 走势小图：72×28 的折线与渐隐面积
const W = 72, H = 28
const path = computed(() => {
  const s = props.spark || []
  if (s.length < 2) return null
  const max = Math.max(1, ...s), step = W / (s.length - 1)
  const pts = s.map((v, i) => [i * step, H - 2 - (v / max) * (H - 4)])
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  return { line, area: `${line} L${W} ${H} L0 ${H} Z`, end: pts[pts.length - 1] }
})
const gid = `sp-${Math.random().toString(36).slice(2, 8)}`
</script>

<template>
  <section class="tile surface rise" :style="[stagger(index || 0), { '--c': color[0], '--c-text': color[1] }]" :aria-label="`${label}：${value ?? '无数据'}`">
    <div class="lbl"><span v-if="icon" class="chip"><Icon :name="icon" :size="13" /></span>{{ label }}</div>
    <div class="body">
      <div>
        <div class="val rounded">{{ text }}<small v-if="unit && value !== null && value !== undefined" class="unit">{{ unit }}</small></div>
        <div class="foot">
          <span v-if="delta !== undefined && delta !== null" class="delta num" :class="{ up: delta > 0, down: delta < 0 }">{{ delta > 0 ? '+' : '' }}{{ delta }}</span>
          <span v-if="hint" class="muted">{{ hint }}</span>
        </div>
      </div>
      <svg v-if="path" class="spark" :width="W" :height="H" :viewBox="`0 0 ${W} ${H}`" aria-hidden="true">
        <defs><linearGradient :id="gid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity="0.28" /><stop offset="1" stop-color="currentColor" stop-opacity="0" /></linearGradient></defs>
        <path class="area" :d="path.area" :fill="`url(#${gid})`" />
        <path class="line" :d="path.line" pathLength="1" />
        <circle :cx="path.end[0]" :cy="path.end[1]" r="2.6" class="dot" />
      </svg>
    </div>
  </section>
</template>

<style scoped>
.tile { padding: 14px 18px 14px; display: grid; gap: 6px; align-content: start; }
.lbl { display: flex; align-items: center; gap: 7px; font-size: var(--fs-subhead); font-weight: 600; color: var(--c-text); }
.chip { width: 22px; height: 22px; border-radius: 7px; display: grid; place-items: center; background: var(--c); color: var(--surface); }
.chip :deep(.ico) { stroke-width: 2.2; }
.body { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 4px 10px; }
/* 窄卡片里说明文字先占满一行，走势小图换到下面，不把说明挤成一字一行 */
.body > div { flex: 1 1 130px; min-width: 0; }
.val { font-size: 2.375rem; font-weight: 700; line-height: 1.05; color: var(--text); }
.unit { font-size: 1.125rem; font-weight: 600; margin-left: 2px; color: var(--text-2); }
.foot { display: flex; gap: 8px; font-size: var(--fs-footnote); min-height: 18px; margin-top: 4px; }
.delta { color: var(--text-muted); }
.delta.up { color: var(--pressure); }
.delta.down { color: var(--fix); }
.spark { flex-shrink: 0; color: var(--c); overflow: visible; margin-bottom: 4px; }
.line { fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 0.9s var(--ease-out) forwards; animation-delay: calc(var(--i, 0) * 60ms + 200ms); }
.area { opacity: 0; animation: fade 0.6s var(--ease) forwards; animation-delay: calc(var(--i, 0) * 60ms + 600ms); }
.dot { fill: currentColor; opacity: 0; animation: pop 0.4s var(--spring) forwards; animation-delay: calc(var(--i, 0) * 60ms + 900ms); transform-box: fill-box; transform-origin: center; }
@keyframes draw { to { stroke-dashoffset: 0; } }
/* 减少动态效果时不描线，整条小图直接淡入 */
@media (prefers-reduced-motion: reduce) { .line { animation: fade 0.2s var(--ease) both; stroke-dashoffset: 0; } .dot { animation: fade 0.2s var(--ease) forwards; } }
</style>
