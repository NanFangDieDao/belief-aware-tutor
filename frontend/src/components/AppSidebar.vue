<script setup lang="ts">
// 边栏（DOC-07 2.0 第 5 节）：浮在内容之上的功能层；顶部是标志与当前课程，下面最多两组导航
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import LogoMark from './LogoMark.vue'
import { compact, toggleSidebar } from '@/composables/useShell'
import { isActive, NAV } from '@/nav'
import { HOME, useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const ROLE: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }
const groups = computed(() => NAV[auth.role || ''] || [])
const home = computed(() => HOME[auth.role || ''] || '/login')
function go() { if (compact.value) toggleSidebar(false) }
</script>

<template>
  <nav class="sb" aria-label="主导航">
    <div class="sb-panel">
      <RouterLink :to="home" class="who" @click="go">
        <LogoMark :size="30" />
        <span class="ctx">
          <span class="course">{{ auth.course?.name }}</span>
          <span class="role">{{ ROLE[auth.role || ''] }}</span>
        </span>
      </RouterLink>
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
.sb { position: sticky; top: 0; height: 100vh; width: 252px; padding: 8px 0 8px 8px; flex-shrink: 0; z-index: 30; }
.sb-panel {
  height: 100%; overflow-y: auto; padding: 14px 10px; border-radius: 18px;
  background: var(--surface); backdrop-filter: var(--surface-blur); -webkit-backdrop-filter: var(--surface-blur);
  border: 0.5px solid var(--surface-edge); box-shadow: var(--shadow-card);
}
.who { display: flex; align-items: center; gap: 10px; padding: 4px 8px 16px; color: var(--text); text-decoration: none !important; border-radius: 10px; }
.ctx { display: grid; line-height: 1.3; min-width: 0; }
.course { font-size: var(--fs-headline); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.role { font-size: var(--fs-footnote); color: var(--text-muted); }
.group + .group { margin-top: 14px; }
.g-title { font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); padding: 0 10px 4px; }
.item {
  display: flex; align-items: center; gap: 10px; min-height: 34px; padding: 0 10px; border-radius: 9px;
  color: var(--text); font-size: var(--fs-callout); text-decoration: none !important; transition: background 0.12s;
}
.item .ico { color: var(--tint); }
.item:hover { background: var(--fill); }
.item.on { background: color-mix(in srgb, var(--tint) 16%, transparent); font-weight: 600; }
@media (pointer: coarse) { .item { min-height: 44px; } }
@media (max-width: 900px) {
  .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; }
  .sb-panel { background: var(--surface-raised); box-shadow: var(--shadow-float); }
}
</style>
