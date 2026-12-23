// 路由与守卫（DOC-04 6.1）：按 /me 返回的角色进入各端；未登录跳转 /login
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { HOME, useAuth } from '@/stores/auth'

const NotFound = () => import('@/views/NotFound.vue')
const courseHome = (rest: string) => {
  const id = useAuth().course?.id
  return id ? `/teach/courses/${id}${rest}` : '/teach/courses'
}

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/login' },
  { path: '/login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
  // 学生端（DOC-04 6.1，变更 C-017）：对话页与学习进度；1.x 的单元列表与会话页地址重定向到对话
  { path: '/learn', component: () => import('@/views/learn/ChatPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/c/:cid', component: () => import('@/views/learn/ChatPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/progress', component: () => import('@/views/learn/ProgressPage.vue'), meta: { roles: ['student'] } },
  { path: '/learn/session/:sid', redirect: (to) => `/learn/c/${to.params.sid}` },
  // 教师端（DOC-04 6.1，U11-03）：学情、对话记录、学生、课程、设置
  { path: '/teach', component: () => import('@/views/teach/InsightsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/students', component: () => import('@/views/teach/StudentsPage.vue'), meta: { roles: ['teacher'], course: { title: '学生', icon: 'people' } } },
  { path: '/teach/conversations', component: () => import('@/views/teach/ConversationsPage.vue'), meta: { roles: ['teacher'], course: { title: '对话记录', icon: 'bubble' } } },
  { path: '/teach/conversations/:cid', component: () => import('@/views/teach/ConversationPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/conversations', label: '对话记录' } } },
  // 1.x 教学页面地址重定向到新位置
  { path: '/teach/events', redirect: { path: '/teach/conversations', query: { rewritten: '1' } } },
  { path: '/teach/sessions', redirect: '/teach/conversations' },
  { path: '/teach/session/:sid', redirect: (to) => `/teach/conversations/${to.params.sid}` },
  { path: '/teach/student/:uid', redirect: (to) => `/teach/students/${to.params.uid}` },
  // 课程（变更 C-021，U11-03）：课程卡片与课程详情；讲义挂在课程下
  { path: '/teach/courses', component: () => import('@/views/teach/courses/CoursesPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/courses/:cid', component: () => import('@/views/teach/courses/CourseDetailPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/courses', label: '课程' } } },
  { path: '/teach/courses/:cid/lectures/:lid', component: () => import('@/views/teach/lectures/LecturePage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/courses/:cid#lectures', label: '课程' } } },
  // 旧讲义地址：登录信息取到后（全局守卫）再按当前课程转过去
  { path: '/teach/lectures', component: NotFound, meta: { roles: ['teacher'] }, beforeEnter: () => courseHome('#lectures') },
  { path: '/teach/lectures/:lid', component: NotFound, meta: { roles: ['teacher'] }, beforeEnter: (to) => courseHome(`/lectures/${to.params.lid}`) },
  { path: '/teach/kb', redirect: '/teach/lectures' },
  // 学生：名单、班级、账号
  { path: '/teach/students/groups', component: () => import('@/views/teach/students/GroupsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/students/accounts', component: () => import('@/views/teach/students/AccountsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/students/:uid', component: () => import('@/views/teach/StudentPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/students', label: '学生' }, course: { title: '学生', icon: 'people' } } },
  // 设置：模型与体检、数据导出、教师账号
  { path: '/teach/settings', redirect: '/teach/settings/models' },
  { path: '/teach/settings/models', component: () => import('@/views/teach/settings/ModelsPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/settings/checkups/:kid', component: () => import('@/views/teach/settings/CheckupPage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/settings/models', label: '模型与体检' } } },
  { path: '/teach/settings/compare', component: () => import('@/views/teach/settings/ComparePage.vue'), meta: { roles: ['teacher'], back: { to: '/teach/settings/models', label: '模型与体检' } } },
  { path: '/teach/settings/teachers', component: () => import('@/views/teach/settings/TeachersPage.vue'), meta: { roles: ['teacher'] } },
  { path: '/teach/settings/export', component: () => import('@/views/teach/settings/ExportPage.vue'), meta: { roles: ['teacher'], course: { title: '数据导出', icon: 'download' } } },
  { path: '/teach/settings/people', redirect: '/teach/students/accounts' },
  // 1.x 管理端地址重定向到新位置
  { path: '/admin', redirect: '/teach/settings/models' },
  { path: '/admin/models', redirect: '/teach/settings/models' },
  { path: '/admin/checkup/:kid', redirect: (to) => `/teach/settings/checkups/${to.params.kid}` },
  { path: '/admin/compare', redirect: (to) => ({ path: '/teach/settings/compare', query: to.query }) },
  { path: '/admin/course', redirect: '/teach/lectures' },
  { path: '/admin/kb', redirect: '/teach/lectures' },
  { path: '/admin/invites', redirect: '/teach/students/accounts' },
  { path: '/admin/export', redirect: '/teach/settings/export' },
  { path: '/:pathMatch(.*)*', component: NotFound, meta: { public: true } },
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
  // 进入某门课程的详情或讲义：当前课程跟着切过去（U11-03）
  const cid = to.path.startsWith('/teach/courses/') ? Number(to.params.cid) : NaN
  if (cid && cid !== auth.course?.id && auth.me.courses.some((c) => c.id === cid)) auth.selectCourse(cid)
  return true
})

// 网页标题（R16-08）：按所在页面给出“页面 · 课程辅导”，与侧栏名称一致
const TITLES: [RegExp, string][] = [
  [/^\/login/, '登录'],
  [/^\/learn\/progress/, '学习进度'],
  [/^\/learn/, '对话'],
  [/^\/teach\/students\/groups/, '班级'],
  [/^\/teach\/students\/accounts/, '学生账号'],
  [/^\/teach\/students/, '学生'],
  [/^\/teach\/conversations/, '对话记录'],
  [/^\/teach\/courses\/\d+\/lectures/, '讲义'],
  [/^\/teach\/courses/, '课程'],
  [/^\/teach\/settings\/checkups/, '体检报告'],
  [/^\/teach\/settings\/compare/, '对比体检'],
  [/^\/teach\/settings\/models/, '模型与体检'],
  [/^\/teach\/settings\/teachers/, '教师账号'],
  [/^\/teach\/settings\/export/, '数据导出'],
  [/^\/teach$/, '学情'],
]
router.afterEach((to) => {
  const notFound = to.matched.some((r) => r.path === '/:pathMatch(.*)*')
  const hit = notFound ? '页面不存在' : TITLES.find(([re]) => re.test(to.path))?.[1]
  document.title = hit ? `${hit} · 课程辅导` : '课程辅导'
})
