<script setup lang="ts">
// 空状态（第 16 轮 R16-07，DOC-07 5.32）：淡墨圆底图标 + 一句标题 + 可选的一句补充 + 操作按钮。
// 用在“还没有模型 / 课程 / 对话”这类第一次使用时的页面，代替单独一行灰字。compact 用于卡片里。
import Icon from './Icon.vue'

defineProps<{ icon?: string; title: string; sub?: string; compact?: boolean }>()
</script>

<template>
  <div class="es" :class="{ compact }" role="status">
    <span class="ico" aria-hidden="true"><Icon :name="icon || 'sparkle'" :size="compact ? 18 : 22" /></span>
    <p class="t">{{ title }}</p>
    <p v-if="sub" class="s">{{ sub }}</p>
    <div v-if="$slots.default" class="act"><slot /></div>
  </div>
</template>

<style scoped>
.es { display: grid; justify-items: center; gap: 6px; padding: 56px 24px; text-align: center; animation: es-in 0.5s var(--spring-soft) both; }
.es.compact { padding: 28px 16px; }
.ico { width: 52px; height: 52px; border-radius: 50%; display: grid; place-items: center; color: var(--tint); background: var(--tint-soft); margin-bottom: 6px; }
.compact .ico { width: 40px; height: 40px; }
.t { margin: 0; font-size: var(--fs-headline); font-weight: 600; color: var(--text); }
.compact .t { font-size: var(--fs-subhead); }
.s { margin: 0; max-width: 34em; font-size: var(--fs-subhead); line-height: 1.6; color: var(--text-muted); }
.act { margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
@keyframes es-in { from { opacity: 0; transform: translateY(6px); } }
@media (prefers-reduced-motion: reduce) { .es { animation: none; } }
</style>
