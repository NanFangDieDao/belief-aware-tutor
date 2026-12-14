<script setup lang="ts">
// 引用弹出框（DOC-07 3.0 第 5.3 节）：讲义徽标、讲义名、章节与页码，以及片段原文（至多 8 行，可滚动）。
// 功能层玻璃材质；宽窗口贴着引用标记弹出，放不下时翻到上方；手机宽度改为底部面板（popovers.md › Mobile）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import LectureBadge from '@/components/LectureBadge.vue'
import Icon from '@/components/Icon.vue'
import type { ChunkOut } from '@/api/types'
import { closeCite, keepCite, leaveCite, popAnchor, popByKeyboard, popCite } from '@/composables/useCitePopover'
import { useConversation } from '@/stores/conversation'
import RichReply from '@/components/chat/RichReply.vue'

const cv = useConversation()
const el = ref<HTMLElement>()
const chunk = ref<ChunkOut | null>(null)
const failed = ref(false)
const pos = ref<{ left: number; top: number; above: boolean } | null>(null)
const q = window.matchMedia('(max-width: 600px)')
const sheet = ref(q.matches)
const onMq = (e: MediaQueryListEvent) => { sheet.value = e.matches }

// 悬停打开后又被点击或回车：改为固定打开，焦点移入
watch(popByKeyboard, (k) => { if (k && popCite.value) nextTick(() => el.value?.focus()) })
watch(popCite, async (c) => {
  chunk.value = null
  failed.value = false
  if (!c) return
  await nextTick()
  place()
  if (popByKeyboard.value || sheet.value) el.value?.focus()
  try {
    const got = await cv.chunk(c.chunk_id)
    if (popCite.value?.chunk_id === c.chunk_id) chunk.value = got
  } catch { failed.value = true }
  await nextTick()
  place()
})
function place() {
  const a = popAnchor.value
  if (!a || !el.value || sheet.value) { pos.value = null; return }
  const r = a.getBoundingClientRect()
  const w = el.value.offsetWidth
  const h = el.value.offsetHeight
  const above = r.bottom + 10 + h > window.innerHeight - 8 && r.top - 10 - h > 8
  const left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8)
  pos.value = { left, top: above ? r.top - 10 - h : r.bottom + 10, above }
}
function onDown(e: PointerEvent) {
  if (!popCite.value) return
  const t = e.target as Node
  if (el.value?.contains(t) || popAnchor.value?.contains(t)) return
  closeCite()
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && popCite.value) { e.stopPropagation(); closeCite(true) } }
// 滚动时弹出框跟着引用标记走；标记滚出可视区才收起
function onScroll(e: Event) {
  if (!popCite.value || sheet.value) return
  if (el.value && e.target instanceof Node && el.value.contains(e.target)) return
  const r = popAnchor.value?.getBoundingClientRect()
  if (!r || r.bottom < 0 || r.top > window.innerHeight) closeCite()
  else place()
}
onMounted(() => {
  document.addEventListener('pointerdown', onDown)
  document.addEventListener('keydown', onKey, true)
  window.addEventListener('resize', place)
  document.addEventListener('scroll', onScroll, true)
  q.addEventListener('change', onMq)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDown)
  document.removeEventListener('keydown', onKey, true)
  window.removeEventListener('resize', place)
  document.removeEventListener('scroll', onScroll, true)
  q.removeEventListener('change', onMq)
  closeCite()
})
const where = computed(() => {
  const c = popCite.value
  const page = c?.page || chunk.value?.loc
  return [c?.section, page].filter(Boolean).join(' · ')
})
</script>

