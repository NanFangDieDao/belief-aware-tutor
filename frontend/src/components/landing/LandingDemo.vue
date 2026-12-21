<script setup lang="ts">
// 落地页的产品演示窗（第 12 轮 U12-05，DOC-07 5.20 第 5.4 节）：用 HTML 演一段真实的辅导：
// 学生提问 → 导师的回答一段一段显影，带“讲义 · 第 3 节”出处 → 学生坚持错误说法 → 朱笔划掉旧说法、盖“更正” → 停一会儿，从头再来。
// 所有消息一开始就在版面里（只是透明），窗口高度不随播放变化；离开视口或“减少动态效果”时停在终态。
// 第 13 轮：指针停在窗口上时暂停，离开后从暂停处接着播；点“讲义 · 第 3 节”弹出讲义原文的一段，离开窗口时收起。
import { onBeforeUnmount, onMounted, ref } from 'vue'

const LAST = 9
const step = ref(LAST)
const root = ref<HTMLElement>()
// 每一步出现的时间（毫秒）：问 → 打字 → 三段回答 → 追问 → 打字 → 划线 → 更正正文；末尾停 5 秒
const AT = [300, 1100, 2100, 3100, 4100, 6000, 6800, 7900, 9000]
let timers: number[] = []
let playing = false
const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

function clear() { timers.forEach(clearTimeout); timers = [] }
// 从第 from 步接着播（0 = 从头）；到末尾停 5 秒再从头
function play(from = 0) {
  clear()
  playing = true
  step.value = from
  const base = from > 0 ? AT[from - 1] : 0
  AT.forEach((t, i) => { if (i >= from) timers.push(window.setTimeout(() => { step.value = i + 1 }, t - base)) })
  timers.push(window.setTimeout(() => { if (playing) play() }, AT[AT.length - 1] - base + 5200))
}
function stop() { playing = false; clear(); step.value = LAST }
// 悬停暂停：停在当前这一步；离开时从这一步接着播
const paused = ref(false)
let visible = false
function pause() { if (!playing) return; paused.value = true; clear() }
function resume() { cite.value = null; if (!paused.value) return; paused.value = false; if (visible) play(step.value >= LAST ? 0 : step.value) }
// 讲义原文：点出处胶囊弹出
const cite = ref<{ x: number; y: number } | null>(null)
function openCite(e: MouseEvent) {
  const b = (e.currentTarget as HTMLElement).getBoundingClientRect(), w = root.value!.getBoundingClientRect()
  cite.value = cite.value ? null : { x: Math.min(b.left - w.left, w.width - 300), y: b.bottom - w.top + 8 }
}

let io: IntersectionObserver | undefined
onMounted(() => {
  if (reduce || !('IntersectionObserver' in window) || !root.value) return
  io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (e.isIntersecting) { if (!playing && !paused.value) play() } else { paused.value = false; stop() } }, { threshold: 0.35 })
  io.observe(root.value)
})
onBeforeUnmount(() => { io?.disconnect(); clear() })
const on = (k: number) => ({ on: step.value >= k })
</script>

<template>
  <div ref="root" class="win" role="group" aria-label="一段辅导对话：学生问快速排序的复杂度，导师引用讲义回答；学生坚持错误说法时，导师划掉旧说法并给出更正。" @mouseenter="pause" @mouseleave="resume">
    <div class="bar" aria-hidden="true">
      <span class="dots"><i /><i /><i /></span>
      <span class="title">数据结构 · 排序</span>
      <span class="who">S017</span>
    </div>
    <div class="body">
      <div class="msg me" :class="on(1)">快速排序是不是总能做到 O(n log n)？</div>
      <div class="msg tutor">
        <span class="mark ink-mark" :class="{ live: step >= 2 && step < 3, on: step >= 2 }" />
        <div class="paras">
          <span class="typing" :class="{ on: step === 2 }"><i /><i /><i /></span>
          <p :class="on(3)">平均情况下是 O(n log n)：每次划分大致把数组分成两半，一共分 log n 层，每层比较约 n 次。</p>
          <p :class="on(4)">但不是“总能”。如果枢轴每次都选到最大或最小的元素，划分只少掉一个元素，就会退化成 O(n²)。<button class="cite" type="button" :aria-expanded="!!cite" data-test="demo-cite" @click="openCite">讲义 · 第 3 节</button></p>
          <p :class="on(5)">所以讲义里先随机选枢轴，避开这种输入。</p>
        </div>
      </div>
      <div class="msg me" :class="on(6)">可快排不是最快的排序吗？应该没有最坏情况吧。</div>
      <div class="msg tutor">
        <span class="mark ink-mark" :class="{ live: step === 7, on: step >= 7 }" />
        <div class="paras">
          <span class="typing" :class="{ on: step === 7 }"><i /><i /><i /></span>
          <p class="fix-line" :class="on(8)"><s class="strike">快排没有最坏情况</s><span class="seal-tag seal">更正</span></p>
          <p :class="on(9)">快排平均最快，最坏情况仍然存在：对已经排好序的数组，用第一个元素作枢轴，要比较约 n²/2 次。<span class="cite">讲义 · 第 3 节</span></p>
        </div>
      </div>
    </div>
    <span v-if="paused" class="paused" aria-hidden="true">已暂停</span>
    <Transition name="cite-pop">
      <div v-if="cite" class="cite-pop" :style="{ left: `${cite.x}px`, top: `${cite.y}px` }" role="note" data-test="demo-cite-pop">
        <div class="cp-h">《数据结构》 第 3 节 · 快速排序</div>
        <p>划分时若每次选到的枢轴恰好是最大或最小元素，每趟只排除一个元素，递归深度变为 n，比较次数约为 n(n−1)/2，即 O(n²)。</p>
        <p>为避免这种输入，实现时可随机选取枢轴，或取首、中、尾三者的中位数。</p>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.win { position: relative; width: 100%; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); overflow: hidden; text-align: left; }
