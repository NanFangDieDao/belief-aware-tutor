// 手绘图表的公共部分（第 15 轮 R15-04/05，DOC-07 5.27）：刻度、进入视口才播放、悬停聚焦与跟随指针的提示框。
// 动效只用位移、缩放与透明度，每段不超过 600ms，减少动态效果时直接给出终态。
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { prefersReducedMotion } from './useMotion'

/** 好读的刻度：把 [min, max] 扩到整步长，返回刻度值。 */
export function niceScale(values: number[], count = 5): { lo: number; hi: number; ticks: number[] } {
  const v = values.filter((x) => Number.isFinite(x))
  let lo = Math.min(0, ...v)
  let hi = Math.max(0, ...v)
  if (lo === hi) hi = lo + 1
  const raw = (hi - lo) / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag
  lo = Math.floor(lo / step) * step
  hi = Math.ceil(hi / step) * step
  const ticks: number[] = []
  for (let t = lo; t <= hi + step / 2; t += step) ticks.push(Math.round(t / step) * step)
  return { lo, hi, ticks }
}

/** 值在刻度上的位置（百分比）。 */
export const at = (x: number, lo: number, hi: number) => ((x - lo) / (hi - lo)) * 100

/** 元素第一次进入视口时变为 true（只播一次）；减少动态效果时一开始就是 true。元素晚于组件挂载出现（v-if）时也能接上。 */
export function useInView(el: Ref<HTMLElement | undefined>, threshold = 0.15) {
  const shown = ref(prefersReducedMotion())
  let io: IntersectionObserver | undefined
  watch(el, (node) => {
    io?.disconnect()
    if (shown.value || !node) return
    if (typeof IntersectionObserver === 'undefined') { shown.value = true; return }
    io = new IntersectionObserver((es) => {
      if (es.some((e) => e.isIntersecting)) { shown.value = true; io?.disconnect() }
    }, { threshold })
    io.observe(node)
  }, { immediate: true, flush: 'post' })
  onBeforeUnmount(() => io?.disconnect())
  return shown
}

/** 指针离视口顶部不到这么远时，提示框改放到下方：顶部有 76px 的吸顶工具栏，提示框最高约 150px。 */
const TOP_ROOM = 260

/** 悬停聚焦：当前项 id 与提示框位置（相对图表容器）。 */
export function useHoverTip(box: Ref<HTMLElement | undefined>) {
  const hover = ref<string | null>(null)
  const tip = ref({ x: 0, y: 0, flip: false, below: false })
  function move(e: PointerEvent | MouseEvent, id: string) {
    hover.value = id
    const r = box.value?.getBoundingClientRect()
    if (!r) return
    const x = e.clientX - r.left
    tip.value = { x, y: e.clientY - r.top, flip: x > r.width - 260, below: e.clientY < TOP_ROOM }
  }
  /** 键盘聚焦时，把提示框放在元素旁边。 */
  function focusAt(el: HTMLElement, id: string) {
    hover.value = id
    const r = box.value?.getBoundingClientRect()
    const b = el.getBoundingClientRect()
    if (!r) return
    const x = b.left - r.left + b.width / 2
    tip.value = { x, y: b.top - r.top + b.height / 2, flip: x > r.width - 260, below: b.top < TOP_ROOM }
  }
  const leave = () => { hover.value = null }
  return { hover, tip, move, focusAt, leave }
}

/** 数字格式：百分点一位小数，分数三位小数；负号用真正的减号。 */
export function fmtNum(x: number | null | undefined, digits = 1) {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—'
  const s = Math.abs(x).toFixed(digits)
  return (x < 0 && Number(s) !== 0 ? '−' : '') + s
}