<template>
  <Transition name="scrim"><div v-if="popCite && sheet" class="scrim" aria-hidden="true" @click="closeCite()" /></Transition>
  <Transition :name="sheet ? 'sheet' : 'pop'">
    <div v-if="popCite" ref="el" class="pop glass" :class="{ sheet, above: pos?.above }" role="dialog" tabindex="-1"
         :aria-label="`讲义出处 ${popCite.n}`" :style="pos ? { left: `${pos.left}px`, top: `${pos.top}px` } : undefined"
         @mouseenter="keepCite" @mouseleave="leaveCite">
      <div v-if="sheet" class="grabber" aria-hidden="true" />
      <div class="src">
        <LectureBadge v-if="chunk" :id="chunk.lecture.id" :size="32" />
        <span v-else class="skel badge-ph" aria-hidden="true" />
        <div class="src-t">
          <div class="lec">{{ popCite.lecture }}</div>
          <div class="sec">{{ where }}</div>
        </div>
        <button class="x" type="button" aria-label="关闭" @click="closeCite(true)"><Icon name="xmark" :size="16" /></button>
      </div>
      <div class="body">
        <template v-if="chunk"><RichReply class="text" :text="chunk.text" :citations="[]" /></template>
        <p v-else-if="failed" class="muted">暂时打不开</p>
        <div v-else class="skel-lines" aria-hidden="true"><span class="skel" /><span class="skel" /><span class="skel short" /></div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.pop { position: fixed; z-index: 80; width: min(400px, calc(100vw - 16px)); border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-float); padding: 14px 16px 16px; outline: none; }
.src { display: flex; align-items: center; gap: 10px; }
.src-t { flex: 1; min-width: 0; line-height: 1.35; }
.lec { font-family: var(--font-display); font-weight: 600; font-size: var(--fs-callout); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sec { font-size: var(--fs-footnote); color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.x { width: 30px; height: 30px; display: grid; place-items: center; border: none; border-radius: 50%; transition: background var(--dur-fast), transform 0.35s var(--spring); background: var(--fill); color: var(--text-2); cursor: pointer; flex-shrink: 0; }
.x:hover { background: var(--fill-strong); }
.x:active { transform: scale(0.88); transition-duration: 0.08s; }
.body { margin-top: 12px; padding: 12px 14px; border-radius: 14px; background: var(--surface-2); }
/* 至多约 8 行，超出可滚动 */
.text { margin: 0; max-height: calc(1.6em * 8); overflow-y: auto; white-space: pre-wrap; font-size: var(--fs-subhead); line-height: 1.6; color: var(--text-2); }
.badge-ph { width: 32px; height: 32px; border-radius: 9px; flex-shrink: 0; }
.skel-lines { display: grid; gap: 8px; } .skel-lines .skel { height: 12px; } .skel-lines .short { width: 60%; }
/* 从被点的编号处长出来，弹簧收尾；收起更快 */
.pop { transform-origin: top left; }
.pop.above { transform-origin: bottom left; }
.pop-enter-active { transition: opacity 0.18s var(--ease), transform 0.45s var(--spring-soft); }
.pop-leave-active { transition: opacity 0.12s var(--ease), transform 0.14s var(--ease-in); }
.pop-enter-from { opacity: 0; transform: translateY(-6px) scale(0.86); }
.pop-leave-to { opacity: 0; transform: scale(0.96); }
.pop.above.pop-enter-from { transform: translateY(6px) scale(0.86); }
/* 手机宽度：底部面板 */
.pop.sheet { left: 0; right: 0; bottom: 0; top: auto; width: auto; border-radius: var(--r-panel) var(--r-panel) 0 0; padding: 6px 18px calc(18px + env(safe-area-inset-bottom)); }
.grabber { width: 36px; height: 5px; border-radius: 3px; background: var(--fill-strong); margin: 2px auto 10px; }
.sheet .text { max-height: 40vh; }
.sheet-enter-active { transition: transform 0.45s var(--sheet); }
.sheet-leave-active { transition: transform 0.28s var(--sheet); }
.sheet-enter-from, .sheet-leave-to { transform: translateY(100%); }
.scrim { position: fixed; inset: 0; z-index: 79; background: var(--scrim); }
.scrim-enter-active, .scrim-leave-active { transition: opacity 0.2s; }
.scrim-enter-from, .scrim-leave-to { opacity: 0; }
@media (prefers-reduced-motion: reduce) { .pop-enter-from, .pop-leave-to, .sheet-enter-from, .sheet-leave-to { transform: none; } }
</style>
