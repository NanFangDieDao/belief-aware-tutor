<script setup lang="ts">
// 边栏（DOC-07 2.2 第 5 节）：浮在内容之上的玻璃面板；顶部是当前课程与身份，下面最多两组导航。
// 不重复放标志（branding.md：不要在应用各处显示标志），标志只在登录页出现。
// 大面积的玻璃更不透明（color.md › Liquid Glass color），选中高亮与行的圆角 = 面板圆角 24 − 内边距 10，保持同心。
// 选中项的底色是一块独立的高亮，切换页面时带回弹地滑到新位置。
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
    <div ref="panel" class="sb-panel glass">
      <span v-if="hl" class="hl" :class="{ ready }" :style="{ transform: `translateY(${hl.y}px)`, height: `${hl.h}px` }" aria-hidden="true" />
      <RouterLink :to="home" class="who" @click="go">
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
.sb { position: sticky; top: 0; height: 100vh; width: 264px; padding: 10px 0 10px 10px; flex-shrink: 0; z-index: 30; }
.sb-panel { position: relative; height: 100%; overflow-y: auto; padding: 14px 10px; border-radius: 24px; background: var(--glass-strong); }
.hl { position: absolute; left: 10px; right: 10px; top: 0; border-radius: 14px; background: color-mix(in srgb, var(--tint) 15%, transparent); pointer-events: none; }
.hl.ready { transition: transform 0.5s var(--spring), height 0.3s var(--ease-out); }
.who { position: relative; display: flex; align-items: center; gap: 10px; padding: 6px 10px 16px; color: var(--text); text-decoration: none !important; border-radius: 14px; }
.ctx { display: grid; line-height: 1.3; min-width: 0; }
.course { font-size: var(--fs-card-title); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.role { font-size: var(--fs-footnote); color: var(--text-muted); }
.switch { display: block; position: relative; padding: 0 10px 14px; margin-top: -8px; }
.switch .select { width: 100%; }
.group + .group { margin-top: 16px; }
.g-title { font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); padding: 0 10px 4px; }
.item {
  position: relative; display: flex; align-items: center; gap: 10px; min-height: 36px; padding: 0 10px; border-radius: 14px;
  color: var(--text); font-size: var(--fs-callout); text-decoration: none !important; transition: background 0.15s, transform 0.4s var(--spring);
}
.item .ico { color: var(--tint); transition: transform 0.4s var(--spring); }
.item:not(.on):hover { background: var(--fill); }
.item:active { transform: scale(0.97); transition-duration: 0.08s; }
.item.on { font-weight: 600; }
.item.on .ico { transform: scale(1.08); }
@media (pointer: coarse) { .item { min-height: 44px; } }
@media (max-width: 900px) {
  .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; }
}
</style>
