<script setup lang="ts">
// 登录页 = 落地页 + 登录（第 12 轮 U12-05；第 13 轮 U13-01，DOC-07 第 5.4 节）。
// 顶栏只有墨滴标志与“课程辅导”。首屏左边是大标题、一句话和一扇演示窗（悬停暂停，点“讲义 · 第 3 节”看讲义原文）；
// 右边约 40% 是一整块深墨“舞台”：几层墨迹纹理缓慢流动，随指针视差移动，指针处有一团微光；登录卡片浮在舞台上，
// 跟着指针倾斜（≤4°）并有跟随的高光，离开时弹回。邀请码是 8 格分格输入；“进入”在两项都填好之前是灰的，
// 填好后墨色从左到右灌满；提交时墨滴等待，表单锁定；输错时卡片摇一下、出错的框描朱、提示从下方升起，再输入即消失；
// 登录成功时墨色从按钮化开铺满全屏，再淡出进入系统。手机宽度：深墨舞台是首屏上半，标题浅色压在上面，卡片压住舞台下沿。
// 减少动态效果：不倾斜、不跟随、墨迹不流动，交互直接到终态。键盘：打开时焦点在账号框，账号框回车跳到邀请码，邀请码填满回车提交。
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch, type Directive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CodeCells from '@/components/CodeCells.vue'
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
const errField = ref<'' | 'both'>('')
const caps = ref(false)
const first = ref<HTMLInputElement>()
const cells = ref<InstanceType<typeof CodeCells>>()
const go = ref<HTMLButtonElement>()
const shaking = ref(false)
const leaving = ref(false)
const tipOpen = ref(false)
const scrolled = ref(false)
const demoReady = ref(false)
const mm = (q: string) => typeof matchMedia === 'function' && matchMedia(q).matches
const reduce = mm('(prefers-reduced-motion: reduce)')
const FINE = mm('(hover: hover) and (pointer: fine)')
const YEAR = new Date().getFullYear()
const CODE_LEN = 8
const ready = computed(() => !!login.value.trim() && code.value.length === CODE_LEN)

function onScroll() { scrolled.value = window.scrollY > 8 }
onMounted(() => {
  first.value?.focus({ preventScroll: true })
  window.addEventListener('scroll', onScroll, { passive: true })
  // 演示窗在首屏画完之后再挂载
  const idle = (window as Window & { requestIdleCallback?: (cb: () => void) => number }).requestIdleCallback
  if (idle) idle(() => { demoReady.value = true }); else setTimeout(() => { demoReady.value = true }, 300)
})
onBeforeUnmount(() => { window.removeEventListener('scroll', onScroll); cancelAnimationFrame(raf) })

// 再输入时错误提示消失、描朱撤掉
watch([login, code], () => { if (err.value) { err.value = ''; errField.value = '' } })
function onCaps(e: KeyboardEvent) { if (typeof e.getModifierState === 'function') caps.value = e.getModifierState('CapsLock') }
function toCode() { if (login.value.trim()) cells.value?.focus() }
function codeEnter() { if (ready.value) submit() }

async function submit() {
  if (!ready.value || busy.value) return
  err.value = ''
  errField.value = ''
  busy.value = true
  try {
    const formatted = `${code.value.slice(0, 4)}-${code.value.slice(4)}`
    const me = await auth.login(login.value.trim(), formatted)
    const next = route.query.next as string | undefined
    const ink = inkOut()
    // 墨色铺到大半时就开始换页（新页面在墨下面挂好），铺满且换好后再淡出
    await new Promise((r) => setTimeout(r, reduce ? 0 : 180))
    await Promise.all([router.replace(next && next.startsWith('/') ? next : HOME[me.user.role]), ink.done])
    ink.fade()
  } catch (e) {
    busy.value = false
    err.value = e instanceof ApiError ? e.message : '登录失败，请重试'
    // 账号不存在和邀请码不对是同一个回答：两个框都描朱；输错太多次只提示，不描框
    errField.value = e instanceof ApiError && e.code === 'E_AUTH_LOCKED' ? '' : 'both'
    shaking.value = false
    requestAnimationFrame(() => { shaking.value = true })
    // 表单解锁后把焦点放回邀请码，直接退格改就行
    await nextTick()
    cells.value?.focus()
  }
}

