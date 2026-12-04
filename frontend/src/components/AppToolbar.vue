<script setup lang="ts">
// 工具栏（DOC-07 2.0 第 5 节）：吸顶的功能层。前端：边栏开关、返回；中部：大标题滚出后显示的行内标题；末端：账号菜单。
// 背景不用实色，而是“滚动边缘效果”：内容滚到下面时才出现模糊与渐隐。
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
      <button v-if="withSidebar" class="icon-btn" type="button" :aria-label="sidebarOpen ? '隐藏边栏' : '显示边栏'" :aria-expanded="sidebarOpen" @click="toggleSidebar()">
        <Icon name="sidebar" :size="20" />
      </button>
      <RouterLink v-else :to="HOME[auth.role || ''] || '/'" class="brand"><LogoMark :size="26" /><span class="course">{{ auth.course?.name }}</span></RouterLink>
      <button v-if="back" class="back" type="button" @click="goBack"><Icon name="chevron-left" :size="20" />{{ back.label }}</button>
    </div>
    <div class="title" :class="{ on: showInlineTitle }" :aria-hidden="!showInlineTitle">{{ inlineTitle }}</div>
    <div class="trail"><AccountMenu /></div>
  </header>
</template>

<style scoped>
.tb { position: sticky; top: 0; z-index: 40; display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 12px; min-height: 56px; padding: 8px calc(var(--gutter) - 8px); }
.tb::before {
  content: ''; position: absolute; inset: 0 0 -14px; z-index: -1; pointer-events: none; opacity: 0; transition: opacity 0.2s var(--ease);
  background: color-mix(in srgb, var(--bg) 70%, transparent); backdrop-filter: var(--surface-blur); -webkit-backdrop-filter: var(--surface-blur);
  mask-image: linear-gradient(to bottom, #000 70%, transparent); -webkit-mask-image: linear-gradient(to bottom, #000 70%, transparent);
}
.tb.scrolled::before { opacity: 1; }
.lead { display: flex; align-items: center; gap: 4px; min-width: 0; }
.trail { display: flex; justify-content: flex-end; }
.icon-btn { width: var(--ctl-h); height: var(--ctl-h); display: grid; place-items: center; border: none; border-radius: 50%; background: transparent; color: var(--text-muted); cursor: pointer; }
.icon-btn:hover { background: var(--fill); color: var(--text); }
.back { display: inline-flex; align-items: center; gap: 0; min-height: var(--ctl-h); padding: 0 12px 0 4px; border: none; border-radius: var(--r-pill); background: transparent; color: var(--tint); font: inherit; font-size: var(--fs-body); cursor: pointer; white-space: nowrap; }
.back:hover { background: var(--fill); }
.brand { display: inline-flex; align-items: center; gap: 10px; padding: 4px 8px 4px 4px; color: var(--text); text-decoration: none !important; border-radius: 10px; min-width: 0; }
.course { font-weight: 600; font-size: var(--fs-headline); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.title { font-weight: 600; font-size: var(--fs-headline); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 46vw; opacity: 0; transform: translateY(4px); transition: opacity 0.18s var(--ease), transform 0.18s var(--ease); }
.title.on { opacity: 1; transform: none; }
@media print { .tb { display: none; } }
</style>
