<script setup lang="ts">
// 工具栏（DOC-07 2.1 第 5 节）：吸顶的功能层。前端：边栏开关、返回；中部：大标题滚出后显示的行内标题；末端：账号菜单。
// 按钮放在浮起的玻璃胶囊里；工具栏本身不用实色背景，而是“滚动边缘效果”：内容滚到下面时才出现模糊与渐隐。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AccountMenu from './AccountMenu.vue'
import Icon from './Icon.vue'
import LogoMark from './LogoMark.vue'
import { inlineTitle, showInlineTitle, sidebarOpen, toggleSidebar } from '@/composables/useShell'
import { isActive, NAV } from '@/nav'
import { HOME, useAuth } from '@/stores/auth'

defineProps<{ withSidebar: boolean }>()
const auth = useAuth()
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
      <button v-if="withSidebar" class="cap glass icon-btn" type="button" :aria-label="sidebarOpen ? '隐藏边栏' : '显示边栏'" :aria-expanded="sidebarOpen" @click="toggleSidebar()">
        <Icon name="sidebar" :size="19" />
      </button>
      <RouterLink v-else :to="HOME[auth.role || ''] || '/'" class="cap glass brand"><LogoMark :size="26" /><span class="course">{{ auth.course?.name }}</span></RouterLink>
      <Transition name="back">
        <button v-if="back" :key="back.label" class="cap glass back" type="button" @click="goBack"><Icon name="chevron-left" :size="19" />{{ back.label }}</button>
      </Transition>
    </div>
    <div class="title" :class="{ on: showInlineTitle }" :aria-hidden="!showInlineTitle">{{ inlineTitle }}</div>
    <div class="trail"><AccountMenu /></div>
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
.lead { display: flex; align-items: center; gap: 8px; min-width: 0; }
.trail { display: flex; justify-content: flex-end; }
/* 玻璃胶囊：按下时收缩，松开带回弹 */
.cap {
  display: inline-flex; align-items: center; min-height: 40px; border-radius: var(--r-pill); color: var(--text); font: inherit; cursor: pointer;
  text-decoration: none !important; transition: transform 0.45s var(--spring), background 0.15s;
}
.cap:active { transform: scale(0.94); transition-duration: 0.08s; }
@media (hover: hover) { .cap:hover { background: var(--glass-strong); } }
.icon-btn { width: 40px; justify-content: center; padding: 0; color: var(--text-2); }
.back { gap: 0; padding: 0 14px 0 6px; color: var(--tint); font-size: var(--fs-body); font-weight: 500; white-space: nowrap; }
.brand { gap: 10px; padding: 0 14px 0 7px; min-width: 0; }
.course { font-weight: 600; font-size: var(--fs-headline); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.title { font-weight: 600; font-size: var(--fs-headline); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 46vw; opacity: 0; transform: translateY(6px); filter: blur(4px); transition: opacity 0.25s var(--ease), transform 0.4s var(--spring), filter 0.25s var(--ease); }
.title.on { opacity: 1; transform: none; filter: none; }
.back-enter-active { transition: opacity 0.25s var(--ease), transform 0.45s var(--spring); }
.back-leave-active { transition: opacity 0.12s var(--ease); position: absolute; }
.back-enter-from { opacity: 0; transform: translateX(-10px) scale(0.9); }
.back-leave-to { opacity: 0; }
@media (pointer: coarse) { .cap { min-height: 44px; } .icon-btn { width: 44px; } }
@media print { .tb { display: none; } }
</style>