// 登录成功：一层浅墨幕从“进入”按钮化开（软边的墨团放大，颜色接近页面底色，不再闪深蓝；第 14 轮 R14-05），卡片同时放大淡出；铺满即换页，换页后幕淡出。
// 遮罩挂在 body 上、不接指针，新页面一挂上就能操作；墨色铺到大半时就开始换页。回车到新页面可操作约 0.5 秒（L13-04）。
const VEIL_MS = 340
function inkOut(): { done: Promise<void>; fade: () => void } {
  const none = { done: Promise.resolve(), fade: () => {} }
  if (reduce || typeof document.body.animate !== 'function') return none
  const r = go.value?.getBoundingClientRect()
  const x = r ? r.left + r.width / 2 : innerWidth / 2, y = r ? r.top + r.height / 2 : innerHeight / 2
  // 墨团直径：盖住最远的角，再留出软边
  const far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)) * 2.5
  const veil = document.createElement('div')
  veil.setAttribute('aria-hidden', 'true')
  veil.style.cssText = `position:fixed;z-index:9999;pointer-events:none;left:${x - far / 2}px;top:${y - far / 2}px;width:${far}px;height:${far}px;border-radius:50%;` +
    'background:radial-gradient(closest-side,#dfe5f4 0%,#e9edf6 48%,rgba(242,244,248,.97) 68%,rgba(242,244,248,0) 82%);will-change:transform,opacity;transform:scale(.02)'
  document.body.appendChild(veil)
  leaving.value = true
  const done = veil.animate([{ transform: 'scale(.02)' }, { transform: 'scale(1)' }], { duration: VEIL_MS, easing: 'cubic-bezier(0.32, 0.72, 0, 1)', fill: 'forwards' })
    .finished.then(() => {}).catch(() => {})
  const fade = () => {
    veil.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300, easing: 'cubic-bezier(0.4, 0, 0.2, 1)', fill: 'forwards' }).finished
      .catch(() => {}).finally(() => veil.remove())
  }
  return { done, fade }
}

