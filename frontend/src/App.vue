<script setup lang="ts">
// 应用外壳（DOC-04 6.3、DOC-07 4.0 第 5.1 节；教师端为数据密集布局 pages/teach.md）：教师为“导航边栏 + 工具栏 + 内容”；学生为“对话列表边栏 + 工具栏 + 内容”
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationNormalized } from 'vue-router'
import AppSidebar from '@/components/AppSidebar.vue'
import ChatSidebar from '@/components/ChatSidebar.vue'
import AppToolbar from '@/components/AppToolbar.vue'
import { compact, inlineTitle, isSidebarShortcut, showInlineTitle, sidebarOpen, toggleSidebar } from '@/composables/useShell'
import { NAV } from '@/nav'
import { useAuth } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
// 页面切换的方向（DOC-07 2.1 第 6 节）：有返回按钮的页面算下一层，进入时推入、返回时退回，同级之间淡入
const depth = (r: RouteLocationNormalized) => (r.meta.back ? 1 : 0)
const pageTransition = ref('fade')
const offNav = router.beforeEach((to, from) => {
  pageTransition.value = depth(to) > depth(from) ? 'push' : depth(to) < depth(from) ? 'pop' : 'fade'
})
onBeforeUnmount(offNav)
const bare = computed(() => route.path === '/login' || !route.matched.length || !auth.me)
const student = computed(() => auth.role === 'student')
const withSidebar = computed(() => student.value || !!NAV[auth.role || ''])

// 大标题滚出工具栏下沿后，在工具栏中显示同名的行内标题
function syncTitle() {
  const h = document.querySelector<HTMLElement>('#main h1')
  inlineTitle.value = h?.textContent?.trim() || ''
  showInlineTitle.value = !!h && h.getBoundingClientRect().bottom < 60
}
// 全局快捷键：显示或隐藏边栏
function onGlobalKey(e: KeyboardEvent) {
  if (!bare.value && withSidebar.value && isSidebarShortcut(e)) { e.preventDefault(); toggleSidebar() }
}
onMounted(() => { window.addEventListener('scroll', syncTitle, { passive: true }); window.addEventListener('keydown', onGlobalKey) })
onBeforeUnmount(() => { window.removeEventListener('scroll', syncTitle); window.removeEventListener('keydown', onGlobalKey) })
watch(() => route.fullPath, () => { showInlineTitle.value = false; setTimeout(syncTitle, 400) })
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && compact.value && sidebarOpen.value) toggleSidebar(false) }
</script>

<template>
  <RouterView v-if="bare" />
  <div v-else class="shell" :class="{ 'no-sidebar': !withSidebar || !sidebarOpen }" @keydown="onKey">
    <a class="skip" href="#main">跳到主要内容</a>
    <Transition name="sb">
      <ChatSidebar v-if="student && sidebarOpen" />
      <AppSidebar v-else-if="withSidebar && sidebarOpen" />
    </Transition>
    <Transition name="scrim">
      <div v-if="withSidebar && sidebarOpen && compact" class="scrim" aria-hidden="true" @click="toggleSidebar(false)" />
    </Transition>
    <div class="col">
      <AppToolbar :with-sidebar="withSidebar" />
      <main id="main" tabindex="-1" :class="{ dense: !student }">
        <RouterView v-slot="{ Component, route: r }">
          <Transition :name="pageTransition" mode="out-in">
            <component :is="Component" :key="r.path" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<style>
#app { min-height: 100vh; }
.skip { position: absolute; left: 8px; top: -60px; z-index: 100; padding: 8px 14px; border-radius: var(--r-btn); background: var(--tint); color: var(--on-tint); font-weight: 600; }
.skip:focus { top: 8px; }
.shell { display: flex; min-height: 100vh; }
.col { position: relative; flex: 1; min-width: 0; isolation: isolate; }
/* 环境光属于内容层：只在页面顶部一段，随内容一起滚走（branding.md：品牌色放进内容层，克制使用） */
.col::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 440px; z-index: -1; pointer-events: none; background: var(--wall); }
main:focus { outline: none; }
.scrim { position: fixed; inset: 0; z-index: 50; background: var(--scrim); }
.sb-enter-active { transition: opacity 0.25s var(--ease), transform 0.5s var(--sheet), margin 0.45s var(--sheet); }
.sb-leave-active { transition: opacity 0.2s var(--ease), transform 0.3s var(--sheet), margin 0.32s var(--sheet); }
.sb-enter-from, .sb-leave-to { opacity: 0; transform: translateX(-20px); margin-left: -264px; }
.scrim-enter-active, .scrim-leave-active { transition: opacity 0.2s; }
.scrim-enter-from, .scrim-leave-to { opacity: 0; }
@media (max-width: 900px) { .sb-enter-from, .sb-leave-to { margin-left: 0; transform: translateX(-100%); } }
@media print { .sb, .scrim { display: none !important; } }
</style>
