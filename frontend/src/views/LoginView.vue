<script setup lang="ts">
// 登录页 = 落地页 + 登录（第 12 轮 U12-05，DOC-07 5.20 第 5.4 节）。
// 顶栏（墨滴标志 + “课程辅导”，右侧“登录”把视线带回登录卡片；滚动后变成半透明材质）；
// 首屏左边大标题与一句话，右边登录卡片（输错时摇一下），背后是化开的墨水；
// 下面是一扇演示窗，用 HTML 循环演一段真实的辅导（离开视口或“减少动态效果”时停在终态，首屏之后才挂载，不拖慢首屏）；
// 再往下三段介绍，每段配一小块真实界面，滚动到时浮现（只用位移与透明度）；最后一行页脚。
// 键盘：页面打开时焦点在账号框，Tab 先走完登录表单，顶栏在 DOM 里排在后面。
import { defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, type Directive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import LogoMark from '@/components/LogoMark.vue'
import LandingSlice from '@/components/landing/LandingSlice.vue'
import { ApiError } from '@/api/client'
import { HOME, useAuth } from '@/stores/auth'

const LandingDemo = defineAsyncComponent(() => import('@/components/landing/LandingDemo.vue'))

const auth = useAuth()
const router = useRouter()
const route = useRoute()
const login = ref('')
const code = ref('')
const busy = ref(false)
const err = ref('')
const first = ref<HTMLInputElement>()
const card = ref<HTMLFormElement>()
const shaking = ref(false)
const scrolled = ref(false)
const demoReady = ref(false)
const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
const YEAR = new Date().getFullYear()

function onScroll() { scrolled.value = window.scrollY > 8 }
onMounted(() => {
  first.value?.focus({ preventScroll: true })
  window.addEventListener('scroll', onScroll, { passive: true })
  // 演示窗在首屏画完之后再挂载
  const idle = (window as Window & { requestIdleCallback?: (cb: () => void) => number }).requestIdleCallback
  if (idle) idle(() => { demoReady.value = true }); else setTimeout(() => { demoReady.value = true }, 300)
})
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))

async function goLogin() {
  window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' })
  await nextTick()
  first.value?.focus({ preventScroll: true })
}

async function submit() {
  err.value = ''
  busy.value = true
  try {
    const me = await auth.login(login.value.trim(), code.value.trim().toUpperCase())
    const next = route.query.next as string | undefined
    router.replace(next && next.startsWith('/') ? next : HOME[me.user.role])
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : '登录失败，请重试'
    // 和系统登录窗口一样：输错时表单左右摇一下
    shaking.value = false
    requestAnimationFrame(() => { shaking.value = true })
  } finally {
    busy.value = false
  }
}

// 滚动到时浮现：只加一次 .in（位移 + 透明度），同时告诉界面切片开始播放
const shown = ref<Record<string, boolean>>({})
let io: IntersectionObserver | undefined
const vReveal: Directive<HTMLElement, string> = {
  mounted(el, b) {
    if (reduce || !('IntersectionObserver' in window)) { el.classList.add('in'); shown.value[b.value] = true; return }
    io ??= new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return
      const t = e.target as HTMLElement
      t.classList.add('in')
      shown.value[t.dataset.reveal || ''] = true
      io?.unobserve(t)
    }), { threshold: 0.25, rootMargin: '0px 0px -8% 0px' })
    el.dataset.reveal = b.value
    io.observe(el)
  },
}
onBeforeUnmount(() => io?.disconnect())
</script>

