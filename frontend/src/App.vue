<script setup lang="ts">
// 应用外壳（DOC-04 6.3、DOC-07 5.0 第 5.1 节）：整个应用是一块浮起的面板（四周露出一圈窗框），
// 教师为“导航边栏 + 工具栏 + 内容”；学生为“对话列表边栏 + 工具栏 + 内容”
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationNormalized } from 'vue-router'
import AppSidebar from '@/components/AppSidebar.vue'
import ChatSidebar from '@/components/ChatSidebar.vue'
import AppToolbar from '@/components/AppToolbar.vue'
import NoCourse from '@/components/teach/NoCourse.vue'
import OfflineBar from '@/components/OfflineBar.vue'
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
const noCourseProps = (r: RouteLocationNormalized) => r.meta.course as { title: string; icon?: string }
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && compact.value && sidebarOpen.value) toggleSidebar(false) }
</script>

<template>
  <OfflineBar />
  <RouterView v-if="bare" />
  <div v-else class="shell" :class="{ 'no-sidebar': !withSidebar || !sidebarOpen }" @keydown="onKey">
    <a class="skip" href="#main">跳到主要内容</a>
    <div class="frame" aria-hidden="true" />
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
            <!-- 换课程时就地重新进入当前页（U12-04，不再整页刷新）：key 带上课程号，页面按新课程重新取数 -->
            <!-- 跟着当前课程取数的页面，没有课程时换成空状态，页面不挂载（R16-16） -->
            <NoCourse v-if="r.meta.course && !auth.course" :key="`${r.path}@none`" v-bind="noCourseProps(r)" />
            <component :is="Component" v-else :key="`${r.path}@${auth.course?.id ?? ''}`" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<style>
#app { min-height: 100vh; }
.skip { position: absolute; left: 20px; top: -60px; z-index: 100; padding: 8px 14px; border-radius: var(--r-btn); background: var(--tint); color: var(--on-tint); font-weight: 600; }
.skip:focus { top: 20px; }
/* 外壳：四周留出窗框宽度，边栏与工具栏都贴着窗框内沿吸住；页面随窗口滚动 */
.shell { display: flex; min-height: 100vh; padding: var(--frame); }
.shell > .col, .shell > .sb { transition: transform 0.5s var(--sheet), filter 0.4s var(--ease); }
/* 窗框：固定在视口上的一圈瓷灰，内沿是 26px 圆角；滚过的内容被它遮住，像一扇窗。外沿投下一层墨色阴影，让面板浮起来 */
.frame {
  position: fixed; inset: var(--frame); z-index: 45; pointer-events: none; border-radius: var(--r-window);
  box-shadow: 0 0 0 1px rgba(17, 26, 46, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.7), 0 30px 70px -36px rgba(17, 26, 46, 0.45), 0 0 0 calc(var(--frame) + 40px) var(--outer);
}
@media (max-width: 900px) { .frame { display: none; } }
/* 弹出对话框或抽屉时，后面的页面后退一点（深度靠后退与模糊表达，不只是变暗） */
body.el-popup-parent--hidden .shell > .col { transform: scale(0.985); transform-origin: 50% 30vh; filter: saturate(0.9); }
body.el-popup-parent--hidden .shell > .sb { filter: saturate(0.9); }
.shell > .col { position: relative; flex: 1; min-width: 0; isolation: isolate; }
/* 墨光属于内容层：只在页面右上角一团，随内容一起滚走 */
.shell > .col::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 560px; z-index: -1; pointer-events: none; background: var(--wall); }
main:focus { outline: none; }
.scrim { position: fixed; inset: 0; z-index: 50; background: var(--scrim); backdrop-filter: blur(2px); -webkit-backdrop-filter: blur(2px); }
/* 边栏收起与展开（N8-02）：边栏向左滑出，内容区同步展开；展开时反过来。
   负外边距等于边栏自身宽度（--sb-w 由边栏设定），边栏与内容同一条曲线同时移动，不会先跳后动。
   选择器带上 .shell > 才能盖过上面外壳的 transition（否则外边距与透明度会瞬间切换） */
.shell > .sb.sb-enter-active { transition: margin-left 0.32s var(--sheet), transform 0.32s var(--sheet), opacity 0.22s var(--ease); }
.shell > .sb.sb-leave-active { transition: margin-left 0.26s var(--sheet), transform 0.26s var(--sheet), opacity 0.2s var(--ease) 0.04s; }
.shell > .sb.sb-enter-from, .shell > .sb.sb-leave-to { margin-left: calc(-1 * var(--sb-w, 268px)); transform: translateX(-16px); opacity: 0; }
.scrim-enter-active { transition: opacity 0.3s var(--ease); }
.scrim-leave-active { transition: opacity 0.22s var(--ease); }
.scrim-enter-from, .scrim-leave-to { opacity: 0; }
/* 窄窗口：边栏是浮层抽屉，整块从左侧滑入滑出，遮罩同时淡入淡出 */
@media (max-width: 900px) {
  .shell > .sb.sb-enter-active { transition: transform 0.34s var(--sheet); }
  .shell > .sb.sb-leave-active { transition: transform 0.26s var(--sheet); }
  .shell > .sb.sb-enter-from, .shell > .sb.sb-leave-to { margin-left: 0; transform: translateX(-104%); opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  body.el-popup-parent--hidden .shell > .col { transform: none; }
  .shell > .sb.sb-enter-active, .shell > .sb.sb-leave-active, .scrim-enter-active, .scrim-leave-active { transition: none; }
}
@media print { .sb, .scrim, .frame { display: none !important; } }
</style>
