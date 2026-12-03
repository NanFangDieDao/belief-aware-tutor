<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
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
    <section class="hero rise">
      <LogoMark class="big-logo" />
      <h1>把每一次<span class="grad">疑问</span>，<br />都讲清楚。</h1>
      <p class="muted">写代码、运行、提问。导师会先核对再回答；你给出运行结果，它会认真看。</p>
      <ul class="points">
        <li><span class="dot a" />回答前先运行与核对</li>
        <li><span class="dot b" />说错了会明确更正</li>
        <li><span class="dot c" />不会因为坚持而改口</li>
      </ul>
    </section>
    <form class="card glass rise" style="--i: 1" @submit.prevent="submit">
      <h2>登录</h2>
      <p class="muted sub">使用发给你的账号和邀请码</p>
      <label class="field"><span>账号</span>
        <input v-model="login" class="input num" autocomplete="username" placeholder="如 S017" required maxlength="20" autofocus />
      </label>
      <label class="field"><span>邀请码</span>
        <input v-model="code" class="input num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
      </label>
      <p v-if="err" class="err" role="alert">{{ err }}</p>
      <button class="btn btn-primary" :disabled="busy || !login || !code" type="submit">{{ busy ? '正在登录…' : '进入' }}</button>
    </form>
  </div>
</template>

<style scoped>
.wrap { position: relative; z-index: 1; min-height: 100vh; display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 420px); gap: 64px; align-items: center; max-width: 1120px; margin: 0 auto; padding: 48px var(--gutter); }
.big-logo { width: 56px; height: 56px; margin-bottom: 28px; }
.hero h1 { font-size: 46px; line-height: 1.25; letter-spacing: 0.5px; }
.grad { background: var(--accent-grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { font-size: 16px; max-width: 460px; margin: 20px 0 28px; }
.points { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; color: var(--text-2); }
.points li { display: flex; align-items: center; gap: 12px; }
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot.a { background: var(--accent-a); box-shadow: 0 0 10px var(--accent-a); }
.dot.b { background: var(--fix); box-shadow: 0 0 10px var(--fix); }
.dot.c { background: var(--accent-b); box-shadow: 0 0 10px var(--accent-b); }
.card { padding: 32px 30px; display: grid; gap: 16px; box-shadow: var(--shadow-float); }
.card h2 { font-size: 22px; }
.sub { margin: -10px 0 4px; font-size: 13px; }
.code { letter-spacing: 3px; }
.err { margin: 0; color: var(--drift-soft); font-size: 13px; }
.btn { margin-top: 6px; }
@media (max-width: 900px) { .wrap { grid-template-columns: 1fr; gap: 32px; } .hero h1 { font-size: 34px; } }
</style>