<template>
  <div class="landing">
    <main class="main">
      <section class="hero">
        <div class="copy">
          <h1 class="title rise" style="--i: 1">上课讲的，<br /><span class="hl">这里接着问</span></h1>
          <p class="sub rise" style="--i: 2">老师放进讲义，学生随时提问、随手练习。每个回答都标着讲义里的出处。</p>
        </div>

        <div class="card-wrap">
        <!-- 登录卡片背后化开的墨水：整块落在画面里，四周渐隐；只平移缩放整幅图层，不重算滤镜（W12-02） -->
        <div class="ambient" aria-hidden="true">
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
              <radialGradient id="lg-g1" gradientUnits="userSpaceOnUse" cx="360" cy="480" r="290"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".9" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".45" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
              <radialGradient id="lg-g2" gradientUnits="userSpaceOnUse" cx="230" cy="640" r="150"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".9" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".45" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
              <radialGradient id="lg-g3" gradientUnits="userSpaceOnUse" cx="560" cy="300" r="100"><stop offset="0" stop-color="#1a2f7a" stop-opacity=".9" /><stop offset=".35" stop-color="#1a2f7a" stop-opacity=".45" /><stop offset=".8" stop-color="#1a2f7a" stop-opacity="0" /></radialGradient>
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
        </div>
        <form ref="card" class="card" :class="{ shake: shaking }" aria-labelledby="login-title" @submit.prevent="submit" @animationend.self="shaking = false">
          <h2 id="login-title" class="rise" style="--i: 2">登录</h2>
          <p class="lead rise" style="--i: 3">账号和邀请码由老师提供</p>
          <label class="field rise" style="--i: 3">
            <span>账号</span>
            <input ref="first" v-model="login" class="input num" autocomplete="username" placeholder="如 S017" required maxlength="20" />
          </label>
          <label class="field rise" style="--i: 4">
            <span>邀请码</span>
            <input v-model="code" class="input num code" autocomplete="current-password" placeholder="XXXX-XXXX" required maxlength="20" type="password" />
          </label>
          <Transition name="expand"><p v-if="err" class="err" role="alert">{{ err }}</p></Transition>
          <button class="btn btn-primary go rise" style="--i: 5" :disabled="busy || !login || !code" type="submit">
            <span v-if="busy" class="spinner on-ink" aria-hidden="true" />{{ busy ? '正在登录…' : '进入' }}<Icon v-if="!busy" name="arrow" :size="16" class="arr" />
          </button>
        </form>
        </div>

        <div class="demo rise" style="--i: 4">
          <LandingDemo v-if="demoReady" />
          <div v-else class="demo-hold" aria-hidden="true" />
        </div>
      </section>

      <section v-reveal="'import'" class="feature reveal">
        <div class="f-copy">
          <h2>讲义放进来，课就开好了</h2>
          <p>上传 PDF、Word、PPT 或 Markdown，按章节整理出知识点，每一条都能回到原文。</p>
        </div>
        <LandingSlice kind="import" :shown="!!shown.import" />
      </section>

      <section v-reveal="'practice'" class="feature reveal flip">
        <div class="f-copy">
          <h2>随时问，随手练</h2>
          <p>想到就问，回答紧扣讲义；讲完一节，顺手出一道练一练，答完马上知道对不对。</p>
        </div>
        <LandingSlice kind="practice" :shown="!!shown.practice" />
      </section>

      <section v-reveal="'insights'" class="feature reveal">
        <div class="f-copy">
          <h2>谁卡在哪，一眼看到</h2>
          <p>常见误解和薄弱章节按课程汇总，点开就是相关的对话。</p>
        </div>
        <LandingSlice kind="insights" :shown="!!shown.insights" />
      </section>
    </main>

    <footer class="foot">© {{ YEAR }} 课程辅导</footer>

    <!-- 顶栏：固定在上方，DOM 里排在最后，Tab 先走登录表单 -->
    <header class="top" :class="{ scrolled }">
      <div class="top-in">
        <span class="brand"><LogoMark :size="26" label="" aria-hidden="true" />课程辅导</span>
        <button class="btn btn-ghost btn-sm top-login" type="button" @click="goLogin">登录</button>
      </div>
    </header>
  </div>
</template>

<style scoped>
/* finesse · register=brand(landing+login) · design-language=apple · palette=porcelain+ink+seal · C=split-hero+demo-window+alternating-slices · D=css-transitions+io-reveal · E=ink&water */
.landing { position: relative; min-height: 100vh; background: var(--bg); overflow-x: clip; isolation: isolate; }

