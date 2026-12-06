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
    <!-- 左侧：一滴蓝黑墨水落进水里慢慢化开（DOC-07 5.0 第 5.4 节），文字压在墨迹旁 -->
    <div class="art" aria-hidden="true">
      <svg class="ink drop-in" viewBox="0 0 800 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <filter id="lg-bleed" x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB">
            <feTurbulence type="fractalNoise" baseFrequency="0.009" numOctaves="5" seed="11" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="110" xChannelSelector="R" yChannelSelector="G" />
            <feGaussianBlur stdDeviation="2.4" />
          </filter>
          <filter id="lg-fil" x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB">
            <feTurbulence type="turbulence" baseFrequency="0.018" numOctaves="3" seed="4" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="70" xChannelSelector="R" yChannelSelector="B" />
            <feGaussianBlur stdDeviation="0.7" />
          </filter>
          <radialGradient id="lg-g1" gradientUnits="userSpaceOnUse" cx="520" cy="250" r="230"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".95" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".5" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
          <radialGradient id="lg-g2" gradientUnits="userSpaceOnUse" cx="640" cy="470" r="130"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".95" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".5" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
          <radialGradient id="lg-g3" gradientUnits="userSpaceOnUse" cx="420" cy="420" r="80"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".95" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".5" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
        </defs>
        <g filter="url(#lg-bleed)">
          <rect x="-400" y="-400" width="1600" height="1700" fill="url(#lg-g1)" />
          <rect x="-400" y="-400" width="1600" height="1700" fill="url(#lg-g2)" />
          <rect x="-400" y="-400" width="1600" height="1700" fill="url(#lg-g3)" />
        </g>
        <g filter="url(#lg-fil)" opacity=".55">
          <rect x="-400" y="-400" width="1600" height="1700" fill="url(#lg-g1)" />
          <rect x="-400" y="-400" width="1600" height="1700" fill="url(#lg-g2)" />
        </g>
      </svg>
      <div class="copy">
        <p class="eyebrow rise" style="--i: 2">编程辅导</p>
        <p class="line rise" style="--i: 3">从讲义出发，<br /><span class="hl">一问一答</span>把概念弄清楚。</p>
        <p class="meta rise" style="--i: 4">导师先核对讲义和你的代码，再回答。</p>
      </div>
    </div>

    <!-- 右侧：一张浮起的纸片表单 -->
    <div class="side">
      <form class="card" :class="{ shake: shaking }" @submit.prevent="submit" @animationend.self="shaking = false">
        <LogoMark :size="44" label="标志" class="mark stagger" />
        <h1 class="rise" style="--i: 1">欢迎回来</h1>
        <p class="lead rise" style="--i: 2">用老师发给你的账号和邀请码登录。</p>
        <label class="field rise" style="--i: 3">
          <span>账号</span>
          <input ref="first" v-model="login" class="input num" autocomplete="username" placeholder="如 S017" required maxlength="20" autofocus />
        </label>
        <label class="field rise" style="--i: 4">
          <span>邀请码</span>
          <input v-model="code" class="input num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
        </label>
        <Transition name="expand"><p v-if="err" class="err" role="alert">{{ err }}</p></Transition>
        <button class="btn btn-primary go rise" style="--i: 5" :disabled="busy || !login || !code" type="submit">
          <span v-if="busy" class="spinner on-ink" aria-hidden="true" />{{ busy ? '正在登录…' : '进入' }}<Icon v-if="!busy" name="arrow" :size="16" class="arr" />
        </button>
        <ul class="points rise" style="--i: 6">
          <li><span class="pi"><Icon name="play" :size="14" /></span>回答前先运行你的代码并核对</li>
          <li><span class="pi seal"><Icon name="check" :size="14" /></span>说错了会用红笔明确更正</li>
          <li><span class="pi"><Icon name="shield" :size="14" /></span>不会因为你坚持就改口</li>
        </ul>
      </form>
    </div>
  </div>
</template>

<style scoped>
/* 登录页（DOC-07 5.0 第 5.4 节）：左边墨滴在水里化开（只平移缩放整幅图层，不重算滤镜），右边一张浮起的纸片表单 */
.wrap { min-height: 100vh; display: grid; grid-template-columns: minmax(0, 1fr) minmax(420px, 520px); background: var(--bg); }
.art { position: relative; overflow: hidden; background: #eef1f6; isolation: isolate; }
.ink { position: absolute; inset: -6%; width: 112%; height: 112%; display: block; z-index: -1; will-change: transform; animation: ink-drop-in 1.2s var(--ease-out) backwards, ink-drift 28s var(--ease) 1.2s infinite alternate; }
.copy { position: absolute; left: clamp(32px, 6vw, 80px); right: 32px; bottom: clamp(40px, 9vh, 88px); color: var(--text); }
.eyebrow { margin: 0; font-size: var(--fs-subhead); font-weight: 700; letter-spacing: 0.04em; color: var(--tint); }
.line { margin: 14px 0 0; max-width: 640px; font-family: var(--font-display); font-size: clamp(2.25rem, 4.2vw, 3.6rem); font-weight: 800; line-height: 1.18; letter-spacing: -0.03em; text-wrap: balance; }
.line .hl { color: var(--tint); }
.meta { margin: 18px 0 0; color: var(--text-muted); font-weight: 600; font-size: var(--fs-callout); }

.side { display: grid; place-items: center; padding: 48px var(--gutter); background: var(--bg); box-shadow: -1px 0 0 var(--border); }
.card { width: 100%; max-width: 380px; display: grid; gap: 14px; }
.mark { margin-bottom: 6px; }
h1 { font-size: var(--fs-title-1); }
.lead { margin: -6px 0 10px; color: var(--text-muted); font-size: var(--fs-callout); }
.field .input { background: var(--surface); }
.code { letter-spacing: 2px; }
.err { display: flex; align-items: center; gap: 6px; margin: -2px 0 0; color: var(--drift-soft); font-size: var(--fs-subhead); font-weight: 600; }
.go { width: 100%; min-height: 48px; font-size: var(--fs-body); margin-top: 6px; }
.go .arr { transition: transform 0.4s var(--spring); }
.go:not(:disabled):hover .arr { transform: translateX(3px); }
.spinner.on-ink { border-color: rgba(245, 247, 252, 0.3); border-top-color: var(--on-cta); }
.points { list-style: none; padding: 20px 0 0; margin: 10px 0 0; border-top: 1px solid var(--divider); display: grid; gap: 12px; color: var(--text-2); font-size: var(--fs-subhead); }
.points li { display: flex; align-items: center; gap: 10px; }
.pi { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; background: var(--tint-soft); color: var(--tint); }
.pi.seal { background: var(--seal-soft); color: var(--seal); }

/* 窄屏：墨迹缩成顶部一条，表单在下 */
@media (max-width: 900px) {
  .wrap { grid-template-columns: 1fr; grid-template-rows: auto 1fr; }
  .art { min-height: 300px; }
  .copy { bottom: 28px; left: var(--gutter); }
  .line { font-size: clamp(1.75rem, 7vw, 2.4rem); }
  .meta { display: none; }
  .side { box-shadow: 0 -1px 0 var(--border); place-items: start center; padding-top: 32px; }
}
@media (prefers-reduced-motion: reduce) { .ink { animation: fade 0.3s var(--ease) both; } }
@media (prefers-reduced-transparency: reduce) { .ink { opacity: 0.7; } }
</style>
