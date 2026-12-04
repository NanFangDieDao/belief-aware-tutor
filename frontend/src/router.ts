// 路由与守卫（DOC-04 6.1）：按 /me 返回的角色进入各端；未登录跳转 /login
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { HOME, useAuth } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/login' },
  { path: '/login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  { path: '/learn', component: () => import('@/views/learn/LearnHome.vue'), meta: { roles: ['student'] } },
  { path: '/learn/session/:sid', component: () => import('@/views/learn/SessionPage.vue'), meta: { roles: ['student'], wide: true, back: { to: '/learn', label: '学习' } } },
  { path: '/teach', component: () => import('@/views/teach/DashboardPage.vue'), meta: { roles: ['teacher', 'admin'] } },
  { path: '/teach/events', component: () => import('@/views/teach/EventsPage.vue'), meta: { roles: ['teacher', 'admin'] } },
  { path: '/teach/sessions', component: () => import('@/views/teach/SessionsPage.vue'), meta: { roles: ['teacher', 'admin'] } },
  { path: '/teach/session/:sid', component: () => import('@/views/teach/ReplayPage.vue'), meta: { roles: ['teacher', 'admin'], back: { to: '/teach/sessions', label: '会话与学生' } } },
  { path: '/teach/student/:uid', component: () => import('@/views/teach/StudentPage.vue'), meta: { roles: ['teacher', 'admin'], back: { to: '/teach/sessions', label: '会话与学生' } } },
  { path: '/teach/kb', component: () => import('@/views/admin/KbPage.vue'), meta: { roles: ['teacher', 'admin'] } },
  { path: '/admin', redirect: '/admin/models' },
  { path: '/admin/models', component: () => import('@/views/admin/ModelsPage.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/checkup/:kid', component: () => import('@/views/admin/CheckupPage.vue'), meta: { roles: ['admin'], back: { to: '/admin/models', label: '模型' } } },
  { path: '/admin/compare', component: () => import('@/views/admin/ComparePage.vue'), meta: { roles: ['admin'], back: { to: '/admin/models', label: '模型' } } },
  { path: '/admin/course', component: () => import('@/views/admin/CoursePage.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/kb', component: () => import('@/views/admin/KbPage.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/invites', component: () => import('@/views/admin/InvitesPage.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/export', component: () => import('@/views/admin/ExportPage.vue'), meta: { roles: ['admin'] } },
  { path: '/:pathMatch(.*)*', component: () => import('@/views/NotFound.vue'), meta: { public: true } },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  const auth = useAuth()
  if (!auth.loaded) await auth.load()
  if (to.path === '/login' && auth.me) return HOME[auth.me.user.role]
  if (to.meta.public) return true
  if (!auth.me) return { path: '/login', query: { next: to.fullPath } }
  const roles = to.meta.roles as string[] | undefined
  if (roles && !roles.includes(auth.me.user.role)) return HOME[auth.me.user.role]
  return true
})
