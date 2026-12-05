<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import LogoMark from '@/components/LogoMark.vue'
import { ApiError } from '@/api/client'
import { HOME, useAuth } from '@/stores/auth'

const auth = useAuth()
const router = useRouter()
const route = useRoute()
const login = ref('')
const code = ref('')
const busy = ref(false)
const err = ref('')
const first = ref<HTMLInputElement>()
const shaking = ref(false)
onMounted(() => first.value?.focus())

async function submit() {
  err.value = ''
  busy.value = true
  try {
    const me = await auth.login(login.value.trim(), code.value.trim().toUpperCase())
    const next = route.query.next as string | undefined
    router.replace(next && next.startsWith('/') ? next : HOME[me.user.role])
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : '登录失败，请重试。'
    // 和系统登录窗口一样：输错时表单左右摇一下
    shaking.value = false
    requestAnimationFrame(() => { shaking.value = true })
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="wrap">
    <div class="aurora" aria-hidden="true"><i class="a1" /><i class="a2" /><i class="a3" /></div>
    <div class="grid-bg" aria-hidden="true" />
    <form class="card" :class="{ shake: shaking }" @submit.prevent="submit" @animationend.self="shaking = false">
      <div class="icon stagger"><LogoMark :size="56" label="标志" /></div>
      <h1 class="rise" style="--i: 1">欢迎回来</h1>
      <p class="lead rise" style="--i: 2">写代码、运行、提问。导师会先核对讲义再回答。</p>
      <label class="field rise" style="--i: 3">
        <span>账号</span>
        <input ref="first" v-model="login" class="input num" autocomplete="username" placeholder="如 S017" required maxlength="20" autofocus />
      </label>
      <label class="field rise" style="--i: 4">
        <span>邀请码</span>
        <input v-model="code" class="input num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
      </label>
      <p v-if="err" class="err" role="alert">{{ err }}</p>
      <p v-else class="hint rise" style="--i: 5">使用发给你的账号和邀请码。</p>
      <button class="btn btn-primary go rise" style="--i: 6" :disabled="busy || !login || !code" type="submit">
        <span v-if="busy" class="spinner dark" aria-hidden="true" />{{ busy ? '正在登录…' : '进入' }}<Icon v-if="!busy" name="arrow" :size="16" />
      </button>
      <ul class="points rise" style="--i: 7">
        <li><span class="pi"><Icon name="play" :size="14" /></span>回答前先运行你的代码并核对</li>
        <li><span class="pi"><Icon name="check" :size="14" /></span>说错了会明确更正</li>
        <li><span class="pi"><Icon name="shield" :size="14" /></span>不会因为坚持而改口</li>
      </ul>
    </form>
  </div>
</template>

<style scoped>
/* 登录页（DOC-07 4.0 第 5.4 节）：淡紫底上两团缓慢漂移的紫青光晕与一层很淡的点阵，中间一张白色卡片；减少动态效果时静止 */
.wrap { position: relative; min-height: 100vh; display: grid; place-items: center; padding: 48px var(--gutter); overflow: hidden; isolation: isolate; background: var(--bg); }
.aurora { position: absolute; inset: 0; z-index: -2; pointer-events: none; }
.aurora i { position: absolute; width: 50vmax; height: 50vmax; border-radius: 50%; filter: blur(100px); opacity: 0.3; animation: drift 26s var(--ease) infinite alternate; }
.aurora .a1 { left: -14vmax; top: -18vmax; background: #7c3aed; }
.aurora .a2 { right: -16vmax; bottom: -20vmax; background: #06b6d4; opacity: 0.24; animation-duration: 32s; animation-direction: alternate-reverse; }
.aurora .a3 { left: 30vw; top: 40vh; width: 30vmax; height: 30vmax; background: #a78bfa; opacity: 0.18; animation-duration: 38s; }
.grid-bg { position: absolute; inset: 0; z-index: -1; pointer-events: none; background-image: radial-gradient(rgba(30, 27, 75, 0.09) 1px, transparent 1px); background-size: 22px 22px; mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%); -webkit-mask-image: radial-gradient(ellipse at center, #000 30%, transparent 75%); }
@keyframes drift { 0% { transform: translate(0, 0) scale(1); } 50% { transform: translate(6vmax, 4vmax) scale(1.08); } 100% { transform: translate(-4vmax, 7vmax) scale(0.96); } }
@media (prefers-reduced-motion: reduce) { .aurora i { animation: none; } }
@media (prefers-reduced-transparency: reduce) { .aurora { display: none; } }

.card { width: 100%; max-width: 420px; display: grid; gap: 14px; padding: 36px 32px 28px; border-radius: var(--r-panel); background: var(--surface); border: 1px solid var(--border); box-shadow: var(--shadow-xl); }
.icon { margin-bottom: 4px; width: fit-content; border-radius: 14px; box-shadow: 0 12px 28px -10px rgba(124, 58, 237, 0.6); }
h1 { font-size: 1.75rem; }
.lead { margin: -6px 0 6px; color: var(--text-muted); font-size: var(--fs-callout); }
.code { letter-spacing: 2px; }
.hint { margin: -4px 0 0; font-size: var(--fs-footnote); color: var(--text-muted); }
.err { margin: -4px 0 0; color: var(--drift-soft); font-size: var(--fs-subhead); }
.go { width: 100%; min-height: 46px; font-size: var(--fs-body); margin-top: 4px; }
.spinner.dark { border-color: rgba(4, 19, 26, 0.25); border-top-color: var(--on-cta); }
.points { list-style: none; padding: 18px 0 0; margin: 8px 0 0; border-top: 1px solid var(--divider); display: grid; gap: 10px; color: var(--text-2); font-size: var(--fs-subhead); }
.points li { display: flex; align-items: center; gap: 10px; }
.pi { width: 26px; height: 26px; border-radius: 7px; display: grid; place-items: center; background: var(--tint-soft); color: var(--tint); }
@media (max-width: 480px) { .card { padding: 28px 20px 22px; } }
</style>
