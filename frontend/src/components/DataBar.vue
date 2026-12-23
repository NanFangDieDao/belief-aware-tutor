<script setup lang="ts">
// 数据条（DOC-07 5.0 第 5 节）：6px 高的圆头墨色条，从左向右生长，墨色向右渐淡
import { computed } from 'vue'
import { stagger } from '@/composables/useMotion'

const props = defineProps<{ value: number; max: number; index?: number; color?: string }>()
const pct = computed(() => (props.max > 0 ? Math.max(2, (props.value / props.max) * 100) : 0))
</script>

<template>
  <div class="track" role="presentation">
    <div class="fill grow" :style="{ width: pct + '%', ...(color ? { background: color } : {}), ...stagger(index || 0) }" />
  </div>
</template>

<style scoped>
.track { height: 6px; border-radius: 3px; background: var(--fill); overflow: hidden; }
.fill { height: 100%; border-radius: 3px; background: linear-gradient(90deg, var(--tint), color-mix(in srgb, var(--tint) 55%, var(--surface))); }
</style>
