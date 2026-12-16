<script setup lang="ts">
// 弹层（DOC-07 5.20 第 5.2 节，第 12 轮）：页首、表格或卡片里的按钮弹出的一小块菜单 / 面板（popovers.md、menus.md）。
// 实色材质，从按钮一角以弹簧长出、收起更快；Esc 或点外部关闭，焦点回到按钮；菜单里上下方向键移动。
// 面板挂到 body 上、按按钮位置定位（不被表格或卡片的滚动区裁掉），下方放不下时向上弹出；页面滚动或窗口变化时收起。
// 触发按钮由使用方写在 trigger 插槽里，绑定插槽给的 attrs（aria-haspopup / aria-expanded / onClick）。
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'

const props = withDefaults(defineProps<{ label: string; align?: 'start' | 'end'; menu?: boolean; width?: number }>(), { align: 'start' })
const open = ref(false)
const root = ref<HTMLElement>()
const panel = ref<HTMLElement>()
const pos = ref<{ top?: number; bottom?: number; left?: number; right?: number; up: boolean }>({ up: false })
const FOCUSABLE = '[role="menuitem"]:not(:disabled), button:not(:disabled), a[href], input, select, textarea'

const trigger = () => root.value?.querySelector<HTMLElement>('[aria-haspopup]') ?? root.value
function onDoc(e: MouseEvent) {
  const t = e.target as Node
  if (!root.value?.contains(t) && !panel.value?.contains(t)) close()
}
function onMove() { close() }
function place() {
  const r = trigger()?.getBoundingClientRect()
  if (!r) return
  const vw = window.innerWidth
  const vh = window.innerHeight
  const up = r.bottom + 260 > vh && r.top > vh - r.bottom
  pos.value = {
    up,
    ...(up ? { bottom: vh - r.top + 8 } : { top: r.bottom + 8 }),
    ...(props.align === 'end' ? { right: Math.max(16, vw - r.right) } : { left: Math.max(16, Math.min(r.left, vw - (props.width || 220) - 16)) }),
  }
}
async function show() {
  place()
  open.value = true
  document.addEventListener('mousedown', onDoc)
  window.addEventListener('resize', onMove)
  window.addEventListener('scroll', onMove, { passive: true, capture: true })
  await nextTick()
  panel.value?.querySelector<HTMLElement>(FOCUSABLE)?.focus()
}
function unbind() {
  document.removeEventListener('mousedown', onDoc)
  window.removeEventListener('resize', onMove)
  window.removeEventListener('scroll', onMove, { capture: true })
}
function close(refocus = false) {
  if (!open.value) return
  open.value = false
  unbind()
  if (refocus) trigger()?.focus()
}
function toggle() { if (open.value) close(); else show() }
onBeforeUnmount(unbind)

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') { e.stopPropagation(); close(true); return }
  if (e.key === 'Tab' && panel.value?.contains(e.target as Node)) { close(true); return }
  if (!props.menu || !panel.value || !['ArrowDown', 'ArrowUp'].includes(e.key)) return
  e.preventDefault()
  const items = [...panel.value.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)')]
  const i = items.indexOf(document.activeElement as HTMLElement)
  items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]?.focus()
}
const attrs = computed(() => ({ 'aria-haspopup': (props.menu ? 'menu' : 'dialog') as 'menu' | 'dialog', 'aria-expanded': open.value, onClick: toggle }))
const style = computed(() => {
  const p = pos.value
  const px = (v?: number) => (v === undefined ? undefined : `${v}px`)
  return { top: px(p.top), bottom: px(p.bottom), left: px(p.left), right: px(p.right), width: props.width ? `${props.width}px` : undefined }
})
defineExpose({ close, show })
</script>

<template>
  <div ref="root" class="pop" @keydown="onKey">
    <slot name="trigger" :attrs="attrs" :open="open" />
    <Teleport to="body">
      <Transition name="pop">
        <div v-if="open" ref="panel" class="pop-panel glass solid" :class="[align, { up: pos.up }]" :role="menu ? 'menu' : 'dialog'" :aria-label="label"
             :style="style" @keydown="onKey">
          <slot :close="close" />
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.pop { position: relative; display: inline-flex; max-width: 100%; }
.pop-panel {
  position: fixed; z-index: 120; min-width: 220px; max-width: min(360px, calc(100vw - 32px));
  padding: 6px; border-radius: 16px; transform-origin: top left;
}
.pop-panel.end { transform-origin: top right; }
.pop-panel.up { transform-origin: bottom left; }
.pop-panel.up.end { transform-origin: bottom right; }
.pop-enter-active { transition: transform 0.42s var(--spring-soft); }
.pop-leave-active { transition: opacity 0.14s var(--ease), transform 0.14s var(--ease-in); }
.pop-enter-from { transform: scale(0.86); }
.pop-leave-to { opacity: 0; transform: scale(0.95); }
@media (prefers-reduced-motion: reduce) { .pop-enter-active, .pop-leave-active { transition: none; } }
</style>
