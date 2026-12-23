<script setup lang="ts">
// 导入进度（DOC-07 3.0 第 5 节；progress-indicators.md › Best practices）：
// 解析阶段不知道总数时用不确定的横条，知道章节总数后改为确定进度；下方一行写正在做的具体事情，不写“处理中”。
// 横条本身是 progressbar，读屏读出当前步骤文字。
// 第 11 轮 U11-01：进行中横条上有流动的光泽，数字变化时滚动过去、刚变的数字轻轻提亮；断线超过 5 秒时下方写“连接断了，正在重连”。
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{ done: number; total: number; step: string; compact?: boolean; offline?: boolean; idle?: boolean }>()
const known = computed(() => props.total > 0)
const pct = computed(() => (known.value ? Math.min(100, (props.done / props.total) * 100) : 0))
const moving = computed(() => known.value && props.done < props.total && !props.idle && !props.offline)

// 数字过渡：从旧值数到新值（最多 0.6 秒），减少动态效果时直接跳到新值
const shown = ref(props.done)
const bump = ref(0)
let raf = 0
const reduce = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
watch(() => props.done, (to, from) => {
  cancelAnimationFrame(raf)
  if (to > (from ?? 0)) bump.value++
  if (reduce || typeof requestAnimationFrame === 'undefined' || Math.abs(to - shown.value) <= 1) { shown.value = to; return }
  const start = shown.value
  const t0 = performance.now()
  const dur = Math.min(600, 120 + 40 * Math.abs(to - start))
  const tick = (now: number) => {
    const k = Math.min(1, (now - t0) / dur)
    shown.value = Math.round(start + (to - start) * (1 - (1 - k) ** 3))
    if (k < 1) raf = requestAnimationFrame(tick)
  }
  raf = requestAnimationFrame(tick)
})
onBeforeUnmount(() => cancelAnimationFrame(raf))
</script>

<template>
  <div class="ip" :class="{ compact, offline }">
    <div class="bar" role="progressbar" :aria-valuemin="0" :aria-valuemax="known ? total : undefined" :aria-valuenow="known ? done : undefined" :aria-valuetext="offline ? '连接断了，正在重连' : step">
      <span v-if="known" class="fill" :class="{ moving }" :style="{ width: `${pct}%` }" />
      <span v-else-if="!offline" class="sweep" />
    </div>
    <p class="step">
      <Transition name="swap" mode="out-in">
        <span :key="offline ? '~' : step" class="what" :class="{ warn: offline }">{{ offline ? '连接断了，正在重连' : step }}</span>
      </Transition>
      <span v-if="known" class="num muted"><b :key="bump" class="n" :class="{ lit: bump }">{{ shown }}</b>/{{ total }}</span>
    </p>
  </div>
</template>

<style scoped>
.ip { display: grid; gap: 6px; min-width: 0; }
.bar { position: relative; height: 6px; border-radius: 3px; background: var(--fill-strong); overflow: hidden; }
.compact .bar { height: 4px; }
.fill { position: absolute; inset: 0 auto 0 0; overflow: hidden; border-radius: inherit; background: linear-gradient(90deg, color-mix(in srgb, var(--tint) 60%, var(--surface)), var(--tint)); transition: width 0.6s var(--ease-out); }
/* 进行中的光泽：一道浅色高光沿横条流过，告诉人后台在动 */
.fill.moving::after { content: ''; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 20%, color-mix(in srgb, var(--surface) 55%, transparent) 50%, transparent 80%); background-size: 200% 100%; animation: gloss 1.6s var(--ease) infinite; }
@keyframes gloss { from { background-position: 150% 0; } to { background-position: -50% 0; } }
.offline .fill { filter: saturate(0.3); opacity: 0.7; }
.sweep { position: absolute; top: 0; bottom: 0; width: 32%; border-radius: inherit; background: linear-gradient(90deg, transparent, var(--tint), transparent); animation: sweep 1.4s var(--ease) infinite; }
@keyframes sweep { from { left: -32%; } to { left: 100%; } }
.step { display: flex; gap: 8px; justify-content: space-between; margin: 0; font-size: var(--fs-footnote); color: var(--text-2); min-width: 0; }
.what { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.what.warn { color: var(--pressure); }
.n { font-weight: 600; color: var(--text); }
.n.lit { animation: lit 0.9s var(--ease-out); }
@keyframes lit { from { color: var(--tint); } to { color: var(--text); } }
.swap-enter-active { transition: opacity 0.2s var(--ease), transform 0.25s var(--ease-out); }
.swap-leave-active { transition: opacity 0.12s var(--ease); }
.swap-enter-from { opacity: 0; transform: translateY(3px); }
.swap-leave-to { opacity: 0; }
/* 减少动态效果：不确定状态改为静止的半透明满条，不加光泽和数字动画 */
@media (prefers-reduced-motion: reduce) {
  .sweep { animation: none; left: 0; width: 100%; opacity: 0.35; }
  .fill { transition: none; }
  .fill.moving::after, .n.lit { animation: none; }
  .swap-enter-active, .swap-leave-active { transition: none; }
}
</style>
