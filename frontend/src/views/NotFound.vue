<script setup lang="ts">
// 404 页（R16-08）：墨滴标志、一句说明，回首页为主按钮；有上一页时可以返回
import { useRouter } from 'vue-router'
import LogoMark from '@/components/LogoMark.vue'

const router = useRouter()
const canBack = typeof window !== 'undefined' && window.history.length > 1
</script>

<template>
  <div class="page nf">
    <div class="surface panel rise">
      <LogoMark :size="40" label="课程辅导" />
      <div class="code num" aria-hidden="true">404</div>
      <h1>页面不存在</h1>
      <p class="sub">地址可能有误，或者这一页已经移走了。</p>
      <div class="acts">
        <RouterLink class="btn btn-primary" to="/">回到首页</RouterLink>
        <button v-if="canBack" type="button" class="btn btn-ghost" @click="router.back()">返回上一页</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.nf { display: grid; place-items: center; min-height: 70vh; padding-top: 64px; }
.nf .panel { text-align: center; padding: 44px 48px 40px; display: grid; gap: 8px; justify-items: center; max-width: 420px; width: 100%; }
.code { margin-top: 14px; font-size: 13px; letter-spacing: 0.12em; color: var(--text-dim); }
h1 { margin: 0; font-size: 22px; }
.sub { margin: 0; color: var(--text-muted); font-size: 14px; }
.acts { display: flex; gap: 10px; margin-top: 18px; flex-wrap: wrap; justify-content: center; }
@media (max-width: 480px) { .nf .panel { padding: 36px 20px 32px; } }
</style>
