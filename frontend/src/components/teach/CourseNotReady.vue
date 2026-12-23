<script setup lang="ts">
// 课程还没有保存设置时的提醒（U4-01）：学生此时不能开始对话。用在学情、邀请等教师页面顶部。
import Icon from '@/components/Icon.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
</script>

<template>
  <div v-if="auth.course && auth.course.configured === false" class="not-ready rise" role="alert">
    <Icon name="alert" :size="18" />
    <div>
      <b>《{{ auth.course.name }}》还没有保存设置</b>
    </div>
    <RouterLink class="btn btn-ghost btn-sm go" to="/teach/settings">去设置</RouterLink>
  </div>
</template>

<style scoped>
.not-ready { display: flex; gap: 12px; align-items: flex-start; margin-bottom: 16px; padding: 14px 16px; border-radius: var(--r-card);
  background: color-mix(in srgb, var(--pressure) 10%, var(--surface)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--pressure) 35%, transparent); }
.not-ready > :first-child { color: var(--pressure); flex-shrink: 0; margin-top: 2px; }
.not-ready div { display: grid; gap: 2px; flex: 1; }
.not-ready .go { flex-shrink: 0; margin: -4px 0; }
.not-ready span { color: var(--text-muted); font-size: var(--fs-subhead); }
</style>
