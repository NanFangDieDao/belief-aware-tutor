<script setup lang="ts">
// 进度环（DOC-07 5.0 第 5.2 节）：圆头墨色渐变环 + 中心细字重大数字（苹果“活动”式）；首次出现时从 0 描到当前进度，
// 中心百分数同时从 0 数上来（第 15 轮 R15-06）
import { computed } from 'vue'
import { useCountUp } from '@/composables/useMotion'
const gid = `ring-${Math.random().toString(36).slice(2, 8)}`
// color / track 给了就用实色（如墨带上的松绿浅色版本），否则是墨色渐变
const props = defineProps<{ done: number; total: number; active?: boolean; size?: number; color?: string; track?: string }>()
const pct = () => (props.total ? Math.min(100, (props.done / props.total) * 100) : 0)
const shown = useCountUp(computed(() => Math.round(pct())), 1000)
const R = 42
const C = 2 * Math.PI * R
</script>

<template>
  <div class="pr" :style="{ width: (size || 148) + 'px', height: (size || 148) + 'px' }"
       role="progressbar" :aria-valuenow="done" aria-valuemin="0" :aria-valuemax="total" :aria-label="`进度 ${done}/${total}`">
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <defs><linearGradient :id="gid" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4766c8" /><stop offset="1" stop-color="#14256a" /></linearGradient></defs>
      <circle cx="50" cy="50" :r="R" class="track" :style="track ? { stroke: track } : undefined" />
      <circle v-if="pct() > 0" cx="50" cy="50" :r="R" class="bar" :style="{ stroke: color || `url(#${gid})` }" :stroke-dasharray="C" :stroke-dashoffset="C * (1 - pct() / 100)" />
    </svg>
    <div class="center">
      <div class="big num">{{ Math.round(shown) }}<small>%</small></div>
      <div class="muted num">{{ done }} / {{ total }}</div>
    </div>
  </div>
</template>

<style scoped>
.pr { position: relative; display: grid; place-items: center; flex-shrink: 0; }
svg { position: absolute; inset: 0; transform: rotate(-90deg); }
circle { fill: none; stroke-width: 10; }
.track { stroke: var(--fill); }
.bar { stroke: var(--tint); stroke-linecap: round; transition: stroke-dashoffset 0.9s var(--ease-out); animation: ring-in 1.1s var(--ease-out) backwards 0.15s; filter: drop-shadow(0 2px 4px rgba(31, 58, 147, 0.25)); }
@keyframes ring-in { from { stroke-dashoffset: 264; } }
@media (prefers-reduced-motion: reduce) { .bar { animation: none; } }
.center { text-align: center; }
.big { font-family: var(--font-display); font-size: 2.25rem; font-weight: 300; line-height: 1; letter-spacing: -0.04em; }
.big small { font-size: var(--fs-headline); color: var(--text-muted); margin-left: 1px; }
.pr { color: inherit; }
.center .muted { font-size: var(--fs-footnote); margin-top: 4px; }
</style>
