<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import LogoMark from './LogoMark.vue'
import { HOME, useAuth } from '@/stores/auth'

const auth = useAuth()
const router = useRouter()
const ROLE: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }
const NAV: Record<string, { to: string; label: string }[]> = {
  student: [{ to: '/learn', label: '学习' }],
  teacher: [
    { to: '/teach', label: '看板' }, { to: '/teach/events', label: '干预记录' },
    { to: '/teach/sessions', label: '会话' }, { to: '/teach/kb', label: '知识库' },
  ],
  admin: [
    { to: '/admin/models', label: '模型' }, { to: '/admin/course', label: '课程配置' }, { to: '/teach', label: '看板' },
    { to: '/admin/kb', label: '知识库' }, { to: '/admin/invites', label: '账号' }, { to: '/admin/export', label: '导出' },
  ],
}
const items = computed(() => NAV[auth.role || ''] || [])
const home = computed(() => HOME[auth.role || ''] || '/login')
const isActive = (to: string) => {
  const p = router.currentRoute.value.path
  return to === '/teach' ? p === '/teach' : p === to || p.startsWith(to + '/')
}
async function logout() {
  await auth.logout()
  router.push('/login')
}
</script>

<template>
  <header class="hdr">
    <div class="left">
      <RouterLink :to="home" class="mark"><LogoMark /></RouterLink>
      <span v-if="auth.course" class="pill ctx">
        <span class="pulse-dot" aria-hidden="true" />
        {{ auth.course.name }}<span class="sep">·</span>{{ ROLE[auth.role || ''] }}
      </span>
    </div>
    <nav class="nav" aria-label="主导航">
      <RouterLink v-for="n in items" :key="n.to" :to="n.to" class="pill nav-item" :class="{ on: isActive(n.to) }"
                  :aria-current="isActive(n.to) ? 'page' : undefined">{{ n.label }}</RouterLink>
      <button class="pill nav-item who" type="button" :title="'退出 ' + (auth.me?.user.login_name || '')" @click="logout">
        <span class="avatar num">{{ (auth.me?.user.login_name || '?').slice(0, 1) }}</span>
        <span class="num">{{ auth.me?.user.login_name }}</span>
        <span class="muted">退出</span>
      </button>
    </nav>
  </header>
</template>

<style scoped>
.hdr {
  position: sticky; top: 0; z-index: 20; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding: 14px var(--gutter); background: linear-gradient(180deg, rgba(10, 15, 30, 0.86), rgba(10, 15, 30, 0.55));
  backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); border-bottom: 1px solid var(--divider);
}
.left { display: flex; align-items: center; gap: 14px; }
.mark { display: inline-flex; border-radius: 10px; }
.pill {
  display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 16px; border-radius: var(--r-pill);
  border: 1px solid var(--border); background: var(--surface); color: var(--text-2); font-size: 14px; font: inherit; font-size: 14px;
}
.ctx { color: var(--text); }
.sep { color: var(--text-dim); margin: 0 2px; }
.nav { display: flex; gap: 8px; flex-wrap: wrap; }
.nav-item { cursor: pointer; text-decoration: none !important; transition: background 0.2s, color 0.2s, border-color 0.2s; min-height: 40px; }
.nav-item:hover { color: var(--text); border-color: var(--border-strong); }
.nav-item.on { background: #e8ebf4; color: #0a0f1e; border-color: transparent; font-weight: 600; }
.who { padding-left: 6px; }
.avatar { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: var(--accent-grad); color: var(--on-accent); font-weight: 700; font-size: 13px; }
</style>
