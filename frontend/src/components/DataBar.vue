<script setup lang="ts">
// 数据条（DOC-07 第 5 节）：8px 高、圆角 4px，青→紫渐变带柔光；从左向右生长
import { computed } from 'vue'
import { stagger } from '@/composables/useMotion'

const props = defineProps<{ value: number; max: number; index?: number; color?: string }>()
const pct = computed(() => (props.max > 0 ? Math.max(2, (props.value / props.max) * 100) : 0))
</script>

<template>
  <div class="track" role="presentation">
    <div class="fill grow" :style="{ width: pct + '%', ...(color ? { background: color, boxShadow: `0 0 12px ${color}55` } : {}), ...stagger(index || 0) }" />
  </div>
</template>

<style scoped>
.track { height: 8px; border-radius: 4px; background: rgba(255, 255, 255, 0.06); overflow: hidden; }
.fill { height: 100%; border-radius: 4px; background: var(--accent-grad); box-shadow: 0 0 12px rgba(94, 234, 212, 0.35); }
</style>
