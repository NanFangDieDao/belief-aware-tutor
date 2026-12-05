// 引用弹出框的共享状态（DOC-07 3.0 第 5.3 节）：同一时刻只开一个（popovers.md › Best practices：Show one popover at a time）。
// 点击、回车打开并把焦点移入；悬停 0.4 秒打开、不移焦点；点外部或 Esc 关闭，焦点回到引用标记。
import { ref, shallowRef } from 'vue'
import type { Cite } from '@/utils/cite'

export const popCite = shallowRef<Cite | null>(null)
export const popAnchor = shallowRef<HTMLElement | null>(null)
export const popByKeyboard = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
let closeTimer: ReturnType<typeof setTimeout> | null = null

export function openCite(c: Cite, el: HTMLElement, focus = false) {
  cancelHover()
  popCite.value = c
  popAnchor.value = el
  popByKeyboard.value = focus
}
export function toggleCite(c: Cite, el: HTMLElement) {
  // 悬停已经打开的弹出框，点击或回车时不收起，而是改为固定打开并把焦点移入
  if (popAnchor.value === el && popByKeyboard.value) closeCite()
  else openCite(c, el, true)
}
export function hoverCite(c: Cite, el: HTMLElement) {
  if (closeTimer) { clearTimeout(closeTimer); closeTimer = null }
  if (popAnchor.value === el) return
  cancelHover()
  timer = setTimeout(() => openCite(c, el), 400)
}
export function leaveCite() {
  cancelHover()
  if (popByKeyboard.value || !popAnchor.value) return
  closeTimer = setTimeout(closeCite, 250)
}
export function keepCite() { if (closeTimer) { clearTimeout(closeTimer); closeTimer = null } }
function cancelHover() { if (timer) { clearTimeout(timer); timer = null } }
export function closeCite(returnFocus = false) {
  cancelHover()
  const a = popAnchor.value
  popCite.value = null
  popAnchor.value = null
  if (returnFocus) a?.focus()
}
