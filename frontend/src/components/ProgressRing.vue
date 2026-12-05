<script setup lang="ts">
// 进度环（DOC-07 4.0 第 5.2 节）：圆头紫青渐变环 + 中心数字；进度变化时平滑过渡，不另加循环动效
const gid = `ring-${Math.random().toString(36).slice(2, 8)}`
const props = defineProps<{ done: number; total: number; active?: boolean; size?: number }>()
const pct = () => (props.total ? Math.min(100, (props.done / props.total) * 100) : 0)
const R = 42
const C = 2 * Math.PI * R
</script>

<template>
  <div class="pr" :style="{ width: (size || 148) + 'px', height: (size || 148) + 'px' }"
       role="progressbar" :aria-valuenow="done" aria-valuemin="0" :aria-valuemax="total" :aria-label="`进度 ${done}/${total}`">
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <defs><linearGradient :id="gid" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7c3aed" /><stop offset="1" stop-color="#06b6d4" /></linearGradient></defs>
      <circle cx="50" cy="50" :r="R" class="track" />
      <circle v-if="pct() > 0" cx="50" cy="50" :r="R" class="bar" :style="{ stroke: `url(#${gid})` }" :stroke-dasharray="C" :stroke-dashoffset="C * (1 - pct() / 100)" />
    </svg>
    <div class="center">
      <div class="big num">{{ Math.round(pct()) }}<small>%</small></div>
      <div class="muted num">{{ done }} / {{ total }}</div>
    </div>
  </div>
</template>

<style scoped>
.pr { position: relative; display: grid; place-items: center; flex-shrink: 0; }
svg { position: absolute; inset: 0; transform: rotate(-90deg); }
circle { fill: none; stroke-width: 9; }
.track { stroke: var(--fill); }
.bar { stroke: var(--tint); stroke-linecap: round; transition: stroke-dashoffset 0.6s var(--ease); }
.center { text-align: center; }
.big { font-family: var(--font-display); font-size: 2rem; font-weight: 700; line-height: 1; letter-spacing: -0.02em; }
.big small { font-size: var(--fs-headline); color: var(--text-muted); margin-left: 1px; }
.center .muted { font-size: var(--fs-footnote); margin-top: 4px; }
</style>
