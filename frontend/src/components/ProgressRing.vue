<script setup lang="ts">
// 进度环（DOC-07 第 5 节）：锥形渐变环 + 中心数字，外圈一道缓慢旋转的光
const props = defineProps<{ done: number; total: number; active?: boolean; size?: number }>()
const pct = () => (props.total ? Math.min(100, (props.done / props.total) * 100) : 0)
</script>

<template>
  <div class="pr" :style="{ width: (size || 168) + 'px', height: (size || 168) + 'px', '--p': pct() + '%' }"
       role="progressbar" :aria-valuenow="done" aria-valuemin="0" :aria-valuemax="total" :aria-label="`进度 ${done}/${total}`">
    <div v-if="active" class="orbit" aria-hidden="true" />
    <div class="ring" aria-hidden="true" />
    <div class="center">
      <div class="big num">{{ Math.round(pct()) }}<small>%</small></div>
      <div class="muted num">{{ done }} / {{ total }}</div>
    </div>
  </div>
</template>

<style scoped>
.pr { position: relative; display: grid; place-items: center; }
.ring { position: absolute; inset: 0; border-radius: 50%; background: conic-gradient(#5eead4 0, #a78bfa var(--p), rgba(255, 255, 255, 0.07) var(--p)); mask: radial-gradient(circle, transparent 62%, #000 63%); -webkit-mask: radial-gradient(circle, transparent 62%, #000 63%); transition: background 0.6s; }
.orbit { position: absolute; inset: -8px; border-radius: 50%; background: conic-gradient(from 0deg, transparent 0 80%, rgba(94, 234, 212, 0.55) 92%, transparent 100%); mask: radial-gradient(circle, transparent 69%, #000 70%, #000 72%, transparent 73%); -webkit-mask: radial-gradient(circle, transparent 69%, #000 70%, #000 72%, transparent 73%); animation: spin 6s linear infinite; }
.center { text-align: center; }
.big { font-size: 38px; font-weight: 700; line-height: 1; }
.big small { font-size: 16px; color: var(--text-muted); margin-left: 2px; }
.center .muted { font-size: 12px; margin-top: 6px; }
</style>
