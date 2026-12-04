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
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="wrap">
    <form class="card rise" @submit.prevent="submit">
      <LogoMark :size="64" label="标志" class="mark" />
      <h1>登录</h1>
      <p class="lead">写代码、运行、提问。导师会先核对再回答。</p>
      <div class="group">
        <label class="cell">
          <span>账号</span>
          <input ref="first" v-model="login" class="num" autocomplete="username" placeholder="如 S017" required maxlength="20" autofocus />
        </label>
        <label class="cell">
          <span>邀请码</span>
          <input v-model="code" class="num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
        </label>
      </div>
      <p class="hint">使用发给你的账号和邀请码。</p>
      <p v-if="err" class="err" role="alert">{{ err }}</p>
      <button class="btn btn-primary go" :disabled="busy || !login || !code" type="submit">{{ busy ? '正在登录…' : '进入' }}</button>
      <ul class="points">
        <li><Icon name="play" :size="16" />回答前先运行你的代码并核对</li>
        <li><Icon name="check" :size="16" />说错了会明确更正</li>
        <li><Icon name="shield" :size="16" />不会因为坚持而改口</li>
      </ul>
    </form>
  </div>
</template>

<style scoped>
.wrap { min-height: 100vh; display: grid; place-items: center; padding: 48px var(--gutter); }
.card { width: 100%; max-width: 400px; display: grid; gap: 14px; justify-items: center; text-align: center; }
.mark { margin-bottom: 8px; border-radius: 15px; box-shadow: 0 10px 30px -10px color-mix(in srgb, var(--brand-b) 55%, transparent); }
h1 { font-size: 30px; }
.lead { margin: -6px 0 10px; color: var(--text-muted); }
.group { width: 100%; background: var(--surface); border-radius: var(--r-card); box-shadow: var(--shadow-card); overflow: hidden; text-align: left; }
.cell { display: grid; grid-template-columns: 72px 1fr; align-items: center; min-height: 48px; padding: 0 16px; gap: 12px; }
.cell + .cell { border-top: 1px solid var(--divider); }
.cell span { font-size: var(--fs-body); color: var(--text); }
.cell input { border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-body); padding: 12px 0; min-width: 0; }
.cell input::placeholder { color: var(--text-dim); }
.cell input:focus { outline: none; }
.cell:focus-within { background: color-mix(in srgb, var(--tint) 6%, transparent); }
.code { letter-spacing: 2px; }
.hint { margin: -6px 0 0; justify-self: start; padding-left: 16px; font-size: var(--fs-footnote); color: var(--text-muted); }
.err { margin: 0; justify-self: start; padding-left: 16px; color: var(--drift-soft); font-size: var(--fs-subhead); }
.go { width: 100%; min-height: 44px; font-size: var(--fs-body); margin-top: 4px; }
.points { list-style: none; padding: 0; margin: 22px 0 0; display: grid; gap: 8px; color: var(--text-muted); font-size: var(--fs-subhead); justify-items: start; }
.points li { display: flex; align-items: center; gap: 10px; }
.points .ico { color: var(--tint); }
</style>
