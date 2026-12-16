<script setup lang="ts">
// 工具栏（DOC-07 5.0 第 5.1 节）：吸在窗框内沿的功能层，最多三组。
// 前端：边栏开关与返回放在同一个玻璃胶囊里，后面紧跟行内标题；中部：页面放进来的视图控件（如时间范围）；
// 末端：页面放进来的操作（最多一个突出的主操作）与账号菜单。页面通过 <ToolbarItems> 把控件送到 #tb-center / #tb-trailing。
// 返回按钮只有箭头，上一屏的名称放在无障碍标签与悬停提示里。
// 工具栏本身没有底色，内容滚到下面时才出现苹果式半透明材质与底部发丝线；
// 总览页的墨带滚出去以后，工具栏换成一条细墨条（墨带收进工具栏），控件改用浅色（第 13 轮）。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AccountMenu from './AccountMenu.vue'
import Icon from './Icon.vue'
import { inkBar, inlineTitle, pinnedTitle, showInlineTitle, sidebarOpen, toggleSidebar } from '@/composables/useShell'
import { isActive, NAV } from '@/nav'
import { SIDEBAR_SHORTCUT } from '@/composables/useShell'

defineProps<{ withSidebar: boolean }>()
const route = useRoute()
const router = useRouter()
// 返回按钮显示上一屏的名称：从哪一页进来就回哪一页；直接打开链接时回到默认的上级页面
const back = computed(() => {
  const meta = route.meta.back as { to: string; label: string } | undefined
  if (!meta) return undefined
  void route.fullPath
  const prev = (window.history.state as { back?: string } | null)?.back
  const path = prev?.split(/[?#]/)[0] || ''
  const item = Object.values(NAV).flat().flatMap((g) => g.items).find((n) => isActive(n, path))
  const label = path === '/learn' ? '学习' : item?.label
  if (prev && label) return { to: prev, label, history: true }
  // 默认上级页面里的 :参数 用当前地址的参数补上（如讲义回到所属课程）
  return { ...meta, to: meta.to.replace(/:(\w+)/g, (_, k: string) => String(route.params[k] ?? '')), history: false }
})
// 放不下时（中部控件与两侧按钮会重叠），中部控件换到第二行，占满整行居中（W12-01）。
// 三栏是 1fr auto 1fr：两侧各分到 (宽 − 中部 − 间距) / 2，前端或末端的内容比这宽就算放不下。
const tb = ref<HTMLElement>()
const tight = ref(false)
function measure() {
  const el = tb.value
  if (!el) return
  const center = el.querySelector<HTMLElement>('#tb-center')?.firstElementChild as HTMLElement | null
  if (!center || !center.childElementCount) { tight.value = false; return }
  const cs = getComputedStyle(el)
  const inner = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
  const gap = parseFloat(cs.columnGap) || 12
  const w = (x: Element | null | undefined) => (x ? (x as HTMLElement).getBoundingClientRect().width : 0)
  const lead = w(el.querySelector('.lead .cap'))
  const items = el.querySelector<HTMLElement>('#tb-trailing')
  const trail = [...(items?.children || [])].reduce((a, c) => a + w(c), 0) + (items?.childElementCount ? 10 : 0) + w(el.querySelector('.trail > .acct'))
  const side = (inner - w(center) - 2 * gap) / 2
  tight.value = Math.max(lead, trail) + 8 > side
}
let ro: ResizeObserver | undefined
let mo: MutationObserver | undefined
let raf = 0
const schedule = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(measure) }
const scrolled = ref(false)
const onScroll = () => { scrolled.value = window.scrollY > 2 }
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll()
  if (!tb.value) return
  ro = new ResizeObserver(schedule)
  ro.observe(tb.value)
  // 页面送进来的控件变了（换页、按钮出现或消失），重新量；控件自身尺寸变化也要量
  mo = new MutationObserver(() => { tb.value?.querySelectorAll('#tb-center > *, #tb-trailing > *').forEach((c) => ro?.observe(c)); schedule() })
  mo.observe(tb.value, { childList: true, subtree: true })
  schedule()
})
onBeforeUnmount(() => { window.removeEventListener('scroll', onScroll); ro?.disconnect(); mo?.disconnect(); cancelAnimationFrame(raf) })
function goBack() {
  if (back.value?.history) router.back()
  else if (back.value) router.push(back.value.to)
}
</script>

<template>
  <header ref="tb" class="tb" :class="{ scrolled, tight, ink: inkBar }">
    <div class="lead">
      <div v-if="withSidebar || back" class="cap glass group">
        <button v-if="withSidebar" class="icon-btn" type="button" :aria-label="sidebarOpen ? '隐藏边栏' : '显示边栏'"
                :title="`${sidebarOpen ? '隐藏边栏' : '显示边栏'}（${SIDEBAR_SHORTCUT}）`" :aria-expanded="sidebarOpen" @click="toggleSidebar()">
          <Icon name="sidebar" :size="19" />
        </button>
        <Transition name="back">
          <button v-if="back" :key="back.label" class="icon-btn back" type="button" :aria-label="`返回${back.label}`" :title="`返回${back.label}`" @click="goBack">
            <Icon name="chevron-left" :size="21" />
          </button>
        </Transition>
      </div>
      <div class="title" :class="{ on: pinnedTitle || showInlineTitle }" :aria-hidden="!pinnedTitle && !showInlineTitle">{{ pinnedTitle || inlineTitle }}</div>
    </div>
    <div id="tb-center" class="center" />
    <div class="trail">
      <div id="tb-trailing" class="items" />
      <AccountMenu />
    </div>
  </header>
