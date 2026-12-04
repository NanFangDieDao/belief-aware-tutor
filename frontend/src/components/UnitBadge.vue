<script setup lang="ts">
// 单元徽标（DOC-07 2.1 第 5 节）：像 App 图标一样的圆角方块，按单元编号取一种渐变色，中间是圆体的单元代号。
// 颜色只用来区分单元，不表达状态；代号本身就能读出，颜色不是唯一的线索。
import { computed } from 'vue'

const props = defineProps<{ id: string; size?: number }>()
const HUES: [string, string][] = [
  ['#14b8a6', '#0f766e'], ['#38bdf8', '#0369a1'], ['#818cf8', '#4338ca'], ['#c084fc', '#7e22ce'],
  ['#f472b6', '#be185d'], ['#fb923c', '#c2410c'], ['#4ade80', '#15803d'], ['#2dd4bf', '#0e7490'],
]
const hue = computed(() => {
  let h = 0
  for (const ch of props.id) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return HUES[h % HUES.length]
})
const s = computed(() => props.size || 44)
</script>

<template>
  <span class="ub" aria-hidden="true" :style="{ width: `${s}px`, height: `${s}px`, fontSize: `${Math.round(s * 0.36)}px`, borderRadius: `${Math.round(s * 0.26)}px`, background: `linear-gradient(160deg, ${hue[0]}, ${hue[1]})` }">{{ id }}</span>
</template>

<style scoped>
.ub {
  display: grid; place-items: center; flex-shrink: 0; color: #fff; font-family: var(--font-rounded); font-weight: 700; letter-spacing: 0.02em;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), inset 0 -1px 0 rgba(0, 0, 0, 0.08), 0 4px 10px -4px rgba(0, 0, 0, 0.25);
  text-shadow: 0 1px 1px rgba(0, 0, 0, 0.12);
}
@supports (corner-shape: superellipse(1.5)) { .ub { corner-shape: superellipse(1.5); } }
</style>
