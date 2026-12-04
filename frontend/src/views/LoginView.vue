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
    <form class="card glass" :class="{ shake: shaking }" @submit.prevent="submit" @animationend.self="shaking = false">
      <div class="icon pop"><LogoMark :size="76" label="标志" /></div>
      <h1 class="rise" style="--i: 2">登录</h1>
      <p class="lead rise" style="--i: 3">写代码、运行、提问。导师会先核对再回答。</p>
      <div class="group rise" style="--i: 4">
        <label class="cell">
          <span>账号</span>
          <input ref="first" v-model="login" class="num" autocomplete="username" placeholder="如 S017" required maxlength="20" autofocus />
        </label>
        <label class="cell">
          <span>邀请码</span>
          <input v-model="code" class="num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
        </label>
      </div>
      <p v-if="err" class="err" role="alert">{{ err }}</p>
      <p v-else class="hint rise" style="--i: 5">使用发给你的账号和邀请码。</p>
      <button class="btn btn-primary go rise" style="--i: 6" :disabled="busy || !login || !code" type="submit">
        <span v-if="busy" class="spinner light" aria-hidden="true" />{{ busy ? '正在登录…' : '进入' }}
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
.wrap { position: relative; min-height: 100vh; display: grid; place-items: center; padding: 48px var(--gutter); overflow: hidden; isolation: isolate; }
/* 登录页是唯一的“开场”：背后几团缓慢漂移的柔光，给玻璃面板一点可折射的颜色；减少动态效果时静止 */
.aurora { position: absolute; inset: 0; z-index: -1; pointer-events: none; }
.aurora i { position: absolute; width: 54vmax; height: 54vmax; border-radius: 50%; filter: blur(110px); opacity: 0.38; animation: drift 26s var(--ease) infinite alternate; }
.aurora .a1 { left: -12vmax; top: -16vmax; background: var(--brand-a); }
.aurora .a2 { right: -14vmax; top: 4vmax; background: var(--brand-b); animation-duration: 32s; animation-direction: alternate-reverse; }
.aurora .a3 { left: 22vw; bottom: -26vmax; background: #38bdf8; opacity: 0.32; animation-duration: 38s; }
@keyframes drift { 0% { transform: translate(0, 0) scale(1); } 50% { transform: translate(6vmax, 4vmax) scale(1.08); } 100% { transform: translate(-4vmax, 7vmax) scale(0.96); } }
@media (prefers-color-scheme: dark) { .aurora i { opacity: 0.26; } .aurora .a3 { opacity: 0.2; } }
@media (prefers-reduced-motion: reduce) { .aurora i { animation: none; } }
@media (prefers-reduced-transparency: reduce) { .aurora { display: none; } }

.card { width: 100%; max-width: 420px; display: grid; gap: 14px; justify-items: center; text-align: center; padding: 36px 32px 28px; border-radius: 30px; background: var(--glass); }
@supports (corner-shape: superellipse(1.5)) { .card { border-radius: 38px; } }
.icon { margin-bottom: 6px; border-radius: 18px; box-shadow: 0 14px 30px -12px color-mix(in srgb, var(--brand-b) 70%, transparent), 0 4px 10px -4px rgba(0, 0, 0, 0.2); }
h1 { font-size: 1.875rem; }
.lead { margin: -8px 0 8px; color: var(--text-muted); font-size: var(--fs-callout); }
.group { width: 100%; background: var(--surface); border-radius: var(--r-card); box-shadow: var(--shadow-card); overflow: hidden; text-align: left; }
.cell { display: grid; grid-template-columns: 64px 1fr; align-items: center; min-height: 50px; padding: 0 16px; gap: 12px; transition: background 0.2s; }
.cell + .cell { border-top: 0.5px solid var(--border); }
.cell span { font-size: var(--fs-body); color: var(--text); }
.cell input { border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-body); padding: 13px 0; min-width: 0; }
.cell input::placeholder { color: var(--text-dim); }
.cell input:focus { outline: none; }
.cell:focus-within { background: color-mix(in srgb, var(--tint) 7%, var(--surface)); }
.code { letter-spacing: 2px; }
.hint { margin: -6px 0 0; justify-self: start; padding-left: 16px; font-size: var(--fs-footnote); color: var(--text-muted); }
.err { margin: -6px 0 0; justify-self: start; padding-left: 16px; color: var(--drift-soft); font-size: var(--fs-subhead); }
.go { width: 100%; min-height: 46px; font-size: var(--fs-body); margin-top: 4px; }
.spinner.light { border-color: color-mix(in srgb, var(--on-tint) 30%, transparent); border-top-color: var(--on-tint); }
.points { list-style: none; padding: 18px 0 0; margin: 10px 0 0; width: 100%; border-top: 0.5px solid var(--border); display: grid; gap: 10px; color: var(--text-2); font-size: var(--fs-subhead); justify-items: start; }
.points li { display: flex; align-items: center; gap: 10px; }
.pi { width: 24px; height: 24px; border-radius: 7px; display: grid; place-items: center; background: color-mix(in srgb, var(--tint) 14%, transparent); color: var(--tint); }
@media (max-width: 480px) { .card { padding: 28px 20px 22px; } }
</style>