// 舞台：几层墨迹随指针视差移动（rAF 节流、插值跟随）；卡片跟着指针倾斜，高光跟着指针走，离开时弹回
const stage = ref<HTMLElement>()
const tilt = ref<HTMLElement>()
const tracking = ref(false)
const inStage = ref(false)
let raf = 0
const target = { x: 0, y: 0 }, cur = { x: 0, y: 0 }
let card = { rx: 0, ry: 0, hx: 50, hy: 30 }
function frame() {
  raf = 0
  cur.x += (target.x - cur.x) * 0.08
  cur.y += (target.y - cur.y) * 0.08
  const el = stage.value
  if (el) { el.style.setProperty('--sx', cur.x.toFixed(4)); el.style.setProperty('--sy', cur.y.toFixed(4)) }
  const t = tilt.value
  if (t) { t.style.setProperty('--rx', `${card.rx.toFixed(2)}deg`); t.style.setProperty('--ry', `${card.ry.toFixed(2)}deg`); t.style.setProperty('--hx', `${card.hx.toFixed(1)}%`); t.style.setProperty('--hy', `${card.hy.toFixed(1)}%`) }
  if (Math.abs(target.x - cur.x) > 0.001 || Math.abs(target.y - cur.y) > 0.001) raf = requestAnimationFrame(frame)
}
const kick = () => { if (!raf) raf = requestAnimationFrame(frame) }
function onMove(e: PointerEvent) {
  if (reduce || !FINE || e.pointerType !== 'mouse') return
  const r = stage.value!.getBoundingClientRect()
  // 只在舞台范围里跟随（卡片浮在舞台上，也算在内）
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) { onLeave(); return }
  target.x = ((e.clientX - r.left) / r.width) * 2 - 1
  target.y = ((e.clientY - r.top) / r.height) * 2 - 1
  stage.value!.style.setProperty('--px', `${e.clientX - r.left}px`)
  stage.value!.style.setProperty('--py', `${e.clientY - r.top}px`)
  inStage.value = true
  // 卡片只在指针落在卡片上（含四周 32px）时倾斜，其余时候回正，舞台照常视差
  const c = tilt.value?.getBoundingClientRect()
  const M = 32
  if (c && e.clientX > c.left - M && e.clientX < c.right + M && e.clientY > c.top - M && e.clientY < c.bottom + M) {
    const dx = Math.max(-1, Math.min(1, (e.clientX - (c.left + c.width / 2)) / (c.width / 2)))
    const dy = Math.max(-1, Math.min(1, (e.clientY - (c.top + c.height / 2)) / (c.height / 2)))
    card = { rx: -dy * 4, ry: dx * 4, hx: ((e.clientX - c.left) / c.width) * 100, hy: ((e.clientY - c.top) / c.height) * 100 }
    tracking.value = true
  } else {
    card = { rx: 0, ry: 0, hx: 50, hy: 30 }
    tracking.value = false
  }
  kick()
}
function onLeave() {
  target.x = 0; target.y = 0
  card = { rx: 0, ry: 0, hx: 50, hy: 30 }
  tracking.value = false
  inStage.value = false
  kick()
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
    <section class="hero" @pointermove="onMove" @pointerleave="onLeave">
      <!-- 舞台：浅底上的淡墨迹纹理 + 四团在水里化开的淡墨（不同速度的视差）+ 指针处的微光，向左渐隐 -->
      <div ref="stage" class="stage">
        <div class="layer l1" aria-hidden="true" />
        <div class="layer l2" aria-hidden="true" />
        <div class="layer l3" aria-hidden="true"><i /><i /><i /><i /></div>
        <div class="glow" :class="{ on: inStage }" aria-hidden="true" />
      </div>

      <div class="copy">
        <h1 class="title rise" style="--i: 1">上课讲的，<br /><span class="hl">这里接着问</span></h1>
        <p class="sub rise" style="--i: 2">老师放进讲义，学生随时提问、随手练习。每个回答都标着讲义里的出处。</p>
      </div>

      <!-- 卡片上方的问候：与左边标题同一条顶线 -->
      <div class="greet rise" style="--i: 1">
        <h2 id="login-title">欢迎回来</h2>
        <p>用老师发的账号和邀请码登录</p>
      </div>

      <div class="card-wrap" :class="{ leaving }">
        <div ref="tilt" class="tilt" :class="{ tracking }">
          <!-- 摇动放在外层：入场动画只播一次，摇完不会重播（L13-01） -->
          <div class="shaker" :class="{ shake: shaking }" @animationend.self="shaking = false">
          <form class="card rise" style="--i: 2" aria-label="登录" @submit.prevent="submit">
            <div class="hl-follow" aria-hidden="true" />
            <fieldset :disabled="busy">
              <h2 class="m-title" aria-hidden="true">登录</h2>
              <label class="field">
                <span>账号</span>
                <span class="in-wrap" :class="{ bad: errField }">
                  <input ref="first" v-model="login" class="input num" autocomplete="username" placeholder="如 S001" maxlength="20" data-test="login-name"
                         @keydown="onCaps" @keyup="onCaps" @blur="caps = false" @keydown.enter.prevent="toCode" />
                </span>
                <Transition name="msg"><span v-if="caps" class="caps" data-test="caps-hint">大写锁定已开启</span></Transition>
              </label>
              <!-- “没有邀请码？”视觉上在标签行右侧，DOM 里排在格子后面，Tab 先到邀请码（L13-08） -->
              <div class="field code-field">
                <span id="code-label" class="code-lab">邀请码</span>
                <div class="code-cells"><CodeCells ref="cells" v-model="code" :invalid="!!errField" placeholder="XXXX-XXXX" aria-labelledby="code-label" @enter="codeEnter" /></div>
                <button class="no-code" type="button" data-test="no-code" :aria-expanded="tipOpen" aria-controls="no-code-tip" @click="tipOpen = !tipOpen" @keydown.esc="tipOpen = false">没有邀请码？</button>
                <!-- 说明在标签行和格子之间展开（带指向链接的尖角），不盖住任何输入（L13-05） -->
                <div id="no-code-tip" class="tip-wrap" :class="{ open: tipOpen }" role="note" :aria-hidden="!tipOpen" data-test="no-code-tip">
                  <div class="tip-in"><div class="tip-pad"><p class="no-code-tip">账号和邀请码由任课老师发放，请向老师索取。</p></div></div>
                </div>
              </div>
              <Transition name="msg"><p v-if="err" class="err" role="alert" data-test="login-error">{{ err }}</p></Transition>
              <button ref="go" class="go" :class="{ ready, busy }" :disabled="!ready" type="submit" data-test="login-go">
                <span class="fill" aria-hidden="true" />
                <span v-if="busy" class="drops" aria-hidden="true"><i /><i /><i /></span>
                <span class="go-t">{{ busy ? '正在进入' : '进入' }}</span>
              </button>
            </fieldset>
          </form>
          </div>
        </div>
      </div>

      <div class="demo rise" style="--i: 4">
        <LandingDemo v-if="demoReady" />
        <div v-else class="demo-hold" aria-hidden="true" />
      </div>
    </section>

    <main class="main">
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

    <!-- 顶栏：只有标志与名称；固定在上方，DOM 里排在最后，Tab 先走登录表单 -->
    <header class="top" :class="{ scrolled }">
      <div class="top-in">
        <span class="brand"><LogoMark :size="26" label="" aria-hidden="true" />课程辅导</span>
      </div>
    </header>
  </div>
</template>

<style scoped>
/* finesse · register=brand(landing+login) · design-language=apple · palette=porcelain+ink+seal · C=split-hero(copy+demo | ink-wash+card)+alternating-slices · D=css+rAF-pointer-parallax+io-reveal · E=ink&water · round-14 light stage */
.landing { position: relative; min-height: 100vh; background: var(--bg); overflow-x: clip; isolation: isolate; }

/* ———— 首屏（第 13 轮 L13-02/03）：两行两栏共用构图线——左边标题与右边问候同一条顶线，演示窗与登录卡片同一条顶线；
   整组在视口里垂直居中，首屏高度等于视口高度。第 14 轮（R14-05）：右边不再是深墨舞台，整屏同一块浅瓷底，
   墨只在卡片四周淡淡化开，向左渐隐，左右之间没有分界 ———— */
.hero { --stage-w: clamp(420px, 40vw, 760px); --card-w: clamp(400px, calc(22vw + 112px), 460px);
  --lpad: max(var(--gutter), calc((100vw - 1200px) / 2 + var(--gutter))); --rpad: clamp(32px, 5vw, 80px);
  position: relative; display: grid; grid-template-columns: minmax(0, 1fr) var(--stage-w); grid-template-rows: auto auto;
  grid-template-areas: 'copy greet' 'demo card'; align-content: center; row-gap: clamp(20px, 3.2vh, 32px);
  min-height: 100svh; padding: 76px 0 clamp(24px, 4vh, 48px); }
.copy { grid-area: copy; align-self: start; padding: 0 var(--rpad) 0 var(--lpad); }
.demo { grid-area: demo; align-self: start; min-width: 0; padding: 0 var(--rpad) 0 var(--lpad); }
.title { margin: 0; font-size: clamp(2.3rem, min(4.2vw, 6.4vh), 3.75rem); font-weight: 800; line-height: 1.08; letter-spacing: -0.035em; overflow-wrap: anywhere; }
.title .hl { color: var(--tint); }
.sub { margin: 14px 0 0; max-width: 23em; text-wrap: pretty; font-size: clamp(1.0625rem, 1.4vw, 1.25rem); line-height: 1.6; color: var(--text-2); }

/* 舞台（第 14 轮 R14-05）：铺满整个首屏、没有底色，只在右边卡片四周有几团很淡的墨在水里化开；
   用遮罩从右向左渐隐，左右连成一片。墨迹纹理用墨色经纹理遮罩显出（浅底上只有淡淡的丝），按 --sx/--sy（指针位置 −1…1）各自位移 */
.stage { position: absolute; inset: 0; overflow: hidden; isolation: isolate; pointer-events: none;
  -webkit-mask-image: linear-gradient(90deg, transparent 18%, #000 62%); mask-image: linear-gradient(90deg, transparent 18%, #000 62%); }
.layer { position: absolute; inset: -10%; pointer-events: none; will-change: transform; }
.l1, .l2 { background: var(--ink); -webkit-mask: var(--ink-tex) center / cover no-repeat; mask: var(--ink-tex) center / cover no-repeat; }
.l1 { left: 40%; opacity: 0.045; transform: translate3d(calc(var(--sx, 0) * -14px), calc(var(--sy, 0) * -10px), 0); animation: flow 46s var(--ease) infinite alternate; }
.l2 { left: 46%; opacity: 0.03; transform: translate3d(calc(var(--sx, 0) * -30px), calc(var(--sy, 0) * -22px), 0) rotate(180deg) scale(1.4); }
/* 四团化开的淡墨，围着卡片；边缘不规则、慢慢变形扩散；最近的一层视差最大 */
.l3 { left: auto; width: calc(var(--stage-w) + 20%); transform: translate3d(calc(var(--sx, 0) * -48px), calc(var(--sy, 0) * -36px), 0); }
.l3 i { position: absolute; filter: blur(34px); animation: bloom 24s var(--ease) infinite alternate; }
.l3 i:nth-child(1) { width: 62%; aspect-ratio: 1.15; left: 4%; top: 14%; border-radius: 46% 54% 61% 39% / 42% 47% 53% 58%;
  background: radial-gradient(closest-side, rgba(71, 102, 200, 0.15), rgba(71, 102, 200, 0.06) 55%, transparent 100%); }
.l3 i:nth-child(2) { width: 54%; aspect-ratio: 1; right: 0; top: 40%; border-radius: 58% 42% 37% 63% / 51% 61% 39% 49%; animation-duration: 30s; animation-delay: -11s;
  background: radial-gradient(closest-side, rgba(53, 84, 184, 0.11), rgba(53, 84, 184, 0.045) 60%, transparent 100%); }
.l3 i:nth-child(3) { width: 48%; aspect-ratio: 1.3; left: 22%; bottom: 2%; border-radius: 39% 61% 48% 52% / 57% 38% 62% 43%; animation-duration: 36s; animation-delay: -19s;
  background: radial-gradient(closest-side, rgba(71, 102, 200, 0.10), rgba(71, 102, 200, 0.04) 60%, transparent 100%); }
.l3 i:nth-child(4) { width: 26%; aspect-ratio: 1; right: 16%; top: 10%; border-radius: 52% 48% 44% 56% / 46% 55% 45% 54%; animation-duration: 20s; animation-delay: -5s;
  background: radial-gradient(closest-side, rgba(99, 128, 220, 0.14), transparent 100%); }
/* 指针处的一团淡墨光 */
.glow { position: absolute; inset: 0; pointer-events: none; opacity: 0; transition: opacity 0.5s var(--ease);
  background: radial-gradient(380px circle at var(--px, 50%) var(--py, 40%), rgba(31, 58, 147, 0.06), transparent 70%); }
.glow.on { opacity: 1; }
@keyframes flow { from { transform: translate3d(-3%, -2%, 0) scale(1.02); } to { transform: translate3d(3%, 4%, 0) scale(1.08); } }
@keyframes bloom { from { transform: translate3d(0, 0, 0) rotate(0deg) scale(1); } to { transform: translate3d(5%, -6%, 0) rotate(14deg) scale(1.16); } }

/* 问候：卡片上方的大字（深色），左边与卡片对齐 */
.greet { grid-area: greet; z-index: 2; align-self: end; justify-self: center; width: var(--card-w); color: var(--text); }
.greet h2 { margin: 0; font-family: var(--font-display); font-size: clamp(2.25rem, min(3.4vw, 5.6vh), 3.25rem); font-weight: 800; line-height: 1.1; letter-spacing: -0.03em; color: var(--text); }
.greet p { margin: 12px 0 0; font-size: var(--fs-callout); color: var(--text-muted); }

/* 卡片：与演示窗同一条顶线，随指针倾斜 ≤4°，带跟随高光；白卡靠阴影和身后一圈淡墨光晕托出来；成功时放大淡出 */
.card-wrap { position: relative; grid-area: card; z-index: 2; align-self: start; justify-self: center; width: var(--card-w); perspective: 1100px;
  transition: transform 0.42s var(--ease-out), opacity 0.32s var(--ease-in); }
.card-wrap::before { content: ''; position: absolute; inset: -14% -18%; z-index: -1; pointer-events: none; border-radius: 50%;
  background: radial-gradient(closest-side, rgba(31, 58, 147, 0.13), rgba(31, 58, 147, 0.05) 55%, transparent 100%); filter: blur(18px); }
.card-wrap.leaving { transform: scale(1.04); opacity: 0; }
.shaker { transform-style: preserve-3d; }
.tilt { transform: rotateX(var(--rx, 0deg)) rotateY(var(--ry, 0deg)); transform-style: preserve-3d; transition: transform 0.75s var(--spring); will-change: transform; }
.tilt.tracking { transition: transform 0.18s var(--ease-out); }
.card { position: relative; overflow: hidden; display: block; padding: 34px 34px 30px; border-radius: 26px; background: var(--surface);
  box-shadow: 0 0 0 1px rgba(17, 26, 46, 0.06), 0 2px 6px rgba(17, 26, 46, 0.06), 0 36px 72px -30px rgba(26, 47, 122, 0.34); }
.hl-follow { position: absolute; inset: 0; pointer-events: none; opacity: 0; transition: opacity 0.4s var(--ease);
  background: radial-gradient(420px circle at var(--hx, 50%) var(--hy, 30%), rgba(31, 58, 147, 0.07), transparent 60%); }
.tilt.tracking .hl-follow { opacity: 1; }
fieldset { border: 0; margin: 0; padding: 0; min-width: 0; display: grid; gap: 16px; }
fieldset:disabled .field { opacity: 0.6; transition: opacity 0.2s var(--ease); }
.m-title { display: none; font-size: var(--fs-title-2); margin-bottom: 2px; }
.field { display: grid; gap: 7px; }
.field > span:first-child { font-size: var(--fs-subhead); font-weight: 600; color: var(--text-2); }
.code-field { grid-template-columns: 1fr auto; grid-template-areas: 'lab link' 'tip tip' 'cells cells'; align-items: baseline; row-gap: 0; }
.code-lab { grid-area: lab; margin-bottom: 7px; }
.code-cells { grid-area: cells; }
.no-code { grid-area: link; justify-self: end; }
/* “没有邀请码？”的说明：高度从 0 展开，尖角指向链接 */
.tip-wrap { grid-area: tip; display: grid; grid-template-rows: 0fr; opacity: 0; transition: grid-template-rows 0.42s var(--spring-soft), opacity 0.2s var(--ease); }
.tip-wrap.open { grid-template-rows: 1fr; opacity: 1; }
.tip-in { overflow: hidden; min-height: 0; }
.tip-wrap .no-code-tip { position: relative; margin: 0 0 10px; padding: 9px 12px; border-radius: 12px; background: var(--ink-soft); color: var(--ink-text); font-size: var(--fs-footnote); line-height: 1.55; }
.tip-wrap .no-code-tip::before { content: ''; position: absolute; top: -5px; right: 34px; width: 10px; height: 10px; background: var(--ink-soft); transform: rotate(45deg); border-radius: 2px; }
.tip-pad { padding-top: 9px; }
.no-code { border: none; background: none; padding: 2px 0; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--tint); cursor: pointer; }
.no-code:hover { text-decoration: underline; }
/* 账号框：聚焦时墨色光圈从中间向两边化开 */
.in-wrap { position: relative; display: block; }
.in-wrap .input { height: 48px; font-size: var(--fs-body); }
.in-wrap .input:focus { box-shadow: none; border-color: var(--ink); }
.in-wrap::after { content: ''; position: absolute; inset: -4px; border-radius: 15px; pointer-events: none; box-shadow: 0 0 0 4px rgba(31, 58, 147, 0.16);
  opacity: 0; transform: scaleX(0.35); transition: transform 0.5s var(--spring-soft), opacity 0.22s var(--ease); }
.in-wrap:focus-within::after { opacity: 1; transform: none; }
.in-wrap.bad .input { border-color: var(--seal); }
.in-wrap.bad::after { box-shadow: 0 0 0 4px rgba(178, 60, 40, 0.14); }
.caps { justify-self: start; font-size: var(--fs-caption); font-weight: 600; color: var(--ochre-text); background: var(--ochre-soft); padding: 2px 8px; border-radius: var(--r-pill); }
.err { margin: -4px 0 0; color: var(--drift-soft); font-size: var(--fs-subhead); font-weight: 600; }
.msg-enter-active { transition: opacity 0.25s var(--ease), transform 0.45s var(--spring-soft); }
.msg-leave-active { transition: opacity 0.15s var(--ease-in); }
.msg-enter-from { opacity: 0; transform: translateY(8px); }
.msg-leave-to { opacity: 0; }

/* 进入：没填好是灰的；填好后墨色从左到右灌满；按下缩一点；提交时三滴墨依次落下 */
.go { position: relative; overflow: hidden; isolation: isolate; width: 100%; min-height: 50px; margin-top: 4px; border: none; border-radius: 14px; font: inherit; font-size: var(--fs-body); font-weight: 700;
  display: flex; align-items: center; justify-content: center; gap: 10px; color: var(--ink-text); background: var(--ink-soft); cursor: not-allowed;
  transition: color 0.35s var(--ease) 0.1s, transform 0.4s var(--spring), box-shadow 0.4s var(--ease); }
.go .fill { position: absolute; inset: 0; z-index: -1; background: linear-gradient(100deg, #14256a, #1f3a93 60%, #2a4aa8); transform: scaleX(0); transform-origin: left; transition: transform 0.6s var(--ease-out); }
.go.ready { color: var(--on-cta); cursor: pointer; box-shadow: var(--shadow-ink); }
.go.ready .fill { transform: none; }
.go.ready:not(:disabled):active { transform: scale(0.97); transition-duration: 0.1s; }
.go.busy { cursor: progress; }
.drops { display: inline-flex; gap: 5px; align-items: flex-end; height: 14px; }
.drops i { width: 6px; height: 8px; border-radius: 50% 50% 50% 50% / 60% 60% 40% 40%; background: var(--on-cta); animation: drip 0.9s var(--ease-in-out, ease-in-out) infinite; }
.drops i:nth-child(2) { animation-delay: 0.15s; } .drops i:nth-child(3) { animation-delay: 0.3s; }
@keyframes drip { 0%, 100% { transform: translateY(-5px) scale(0.7); opacity: 0.4; } 50% { transform: translateY(1px) scale(1); opacity: 1; } }

/* 演示窗：占好位置再挂载，不挤动版面 */
.demo-hold { height: 470px; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); }

/* ———— 顶栏：只有标志与名称；滚动后变成材质 ———— */
.top { position: fixed; z-index: 50; top: 0; left: 0; right: 0; height: 64px; border-bottom: 1px solid transparent; pointer-events: none; transition: background 0.3s var(--ease), border-color 0.3s var(--ease), backdrop-filter 0.3s var(--ease); }
.top.scrolled { background: color-mix(in srgb, var(--bg) 90%, transparent); backdrop-filter: var(--glass-blur); -webkit-backdrop-filter: var(--glass-blur); border-bottom-color: var(--glass-edge); pointer-events: auto; }
.top-in { height: 100%; padding: 0 var(--gutter) 0 max(var(--gutter), calc((100vw - 1200px) / 2 + var(--gutter))); display: flex; align-items: center; }
.brand { display: inline-flex; align-items: center; gap: 10px; font-family: var(--font-display); font-weight: 800; font-size: var(--fs-headline); letter-spacing: -0.01em; color: var(--text); transition: color 0.3s var(--ease); }

/* ———— 三段介绍：文字与界面切片左右交替 ———— */
.main { max-width: 1200px; margin: 0 auto; padding: 0 var(--gutter); }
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

@media (max-width: 1080px) { .hero { --stage-w: 420px; --card-w: 372px; } .card { padding: 28px 26px 24px; } }
/* 900 及以下：一栏。首屏上半是浅底上的一团淡墨，标题深色，卡片在下面，演示窗再往下（第 14 轮不再有深色上半屏） */
@media (max-width: 900px) {
  .hero { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto auto auto; grid-template-areas: 'copy' 'card' 'demo'; min-height: 0; padding: 0; row-gap: 0; align-content: start; }
  /* 淡墨只在首屏上半，往下渐隐 */
  .stage { -webkit-mask-image: linear-gradient(180deg, #000 30%, transparent 85%); mask-image: linear-gradient(180deg, #000 30%, transparent 85%); }
  .l3 { width: 120%; }
  .greet { display: none; }
  .copy { position: relative; z-index: 1; padding: 96px var(--gutter) 32px; }
  .title { font-size: clamp(2rem, 8.4vw, 2.6rem); }
  .sub { margin-top: 12px; font-size: var(--fs-callout); }
  .card-wrap { grid-area: card; position: relative; margin: 0; width: auto; padding: 0 var(--gutter); justify-self: stretch; }
  .card { padding: 22px 20px 20px; border-radius: var(--r-panel); }
  .m-title { display: block; line-height: 30px; }
  .demo { padding: 28px var(--gutter) 40px; }
  .feature { grid-template-columns: minmax(0, 1fr); gap: 28px; }
  .feature.flip .f-copy { order: 0; }
  .demo-hold { height: 560px; }
}
@media (prefers-reduced-motion: reduce) {
  .l1, .l3 i { animation: none; }
  .layer { transform: none !important; }
  .tilt { transform: none !important; transition: none; }
  .card-wrap, .tip-wrap { transition: none; }
  .go .fill, .in-wrap::after { transition: none; }
  .drops i { animation: none; opacity: 1; }
  .reveal > * { transition: none; opacity: 1; transform: none; }
}
@media (prefers-reduced-transparency: reduce) { .glow { display: none; } }
</style>
