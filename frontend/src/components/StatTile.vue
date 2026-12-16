<script setup lang="ts">
// 统计块（DOC-07 5.0 第 5.2 节；第 13 轮 C-021 语义色）：KPI 卡片。tone 是指标的语义色
// （ink 学生与活跃 · teal 对话与提问 · pine 练习与掌握 · ochre 待处理 · seal 更正），同一指标在所有页面同色。
// 平时是该色约 10% 的淡底、实色图标与数字；放在墨带里（band）时是染了该色的玻璃块（不看字也分得出），
// 图标底是该色的浅色实色，白色数字，名称与走势线用该色的浅色版本；带里的块更矮，墨带整体不超过 300px。
// 给了 spark 时右下角画一条走势小图，进入时描线。
import { computed, toRef } from 'vue'
import Icon from './Icon.vue'
import { stagger, useCountUp } from '@/composables/useMotion'

const props = defineProps<{
  label: string; value: number | null | undefined; unit?: string; hint?: string; tone?: string; icon?: string; index?: number; delta?: number | null; spark?: number[]; band?: boolean
}>()
const shown = useCountUp(toRef(props, 'value'), 800)
const text = computed(() => (props.value === null || props.value === undefined ? '—' : Math.round(shown.value).toLocaleString('zh-CN')))
const TONES = ['ink', 'teal', 'pine', 'ochre', 'seal', 'neutral']
const tone = computed(() => (TONES.includes(props.tone || '') ? props.tone! : 'ink'))
const vars = computed(() => {
  const t = tone.value
  // neutral：数值为 0、没有要处理的事时用（如“待确认 0”，R13-25）
  if (t === 'neutral') return { '--c': 'var(--text-dim)', '--c-text': 'var(--text-2)', '--c-soft': 'var(--surface)', '--c-on': 'var(--on-band-2)', '--c-tint': 'var(--surface-2)' }
  return t === 'seal'
    ? { '--c': 'var(--seal)', '--c-text': 'var(--drift-soft)', '--c-soft': 'var(--seal-soft)', '--c-on': 'var(--seal-on)' }
    : { '--c': `var(--${t})`, '--c-text': `var(--${t}-text)`, '--c-soft': `var(--${t}-soft)`, '--c-on': `var(--${t}-on)`, '--c-tint': `var(--${t}-tint)` }
})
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
  <section class="tile stagger" :class="[band ? 'in-band' : 'surface', `t-${tone}`]" :style="[stagger(index || 0), vars]" :data-tone="tone" :aria-label="`${label}：${value ?? '无数据'}`">
    <div class="lbl"><span v-if="icon" class="chip"><Icon :name="icon" :size="13" /></span>{{ label }}</div>
    <div class="body">
      <div>
        <div class="val rounded">{{ text }}<small v-if="unit && value !== null && value !== undefined" class="unit">{{ unit }}</small></div>
        <div class="foot">
          <span v-if="delta !== undefined && delta !== null" class="delta num" :class="{ up: delta > 0, down: delta < 0 }">{{ delta > 0 ? '+' : '' }}{{ delta }}</span>
          <span v-if="hint" class="hint">{{ hint }}</span>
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
/* 统计块：淡语义底、实色图标与数字，右下角走势小图描线出现 */
.tile { position: relative; overflow: hidden; padding: 18px 20px 16px; display: grid; gap: 8px; align-content: start; transition: box-shadow var(--dur) var(--ease), transform 0.5s var(--spring-soft), background var(--dur) var(--ease); }
.tile.surface { background: linear-gradient(135deg, var(--c-tint, var(--c-soft)) 0%, var(--c-soft) 78%); box-shadow: 0 0 0 1px color-mix(in srgb, var(--c) 14%, transparent); }
@media (hover: hover) { .tile.surface:hover { box-shadow: 0 0 0 1px color-mix(in srgb, var(--c) 26%, transparent), var(--shadow-lg); transform: translateY(-2px); } }
.lbl { display: flex; align-items: center; gap: 8px; font-size: var(--fs-subhead); font-weight: 700; color: var(--c-text); }
.chip { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; background: var(--c); color: var(--on-band); box-shadow: 0 4px 10px -4px color-mix(in srgb, var(--c) 70%, transparent); }
.chip :deep(.ico) { stroke-width: 2.2; }
.body { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 4px 10px; }
.body > div { flex: 1 1 130px; min-width: 0; }
.val { font-size: 2.375rem; font-weight: 600; line-height: 1; color: var(--c-text); letter-spacing: -0.03em; }
.unit { font-size: 1rem; font-weight: 600; margin-left: 4px; color: var(--c-text); opacity: 0.8; letter-spacing: 0; }
.foot { display: flex; gap: 8px; font-size: var(--fs-footnote); min-height: 18px; margin-top: 8px; }
.hint { color: var(--text-2); }
.delta { color: var(--text-muted); font-weight: 700; }
.delta.up { color: var(--ochre-text); }
.delta.down { color: var(--pine-text); }
.spark { flex-shrink: 0; color: var(--c); overflow: visible; margin-bottom: 4px; }
/* 墨带里：染色玻璃块（该语义色浅色版本约 14%），实色浅色图标底，白字；比平时矮 */
.tile.in-band { border-radius: var(--r-card); padding: 13px 16px 12px; gap: 4px;
  background: color-mix(in srgb, var(--c-on) 14%, rgba(245, 247, 252, 0.03)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c-on) 32%, transparent); }
@media (hover: hover) { .tile.in-band:hover { background: color-mix(in srgb, var(--c-on) 20%, rgba(245, 247, 252, 0.05)); transform: translateY(-2px); } }
.in-band .lbl { color: var(--c-on); font-size: var(--fs-footnote); }
.in-band .chip { width: 22px; height: 22px; background: var(--c-on); color: var(--band-deep); box-shadow: none; }
.in-band .val { font-size: 2.125rem; color: var(--on-band); }
.in-band .unit { color: var(--on-band); }
.in-band .foot { margin-top: 4px; min-height: 16px; }
.in-band .hint, .in-band .delta { color: var(--on-band-2); }
.in-band .spark { color: var(--c-on); width: 64px; height: 24px; margin-bottom: 2px; }
.line { fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw-line 1s var(--ease-out) forwards; animation-delay: calc(var(--i, 0) * 60ms + 220ms); }
.area { opacity: 0; animation: fade 0.6s var(--ease) forwards; animation-delay: calc(var(--i, 0) * 60ms + 650ms); }
.dot { fill: currentColor; opacity: 0; animation: pop 0.45s var(--spring) forwards; animation-delay: calc(var(--i, 0) * 60ms + 950ms); transform-box: fill-box; transform-origin: center; }
@keyframes draw-line { to { stroke-dashoffset: 0; } }
@media (prefers-reduced-motion: reduce) { .line { animation: fade 0.2s var(--ease) both; stroke-dashoffset: 0; } .dot { animation: fade 0.2s var(--ease) forwards; } }
</style>