/* 墨水：在登录卡片背后化开，椭圆渐隐，整块落在画面里，不碰视口和顶栏 */
.card-wrap { position: relative; isolation: isolate; }
.ambient { position: absolute; z-index: -1; inset: -110px -70px -180px -220px; pointer-events: none; opacity: 0.5;
  -webkit-mask-image: radial-gradient(ellipse closest-side, #000 45%, transparent); mask-image: radial-gradient(ellipse closest-side, #000 45%, transparent); }
.ink { position: absolute; inset: -6%; width: 112%; height: 112%; display: block; will-change: transform; animation: ink-drop-in 1.2s var(--ease-out) backwards, ink-drift 28s var(--ease) 1.2s infinite alternate; }

/* 顶栏：滚动后变成材质（近白 + 模糊）并出现发丝线 */
.top { position: fixed; z-index: 50; top: 0; left: 0; right: 0; height: 64px; border-bottom: 1px solid transparent; transition: background 0.3s var(--ease), border-color 0.3s var(--ease), backdrop-filter 0.3s var(--ease); }
.top.scrolled { background: color-mix(in srgb, var(--bg) 90%, transparent); backdrop-filter: var(--glass-blur); -webkit-backdrop-filter: var(--glass-blur); border-bottom-color: var(--glass-edge); }
.top-in { max-width: 1200px; height: 100%; margin: 0 auto; padding: 0 var(--gutter); display: flex; align-items: center; justify-content: space-between; }
.brand { display: inline-flex; align-items: center; gap: 10px; font-family: var(--font-display); font-weight: 800; font-size: var(--fs-headline); letter-spacing: -0.01em; color: var(--text); }
.top-login { min-width: 72px; }

.main { max-width: 1200px; margin: 0 auto; padding: 0 var(--gutter); }

/* 首屏：左边标题、一句话，下面紧跟演示窗；右边登录卡片，和演示窗错开半截（W12-02） */
.hero { padding: 104px 0 72px; display: grid; grid-template-columns: minmax(0, 1fr) minmax(340px, 380px); grid-template-areas: 'copy card' 'demo card';
  grid-template-rows: auto 1fr; column-gap: clamp(32px, 5vw, 72px); row-gap: 32px; }
.copy { grid-area: copy; }
.card-wrap { grid-area: card; align-self: center; }
.demo { grid-area: demo; min-width: 0; }
.title { margin: 0; font-size: clamp(2.4rem, 4.4vw, 3.75rem); font-weight: 800; line-height: 1.08; letter-spacing: -0.035em; overflow-wrap: anywhere; }
.title .hl { color: var(--tint); }
.sub { margin: 16px 0 0; max-width: 23em; text-wrap: pretty; font-size: clamp(1.0625rem, 1.4vw, 1.25rem); line-height: 1.65; color: var(--text-2); }

.card { width: 100%; display: grid; gap: 14px; padding: 30px 30px 28px; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); }
.card h2 { font-size: var(--fs-title-2); }
.lead { margin: -8px 0 8px; color: var(--text-muted); font-size: var(--fs-callout); }
.code { letter-spacing: 2px; }
.err { display: flex; align-items: center; gap: 6px; margin: -2px 0 0; color: var(--drift-soft); font-size: var(--fs-subhead); font-weight: 600; }
.go { width: 100%; min-height: 48px; font-size: var(--fs-body); margin-top: 6px; }
.go .arr { transition: transform 0.4s var(--spring); }
.go:not(:disabled):hover .arr { transform: translateX(3px); }
.spinner.on-ink { border-color: rgba(245, 247, 252, 0.3); border-top-color: var(--on-cta); }

/* 演示窗：占好位置再挂载，不挤动版面 */
.demo-hold { height: 470px; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); }

/* 三段介绍：文字与界面切片左右交替 */
.feature { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr); gap: clamp(32px, 6vw, 88px); align-items: center; padding: clamp(64px, 10vw, 120px) 0; }
.feature + .feature { border-top: 1px solid var(--divider); }
.feature.flip .f-copy { order: 2; }
.feature .slice { justify-self: center; }
.f-copy h2 { font-size: clamp(1.75rem, 3vw, 2.5rem); font-weight: 800; line-height: 1.18; letter-spacing: -0.025em; }
.f-copy p { margin: 16px 0 0; max-width: 26em; font-size: var(--fs-body); line-height: 1.75; color: var(--text-2); }
.reveal > * { opacity: 0; transform: translateY(24px); transition: opacity 0.7s var(--ease-out), transform 0.8s var(--ease-out); }
.reveal > :nth-child(2) { transition-delay: 0.12s; }
.reveal.in > * { opacity: 1; transform: none; }

.foot { max-width: 1200px; margin: 0 auto; padding: 28px var(--gutter) 40px; border-top: 1px solid var(--divider); font-size: var(--fs-footnote); color: var(--text-muted); }

/* 1024 及以下：首屏收紧；900 及以下：一栏，登录卡片紧跟标题，在首屏内 */
@media (max-width: 1080px) { .hero { grid-template-columns: minmax(0, 1fr) 340px; } .card { padding: 26px 24px 24px; } }
@media (max-width: 900px) {
  .hero { grid-template-columns: minmax(0, 1fr); grid-template-areas: 'copy' 'card' 'demo'; grid-template-rows: none; row-gap: 24px; padding: 88px 0 32px; }
  .ambient { inset: -60px -12px; }
  .title { font-size: clamp(2rem, 8.4vw, 2.6rem); }
  .sub { margin-top: 12px; font-size: var(--fs-callout); }
  .card { padding: 22px 20px; }
  .feature { grid-template-columns: minmax(0, 1fr); gap: 28px; }
  .feature.flip .f-copy { order: 0; }
  .demo-hold { height: 560px; }
}
@media (prefers-reduced-motion: reduce) {
  .ink { animation: fade 0.3s var(--ease) both; }
  .reveal > * { transition: none; opacity: 1; transform: none; }
}
@media (prefers-reduced-transparency: reduce) { .ambient { opacity: 0.4; } }
</style>
