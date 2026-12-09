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
  // 教师端五页（DOC-04 6.1、DOC-07 3.0 第 5.4 节，增量 4）：学情、讲义与知识、学生、对话记录、设置
  { path: '/teach', component: () => import('@/views/teach/InsightsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/students', component: () => import('@/views/teach/StudentsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/students/:uid', component: () => import('@/views/teach/StudentPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/students', label: '学生' } } },
  { path: '/teach/conversations', component: () => import('@/views/teach/ConversationsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/conversations/:cid', component: () => import('@/views/teach/ConversationPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/conversations', label: '对话记录' } } },
  // 1.x 教学页面地址重定向到新位置
  { path: '/teach/events', redirect: { path: '/teach/conversations', query: { rewritten: '1' } } },
  { path: '/teach/sessions', redirect: '/teach/conversations' },
  { path: '/teach/session/:sid', redirect: (to) => `/teach/conversations/${to.params.sid}` },
  { path: '/teach/student/:uid', redirect: (to) => `/teach/students/${to.params.uid}` },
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
  if (to.path === '/login' && auth.me && !auth.leaving) return HOME[auth.me.user.role]
  if (to.meta.public) return true
  if (!auth.me) return { path: '/login', query: { next: to.fullPath } }
  const roles = to.meta.roles as string[] | undefined
  if (roles && !roles.includes(auth.me.user.role)) return HOME[auth.me.user.role]
  return true
})
