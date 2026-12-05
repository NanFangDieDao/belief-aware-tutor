<script setup lang="ts">
// 讲义徽标（DOC-07 4.0 第 5.2 节）：圆角方块（26% 圆角），按讲义编号取八种渐变之一（以设计方案的紫、靛、青为主），
// 中间是文件类型的白色字形。颜色只区分讲义，字形本身可读，颜色不是唯一线索；读屏读讲义名，徽标本身隐藏。
import { computed } from 'vue'

const props = defineProps<{ id: number; type?: string | null; size?: number }>()
const HUES: [string, string][] = [
  ['#a78bfa', '#7c3aed'], ['#22d3ee', '#0891b2'], ['#818cf8', '#4f46e5'], ['#c084fc', '#9333ea'],
  ['#38bdf8', '#0369a1'], ['#2dd4bf', '#0f766e'], ['#f472b6', '#be185d'], ['#fb923c', '#c2410c'],
]
const GLYPH: Record<string, string> = { pdf: 'PDF', docx: 'W', pptx: 'P', md: 'MD', txt: 'TXT', sample: '例' }
const hue = computed(() => HUES[(props.id * 5 + 3) % HUES.length])
const s = computed(() => props.size || 40)
const glyph = computed(() => GLYPH[props.type || ''] || '讲')
</script>

<template>
  <span class="lb" aria-hidden="true"
        :style="{ width: `${s}px`, height: `${s}px`, fontSize: `${Math.round(s * (glyph.length > 2 ? 0.27 : 0.36))}px`, borderRadius: `${Math.round(s * 0.26)}px`, background: `linear-gradient(160deg, ${hue[0]}, ${hue[1]})` }">{{ glyph }}</span>
</template>

<style scoped>
.lb {
  display: grid; place-items: center; flex-shrink: 0; color: #fff; font-family: var(--font-rounded); font-weight: 700; letter-spacing: 0.02em;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), inset 0 -1px 0 rgba(0, 0, 0, 0.08), 0 4px 10px -4px rgba(0, 0, 0, 0.25);
  text-shadow: 0 1px 1px rgba(0, 0, 0, 0.12);
}
@supports (corner-shape: superellipse(1.5)) { .lb { corner-shape: superellipse(1.5); } }
</style>
