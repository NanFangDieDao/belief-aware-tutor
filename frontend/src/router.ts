// 路由与守卫（DOC-04 6.1）：按 /me 返回的角色进入各端；未登录跳转 /login
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { HOME, useAuth } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/login' },
  { path: '/login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  // 学生端（DOC-04 6.1，变更 C-017）：对话页与学习进度；1.x 的单元列表与会话页地址重定向到对话
  { path: '/learn', component: () => import('@/views/learn/ChatPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/c/:cid', component: () => import('@/views/learn/ChatPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/progress', component: () => import('@/views/learn/ProgressPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/session/:sid', redirect: (to) => `/learn/c/${to.params.sid}` },
  { path: '/teach', component: () => import('@/views/teach/DashboardPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/events', component: () => import('@/views/teach/EventsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/sessions', component: () => import('@/views/teach/SessionsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/session/:sid', component: () => import('@/views/teach/ReplayPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/sessions', label: '会话与学生' } } },
  { path: '/teach/student/:uid', component: () => import('@/views/teach/StudentPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/sessions', label: '会话与学生' } } },
  { path: '/teach/lectures', component: () => import('@/views/teach/lectures/LecturesPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/lectures/:lid', component: () => import('@/views/teach/lectures/LecturePage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/lectures', label: '讲义与知识' } } },
  { path: '/teach/kb', redirect: '/teach/lectures' },
  // 设置（原管理端，变更 C-017）
  { path: '/teach/settings', component: () => import('@/views/teach/settings/CoursePage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/settings/models', component: () => import('@/views/teach/settings/ModelsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/settings/checkups/:kid', component: () => import('@/views/teach/settings/CheckupPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/settings/models', label: '模型与体检' } } },
  { path: '/teach/settings/compare', component: () => import('@/views/teach/settings/ComparePage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/settings/models', label: '模型与体检' } } },
  { path: '/teach/settings/people', component: () => import('@/views/teach/settings/PeoplePage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/settings/export', component: () => import('@/views/teach/settings/ExportPage.vue'), meta: { roles: ['teacher'] } },
  // 1.x 管理端地址重定向到新位置
  { path: '/admin', redirect: '/teach/settings/models' },
  { path: '/admin/models', redirect: '/teach/settings/models' },
  { path: '/admin/checkup/:kid', redirect: (to) => `/teach/settings/checkups/${to.params.kid}` },
  { path: '/admin/compare', redirect: (to) => ({ path: '/teach/settings/compare', query: to.query }) },
  { path: '/admin/course', redirect: '/teach/settings' },
  { path: '/admin/kb', redirect: '/teach/lectures' },
  { path: '/admin/invites', redirect: '/teach/settings/people' },
  { path: '/admin/export', redirect: '/teach/settings/export' },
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
