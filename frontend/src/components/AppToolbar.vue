<script setup lang="ts">
// 工具栏（DOC-07 2.2 第 5 节，toolbars.md › Item groupings）：吸顶的功能层，最多三组。
// 前端：边栏开关与返回放在同一个玻璃胶囊里，后面紧跟行内标题；中部：页面放进来的视图控件（如时间范围）；
// 末端：页面放进来的操作（最多一个突出的主操作）与账号菜单。页面通过 <ToolbarItems> 把控件送到 #tb-center / #tb-trailing。
// 返回按钮只有箭头（toolbars.md › Navigation：用标准的返回按钮，不要写“返回”二字），上一屏的名称放在无障碍标签与悬停提示里。
// 工具栏本身不用实色背景，而是“滚动边缘效果”：内容滚到下面时才出现模糊与渐隐。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AccountMenu from './AccountMenu.vue'
import Icon from './Icon.vue'
import { inlineTitle, pinnedTitle, showInlineTitle, sidebarOpen, toggleSidebar } from '@/composables/useShell'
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
  return prev && label ? { to: prev, label, history: true } : { ...meta, history: false }
})
const scrolled = ref(false)
const onScroll = () => { scrolled.value = window.scrollY > 2 }
onMounted(() => { window.addEventListener('scroll', onScroll, { passive: true }); onScroll() })
onBeforeUnmount(() => window.removeEventListener('scroll', onScroll))
function goBack() {
  if (back.value?.history) router.back()
  else if (back.value) router.push(back.value.to)
}
</script>

<template>
  <header class="tb" :class="{ scrolled }">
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
.tb { position: sticky; top: 0; z-index: 40; display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 12px; min-height: 60px; padding: 10px calc(var(--gutter) - 8px); }
.tb::before {
  content: ''; position: absolute; inset: 0 0 -18px; z-index: -1; pointer-events: none; opacity: 0; transition: opacity 0.25s var(--ease);
  background: color-mix(in srgb, var(--bg) 55%, transparent); backdrop-filter: blur(16px) saturate(1.6); -webkit-backdrop-filter: blur(16px) saturate(1.6);
  mask-image: linear-gradient(to bottom, #000 55%, transparent); -webkit-mask-image: linear-gradient(to bottom, #000 55%, transparent);
}
.tb.scrolled::before { opacity: 1; }
.lead { display: flex; align-items: center; gap: 12px; min-width: 0; }
.center { display: flex; justify-content: center; min-width: 0; }
.trail { display: flex; align-items: center; justify-content: flex-end; gap: 10px; min-width: 0; }
.items { display: flex; align-items: center; gap: 8px; }
.items:empty { display: none; }
/* 前端的玻璃胶囊：两个按钮共用一块材质，中间一条细分隔 */
.group { display: inline-flex; align-items: center; min-height: 40px; padding: 0 2px; border-radius: var(--r-pill); flex-shrink: 0; }
.icon-btn {
  position: relative; display: grid; place-items: center; width: 38px; height: 36px; padding: 0; border: none; border-radius: var(--r-pill); background: transparent;
  color: var(--text-2); cursor: pointer; transition: transform 0.45s var(--spring), background 0.15s;
}
.icon-btn:active { transform: scale(0.9); transition-duration: 0.08s; }
@media (hover: hover) { .icon-btn:hover { background: var(--fill); } }
.icon-btn + .icon-btn::before { content: ''; position: absolute; left: -1px; top: 10px; bottom: 10px; width: 1px; background: var(--divider); }
.back { color: var(--tint); }
.title { font-weight: 600; font-size: var(--fs-headline); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; opacity: 0; transform: translateY(6px); filter: blur(4px); transition: opacity 0.25s var(--ease), transform 0.4s var(--spring), filter 0.25s var(--ease); }
.title.on { opacity: 1; transform: none; filter: none; }
.back-enter-active { transition: opacity 0.25s var(--ease), transform 0.45s var(--spring), width 0.35s var(--sheet); }
.back-leave-active { transition: opacity 0.12s var(--ease), width 0.25s var(--sheet); }
.back-enter-from { opacity: 0; transform: translateX(-8px) scale(0.85); width: 0; }
.back-leave-to { opacity: 0; width: 0; }
@media (pointer: coarse) { .group { min-height: 44px; } .icon-btn { width: 44px; height: 42px; } }
@media print { .tb { display: none; } }
</style>
