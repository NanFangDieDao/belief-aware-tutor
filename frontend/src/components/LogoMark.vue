<script setup lang="ts">
// 图形标志：一滴蓝黑墨水（DOC-07 5.0 第 2.3 节）。出现在边栏顶部的课程名前与登录页。
// 只用墨色径向渐变与一道高光，不用多色渐变。
defineProps<{ size?: number; label?: string }>()
</script>

<template>
  <svg class="logo" :width="size || 28" :height="size || 28" viewBox="0 0 32 32" role="img" :aria-label="label || '首页'">
    <defs>
      <radialGradient id="lg-ink" cx="0.4" cy="0.36" r="0.75">
        <stop offset="0" stop-color="#4c6bd0" />
        <stop offset="0.5" stop-color="#1f3a93" />
        <stop offset="1" stop-color="#132460" />
      </radialGradient>
    </defs>
    <!-- 墨滴：圆润的一端在右上，收尖的一端指向左下，像刚落在纸上 -->
    <path d="M16 2.5c7.5 0 13.5 6 13.5 13.5S23.5 29.5 16 29.5H5.2a2.7 2.7 0 0 1-2.7-2.7V16C2.5 8.5 8.5 2.5 16 2.5Z" fill="url(#lg-ink)" />
    <ellipse cx="12.4" cy="10.2" rx="4.2" ry="2.6" transform="rotate(-32 12.4 10.2)" fill="#fff" fill-opacity="0.28" />
    <circle cx="20.6" cy="21" r="1.6" fill="#fff" fill-opacity="0.16" />
  </svg>
</template>

<style scoped>
.logo { display: block; flex-shrink: 0; filter: drop-shadow(0 6px 10px rgba(31, 58, 147, 0.32)); }
</style>
