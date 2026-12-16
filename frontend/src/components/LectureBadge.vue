<script setup lang="ts">
// 讲义徽标（DOC-07 5.20 第 5.2 节，第 12 轮 U12-01；第 13 轮改为墨块）：所有讲义同一种墨色块、白色字形，只用字形区分文件类型（PDF / W / P / MD / TXT）。
// 不再按讲义轮换颜色（一屏里不出现“青一块紫一块”）；示例讲义只在标题旁加一个描边小标签“示例”。读屏读讲义名，徽标本身隐藏。
import { computed } from 'vue'

const props = defineProps<{ id?: number; type?: string | null; size?: number }>()
const GLYPH: Record<string, string> = { pdf: 'PDF', docx: 'W', pptx: 'P', md: 'MD', txt: 'TXT', sample: '例' }
const s = computed(() => props.size || 40)
const glyph = computed(() => GLYPH[props.type || ''] || '讲')
</script>

<template>
  <span class="lb" aria-hidden="true"
        :style="{ width: `${s}px`, height: `${s}px`, fontSize: `${Math.round(s * (glyph.length > 2 ? 0.26 : 0.34))}px`, borderRadius: `${Math.round(s * 0.26)}px` }">{{ glyph }}</span>
</template>

<style scoped>
.lb {
  display: grid; place-items: center; flex-shrink: 0; color: var(--on-tint); background: var(--brand-grad);
  box-shadow: inset 0 1px 0 rgba(245, 247, 252, 0.18), 0 6px 14px -8px rgba(20, 37, 106, 0.7); font-family: var(--font-display); font-weight: 700; letter-spacing: 0.02em;
}
@supports (corner-shape: superellipse(1.5)) { .lb { corner-shape: superellipse(1.5); } }
</style>