</template>

<style scoped>
.tb { position: sticky; top: var(--frame); z-index: 40; display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 12px; min-height: 64px; padding: 12px var(--gutter); }
/* 滚动后出现半透明材质与底部发丝线；材质透出下面滚过的内容 */
.tb::before {
  content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none; opacity: 0; transition: opacity 0.3s var(--ease);
  background: color-mix(in srgb, var(--bg) 72%, transparent); backdrop-filter: var(--glass-blur); -webkit-backdrop-filter: var(--glass-blur);
  border-bottom: 1px solid var(--glass-edge);
}
@media (prefers-reduced-transparency: reduce) { .tb::before { background: var(--bg); } }
.tb.scrolled::before { opacity: 1; }
/* 放不下：前端与末端在第一行，中部控件在第二行居中 */
.tb.tight { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: 'lead trail' 'center center'; row-gap: 10px; }
.tb.tight .lead { grid-area: lead; }
.tb.tight .trail { grid-area: trail; }
.tb.tight .center { grid-area: center; }
.lead { display: flex; align-items: center; gap: 12px; min-width: 0; }
.center { display: flex; justify-content: center; min-width: 0; }
.trail { display: flex; align-items: center; justify-content: flex-end; gap: 10px; min-width: 0; }
.items { display: flex; align-items: center; gap: 8px; }
.items:empty { display: none; }
/* 前端的按钮组：一枚材质胶囊，两个按钮之间一条分隔 */
.group { display: inline-flex; align-items: center; min-height: 38px; padding: 0 2px; border-radius: 12px; flex-shrink: 0; }
.icon-btn {
  position: relative; display: grid; place-items: center; width: 36px; height: 34px; padding: 0; border: none; border-radius: 10px; background: transparent;
  color: var(--text-muted); cursor: pointer; transition: background var(--dur-fast), color var(--dur-fast), transform 0.45s var(--spring);
}
@media (hover: hover) { .icon-btn:hover { background: rgba(17, 26, 46, 0.06); color: var(--text); } }
.icon-btn:active { transform: scale(0.88); transition-duration: 0.1s; }
.icon-btn + .icon-btn::before { content: ''; position: absolute; left: -1px; top: 9px; bottom: 9px; width: 1px; background: var(--divider); }
.back { color: var(--tint); }
.title { font-family: var(--font-display); font-weight: 700; font-size: var(--fs-headline); letter-spacing: -0.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; opacity: 0; transform: translateY(8px); transition: opacity var(--dur) var(--ease), transform 0.45s var(--spring-soft); }
.title.on { opacity: 1; transform: none; }
.back-enter-active { transition: opacity var(--dur) var(--ease), transform 0.45s var(--spring-soft), width 0.4s var(--sheet); }
.back-leave-active { transition: opacity 0.12s var(--ease), width 0.25s var(--sheet); }
.back-enter-from { opacity: 0; transform: translateX(-8px) scale(0.8); width: 0; }
.back-leave-to { opacity: 0; width: 0; }
@media (pointer: coarse) { .group { min-height: 44px; } .icon-btn { width: 44px; height: 42px; } }
/* 细墨条：深墨渐变从上沿落下（sheet 曲线），带内控件用浅色 */
.tb::after { content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none; background: var(--band); box-shadow: var(--band-shadow);
  transform: scaleY(0); transform-origin: top; opacity: 0; transition: transform 0.45s var(--sheet), opacity 0.25s var(--ease); }
.tb.ink::after { transform: none; opacity: 1; }
.tb.ink { --text: var(--on-band); --text-2: var(--on-band); --text-muted: var(--on-band-2); --fill: rgba(245, 247, 252, 0.12); --seg-on: #f5f7fc;
  --glass: rgba(245, 247, 252, 0.1); --glass-strong: rgba(245, 247, 252, 0.14); --glass-edge: rgba(245, 247, 252, 0.16); --divider: rgba(245, 247, 252, 0.18); --tint: var(--ink-on); color: var(--on-band); }
.tb.ink .title { color: var(--on-band); }
/* 细墨条里弹出的账号菜单仍是浅色材质，取回原来的取值 */
.tb.ink :deep(.menu) { --text: #111a2e; --text-2: #354058; --text-muted: #4d586e; --fill: #e7ebf1; --seg-on: #fdfdfe; --divider: #e7eaf0; --tint: #1f3a93;
  --glass: rgba(246, 248, 251, 0.72); --glass-strong: rgba(251, 252, 253, 0.9); --glass-edge: rgba(17, 26, 46, 0.08); color: var(--text); }
.tb.ink :deep(.seg button.on) { color: var(--ink-text); }
.tb.ink :deep(.btn-primary) { background: #f5f7fc; color: var(--ink-text); box-shadow: none; }
@media (hover: hover) { .tb.ink .icon-btn:hover { background: rgba(245, 247, 252, 0.12); } }
@media (prefers-reduced-motion: reduce) { .tb::after { transition: opacity 0.2s var(--ease); transform: none; } }
@media print { .tb { display: none; } }
</style>