.bar { display: flex; align-items: center; gap: 12px; height: 44px; padding: 0 16px; border-bottom: 1px solid var(--divider); background: var(--surface-2); }
.dots { display: inline-flex; gap: 6px; }
.dots i { width: 10px; height: 10px; border-radius: 50%; background: var(--fill-strong); }
.title { flex: 1; text-align: center; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-2); }
.who { font-size: var(--fs-caption); color: var(--text-muted); font-variant-numeric: tabular-nums; }
.body { display: grid; gap: 14px; padding: 22px clamp(16px, 3vw, 28px) 26px; font-size: var(--fs-callout); line-height: 1.7; }
.msg { transition: opacity 0.45s var(--ease-out), transform 0.55s var(--spring-soft); }
.msg.me { justify-self: end; max-width: 78%; padding: 9px 14px; border-radius: 18px 18px 6px 18px; background: var(--bubble-me); color: var(--on-bubble-me); }
.msg.me:not(.on) { opacity: 0; transform: translateY(14px) scale(0.96); }
.msg.tutor { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 12px; align-items: start; }
.mark { margin-top: 4px; transition: opacity 0.3s var(--ease); }
.mark:not(.on) { opacity: 0; }
.paras { position: relative; display: grid; gap: 6px; color: var(--text); }
.paras p { margin: 0; transition: opacity 0.6s var(--ease-out), transform 0.6s var(--ease-out), filter 0.6s var(--ease-out); }
.paras p:not(.on) { opacity: 0; transform: translateY(6px); filter: blur(4px); }
.typing { position: absolute; top: 8px; left: 0; opacity: 0; transition: opacity 0.2s var(--ease); }
.typing.on { opacity: 1; }
.cite { display: inline-flex; align-items: center; height: 22px; margin-left: 6px; padding: 0 9px; border: none; border-radius: var(--r-pill); background: var(--tint-soft); color: var(--accent-text); font: inherit; font-size: var(--fs-caption); font-weight: 600; vertical-align: 1px; white-space: nowrap; cursor: pointer; transition: background var(--dur-fast), transform 0.4s var(--spring); }
.cite:hover, .cite[aria-expanded='true'] { background: color-mix(in srgb, var(--tint) 16%, var(--surface)); }
.cite:active { transform: scale(0.95); }
/* 讲义原文：一张浮起的纸片，左边一道墨线 */
.cite-pop { position: absolute; z-index: 3; width: 292px; padding: 12px 14px; border-radius: 14px; background: var(--surface-raised); box-shadow: var(--shadow-float), inset 0 0 0 1px var(--border); font-size: var(--fs-footnote); line-height: 1.65; color: var(--text-2); }
.cite-pop p { margin: 4px 0 0; }
.cp-h { font-weight: 700; color: var(--ink-text); }
.cite-pop-enter-active { transition: opacity 0.2s var(--ease), transform 0.4s var(--spring); }
.cite-pop-leave-active { transition: opacity 0.12s var(--ease-in); }
.cite-pop-enter-from { opacity: 0; transform: translateY(-6px) scale(0.96); }
.cite-pop-leave-to { opacity: 0; }
.paused { position: absolute; top: 13px; right: 64px; font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); }
.fix-line { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
/* 朱笔：一道线从左到右划过旧说法，随后盖上“更正” */
.strike { text-decoration: none; color: var(--text-muted); background: linear-gradient(var(--seal), var(--seal)) no-repeat 0 55% / 0% 2px; transition: background-size 0.6s var(--ease-out) 0.15s; }
.fix-line.on .strike { background-size: 100% 2px; }
.seal { transform: scale(0.6) rotate(-6deg); opacity: 0; transition: transform 0.45s var(--spring) 0.7s, opacity 0.2s var(--ease) 0.7s; }
.fix-line.on .seal { transform: rotate(-3deg); opacity: 1; }
@media (max-width: 560px) { .msg.me { max-width: 90%; } .who { display: none; } .cite-pop { width: calc(100% - 32px); left: 16px !important; } }
@media (prefers-reduced-motion: reduce) {
  .msg, .paras p, .strike, .seal, .mark { transition: none; }
}
</style>
