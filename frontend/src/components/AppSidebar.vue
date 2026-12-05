<script setup lang="ts">
// 边栏（DOC-07 4.0 第 5.1 节）：贴左的白色侧栏；顶部是课程与身份（前面一枚 AI 光晕小方块），下面是导航。
// 选中项的底色是一块独立的高亮（淡紫底 + 渐变指示条），切换页面时滑到新位置。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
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
// 切换课程后重新进入当前页面，让各页按新课程重新取数
function switchCourse(e: Event) {
  auth.selectCourse(Number((e.target as HTMLSelectElement).value))
  window.location.reload()
}

const panel = ref<HTMLElement>()
const hl = ref<{ y: number; h: number } | null>(null)
const ready = ref(false)
function place() {
  const el = panel.value?.querySelector<HTMLElement>('.item.on')
  hl.value = el ? { y: el.offsetTop, h: el.offsetHeight } : null
}
watch(() => route.path, () => nextTick(place))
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
        <span class="mark" aria-hidden="true"><Icon name="sparkle" :size="17" /></span>
        <span class="ctx">
          <span class="course">{{ auth.course?.name }}</span>
          <span class="role">{{ ROLE[auth.role || ''] }}</span>
        </span>
      </RouterLink>
      <label v-if="courses.length > 1" class="switch">
        <span class="sr-only">切换课程</span>
        <select class="select" :value="auth.course?.id" @change="switchCourse">
          <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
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
/* 白色侧栏贴左、右侧一条细描边（MASTER.md：轻外框）；选中项为淡紫底 + 紫色文字 + 左侧 3px 指示条 */
.sb { position: sticky; top: 0; height: 100vh; width: 248px; flex-shrink: 0; z-index: 30; background: var(--surface); border-right: 1px solid var(--border); }
.sb-panel { position: relative; height: 100%; overflow-y: auto; padding: 16px 12px; }
.hl { position: absolute; left: 12px; right: 12px; top: 0; border-radius: var(--r-input); background: var(--tint-soft); pointer-events: none; }
.hl::before { content: ''; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px; border-radius: 0 3px 3px 0; background: var(--brand-grad); }
.hl.ready { transition: transform 0.35s var(--spring), height 0.25s var(--ease-out); }
.who { position: relative; display: flex; align-items: center; gap: 10px; padding: 4px 8px 16px; margin-bottom: 8px; border-bottom: 1px solid var(--divider); color: var(--text); text-decoration: none !important; }
.mark { width: 32px; height: 32px; border-radius: 9px; flex-shrink: 0; display: grid; place-items: center; background: var(--brand-grad); color: #fff; box-shadow: 0 4px 12px -4px rgba(124, 58, 237, 0.5); }
.ctx { display: grid; line-height: 1.3; min-width: 0; }
.course { font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.role { font-size: var(--fs-caption); color: var(--text-muted); }
.switch { display: block; position: relative; padding: 0 0 12px; }
.switch .select { width: 100%; min-height: 34px; font-size: var(--fs-subhead); }
.group + .group { margin-top: 16px; }
.g-title { font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); padding: 0 12px 6px; letter-spacing: 0.02em; }
.item {
  position: relative; display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 0 12px; border-radius: var(--r-input);
  color: var(--text-2); font-size: var(--fs-callout); font-weight: 500; text-decoration: none !important; transition: background var(--dur-fast), color var(--dur-fast);
}
.item .ico { color: var(--text-muted); transition: color var(--dur-fast); }
.item:not(.on):hover { background: var(--surface-2); color: var(--text); }
.item.on { color: var(--tint); font-weight: 600; }
.item.on .ico { color: var(--tint); }
@media (pointer: coarse) { .item { min-height: 44px; } }
@media (max-width: 900px) {
  .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; box-shadow: var(--shadow-xl); }
}
</style>
