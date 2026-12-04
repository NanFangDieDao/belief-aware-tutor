<script setup lang="ts">
// 图形标志：品牌渐变只出现在这里与“导师正在核对”的卡片边缘（DOC-07 2.0 第 2.3 节）
defineProps<{ size?: number; label?: string }>()
</script>

<template>
  <svg class="logo" :width="size || 28" :height="size || 28" viewBox="0 0 32 32" role="img" :aria-label="label || '首页'">
    <defs>
      <linearGradient id="lg-mark" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--brand-a)" /><stop offset="1" stop-color="var(--brand-b)" /></linearGradient>
    </defs>
    <rect x="0" y="0" width="32" height="32" rx="8" fill="url(#lg-mark)" />
    <path d="M8 21.5c2.8-7.4 5.6-10.6 8-10.6s5.2 3.2 8 10.6" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" />
    <circle cx="16" cy="10.6" r="2.4" fill="#fff" />
  </svg>
</template>

<style scoped>
.logo { display: block; flex-shrink: 0; }
</style>
