<script setup lang="ts">
// 边栏（DOC-07 5.20 第 5.1 节）：面板左侧的一栏，与内容之间一道发丝线；顶部是墨滴标志、名称与身份，下面是导航。
// 第 12 轮 U12-04：教师端顶部固定写总称“课程辅导”（与登录页、浏览器标题一致），不随下面的课程切换变；学生端写当前课程名。
// 课程与设置两页不跟当前课程走，课程切换在这两页平滑收起，下面的导航跟着平滑上移（不跳）；切换课程就地重新取数，不整页刷新。
// 选中项的底色是一块独立的浮起纸片，切换页面时以弹簧滑到新位置（苹果侧栏的选中方式）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import LogoMark from './LogoMark.vue'
import { compact, toggleSidebar } from '@/composables/useShell'
import { isActive, NAV } from '@/nav'
import { HOME, useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const ROLE: Record<string, string> = { student: '学生', teacher: '教师' }
const groups = computed(() => NAV[auth.role || ''] || [])
const home = computed(() => HOME[auth.role || ''] || '/login')
function go() { if (compact.value) toggleSidebar(false) }
const courses = computed(() => auth.me?.courses ?? [])
// 归档的课程收在列表末尾的“已归档”里（U9-06）
const active = computed(() => courses.value.filter((c) => !c.archived))
const shelved = computed(() => courses.value.filter((c) => c.archived))
// 课程与设置两页管的是全部课程，不跟当前课程走，不显示切换（U11-03）
const global = computed(() => /^\/teach\/(courses|settings)(\/|$)/.test(route.path))
// 切换课程：外壳按课程号重新进入当前页面（App.vue 的 key），各页按新课程重新取数
function switchCourse(e: Event) {
  auth.selectCourse(Number((e.target as HTMLSelectElement).value))
}
const title = computed(() => (auth.role === 'teacher' ? '课程辅导' : auth.course?.name || '课程辅导'))
const showSwitch = computed(() => courses.value.length > 1)

const panel = ref<HTMLElement>()
const hl = ref<{ y: number; h: number } | null>(null)
const ready = ref(false)
function place() {
  const el = panel.value?.querySelector<HTMLElement>('.item.on')
  // 课程切换正在收起或展开时，按它收完后的高度算位置，高亮块直接滑到终点
  const wrap = panel.value?.querySelector<HTMLElement>('.cs-wrap')
  const dy = wrap ? wrap.offsetHeight - (wrap.classList.contains('shut') ? 0 : (wrap.firstElementChild as HTMLElement).scrollHeight) : 0
  hl.value = el ? { y: el.offsetTop - dy, h: el.offsetHeight } : null
}
watch(() => route.path, () => nextTick(place))
// 课程切换收起或展开时导航整体移动，高亮块跟着移
watch(global, () => nextTick(place))
let ro: ResizeObserver | undefined
onMounted(() => {
  place()
  requestAnimationFrame(() => { ready.value = true })
  if (panel.value && 'ResizeObserver' in window) { ro = new ResizeObserver(place); ro.observe(panel.value) }
})
onBeforeUnmount(() => ro?.disconnect())
</script>

<template>
  <nav class="sb" aria-label="主导航">
    <div ref="panel" class="sb-panel">
      <span v-if="hl" class="hl" :class="{ ready }" :style="{ transform: `translateY(${hl.y}px)`, height: `${hl.h}px` }" aria-hidden="true" />
      <RouterLink :to="home" class="who" @click="go">
        <LogoMark :size="30" label="" aria-hidden="true" class="mark" />
        <span class="ctx">
          <span class="course">{{ title }}</span>
          <span class="role">{{ ROLE[auth.role || ''] }}</span>
        </span>
      </RouterLink>
      <div v-if="showSwitch" class="cs-wrap" :class="{ shut: global }" :inert="global || undefined">
        <div class="cs-inner">
      <label class="course-switch">
        <span class="sr-only">切换课程</span>
        <select class="select" :value="auth.course?.id" :tabindex="global ? -1 : 0" @change="switchCourse">
          <option v-for="c in active" :key="c.id" :value="c.id">{{ c.name }}</option>
          <optgroup v-if="shelved.length" label="已归档">
            <option v-for="c in shelved" :key="c.id" :value="c.id">{{ c.name }} · 已归档</option>
          </optgroup>
        </select>
      </label>
        </div>
      </div>
      <div v-for="(g, gi) in groups" :key="gi" class="group">
        <div v-if="g.title" class="g-title">{{ g.title }}</div>
        <RouterLink v-for="n in g.items" :key="n.to" :to="n.to" class="item" :class="{ on: isActive(n, route.path) }"
                    :aria-current="isActive(n, route.path) ? 'page' : undefined" @click="go">
          <Icon :name="n.icon" :size="18" />
          <span>{{ n.label }}</span>
        </RouterLink>
      </div>
    </div>
  </nav>
</template>

<style scoped>
/* 侧栏属于面板本身：没有底色，右侧一道发丝线；选中项是一块浮起的近白纸片（带轻阴影），图标与文字变为墨蓝 */
.sb { --sb-w: 252px; position: sticky; top: var(--frame); height: calc(100vh - 2 * var(--frame)); width: var(--sb-w); flex-shrink: 0; z-index: 30; border-right: 1px solid var(--border); border-radius: var(--r-window) 0 0 var(--r-window); }
.sb-panel { position: relative; height: 100%; overflow-y: auto; padding: 22px 14px 16px; }
.hl { position: absolute; left: 14px; right: 14px; top: 0; border-radius: var(--r-input); background: var(--surface-raised); box-shadow: 0 0 0 1px var(--border), 0 4px 12px -6px rgba(17, 26, 46, 0.18); pointer-events: none; }
.hl.ready { transition: transform 0.55s var(--spring-soft), height 0.3s var(--ease-out); }
.who { position: relative; display: flex; align-items: center; gap: 11px; padding: 0 8px 20px; color: var(--text); text-decoration: none !important; }
.who:active .mark { transform: scale(0.92); }
.mark { transition: transform 0.45s var(--spring); }
.ctx { display: grid; line-height: 1.3; min-width: 0; }
.course { font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 800; letter-spacing: -0.01em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.role { font-size: var(--fs-caption); color: var(--text-muted); }
/* 类名不能叫 .switch：全局的 .switch 是开关控件（44×26 的胶囊），会把这里压成一小块（UX-01） */
.cs-wrap { display: grid; grid-template-rows: 1fr; transition: grid-template-rows 0.4s var(--sheet), opacity 0.25s var(--ease); }
.cs-inner { overflow: hidden; min-height: 0; }
.cs-wrap.shut { grid-template-rows: 0fr; opacity: 0; }
.course-switch { display: block; position: relative; padding: 0 0 14px; }
.course-switch .select { width: 100%; min-height: 34px; font-size: var(--fs-subhead); }
.group + .group { margin-top: 18px; }
.g-title { font-size: var(--fs-caption); font-weight: 700; color: var(--text-muted); padding: 0 12px 6px; }
.item {
  position: relative; display: flex; align-items: center; gap: 11px; min-height: 40px; padding: 0 12px; border-radius: var(--r-input);
  color: var(--text-2); font-size: var(--fs-callout); font-weight: 500; text-decoration: none !important;
  transition: background var(--dur-fast), color var(--dur-fast), transform 0.45s var(--spring);
}
.item .ico { color: var(--text-muted); transition: color var(--dur-fast), transform 0.45s var(--spring); }
.item:not(.on):hover { background: rgba(17, 26, 46, 0.045); color: var(--text); }
.item:active { transform: scale(0.97); transition-duration: 0.1s; }
.item.on { color: var(--ink-text); font-weight: 700; background: var(--ink-soft); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--ink) 10%, transparent); }
.item.on .ico { color: var(--ink); stroke-width: 2.4; }
@media (pointer: coarse) { .item { min-height: 44px; } }
@media (prefers-reduced-motion: reduce) { .cs-wrap { transition: none; } }
@media (max-width: 900px) {
  .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; background: var(--glass-strong); backdrop-filter: var(--glass-blur); -webkit-backdrop-filter: var(--glass-blur); border-radius: 0 var(--r-panel) var(--r-panel) 0; box-shadow: var(--shadow-xl); }
}
</style>
