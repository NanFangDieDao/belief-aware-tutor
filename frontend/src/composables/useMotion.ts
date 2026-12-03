// 动效组合式函数（DOC-04 6.3）：rise、countUp、growBar、drawLine、popIn。减少动态效果时直接给出终态。
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

export function prefersReducedMotion() {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches || document.documentElement.dataset.reducedMotion === '1'
}

const easeOutCubic = (t: number) => 1 - (1 - t) ** 3

/** 数字滚动：1.2 秒，缓出（三次方）。 */
export function useCountUp(target: Ref<number | null | undefined>, duration = 1200) {
  const shown = ref(0)
  let raf = 0
  const run = (to: number) => {
    cancelAnimationFrame(raf)
    if (prefersReducedMotion()) { shown.value = to; return }
    const from = shown.value
    const t0 = performance.now()
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / duration)
      shown.value = from + (to - from) * easeOutCubic(p)
      if (p < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }
  watch(target, (v) => run(Number(v ?? 0)), { immediate: true })
  onBeforeUnmount(() => cancelAnimationFrame(raf))
  return shown
}

/** 列表项依次出现的延迟（上浮淡入 90ms、条形生长 120ms），写到 --i 上由 motion.css 使用。 */
export const stagger = (i: number) => ({ '--i': String(i) })

export function useMotion() {
  return {
    reduced: prefersReducedMotion(),
    rise: 'rise',
    growBar: 'grow',
    popIn: 'pop',
    countUp: useCountUp,
    /** ECharts 的描线动画参数：1.8 秒；减少动态效果时关闭。 */
    drawLine: () => (prefersReducedMotion() ? { animation: false } : { animationDuration: 1800, animationEasing: 'cubicOut' as const }),
  }
}
