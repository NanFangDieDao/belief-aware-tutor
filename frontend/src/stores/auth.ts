import { defineStore } from 'pinia'
import { api } from '@/api/client'
import type { Me } from '@/api/types'

export const HOME: Record<string, string> = { student: '/learn', teacher: '/teach' }
const KEY = 'bat.course'
const remembered = () => { try { return Number(localStorage.getItem(KEY)) || null } catch { return null } }

export const useAuth = defineStore('auth', {
  state: () => ({ me: null as Me | null, loaded: false, courseId: null as number | null, leaving: false }),
  getters: {
    role: (s) => s.me?.user.role ?? null,
    // 系统管理教师（最早建立的教师账号）：只有他能登记、修改、停用模型与测试连接（ADV-03）
    isAdmin: (s) => !!s.me?.user.is_admin,
    course: (s) => s.me?.courses.find((c) => c.id === s.courseId) ?? s.me?.courses[0] ?? null,
  },
  actions: {
    async load() {
      try {
        this.me = await api.get<Me | null>('/session')   // 没登录时是 null，不是 401（R16-16）
      } catch {
        this.me = null
      }
      this.loaded = true
      this.pickCourse()
      return this.me
    },
    /** 教师可能在多门课程中（ADR-017）：优先恢复上次选择的课程。 */
    pickCourse() {
      const ids = this.me?.courses.map((c) => c.id) ?? []
      const r = remembered()
      const live = this.me?.courses.find((c) => !c.archived && !c.ended)                // 默认不进归档、已结束的课程（U9-06、U11-03）
      const first = live?.id ?? this.me?.courses.find((c) => !c.archived)?.id ?? ids[0] ?? null
      this.courseId = r && ids.includes(r) ? r : first
    },
    selectCourse(id: number) {
      this.courseId = id
      try { localStorage.setItem(KEY, String(id)) } catch { /* 存储不可用时只在本页生效 */ }
    },
    async login(login_name: string, invite_code: string) {
      this.me = await api.post<Me>('/auth/login', { login_name, invite_code })
      this.loaded = true
      this.pickCourse()
      return this.me
    },
    /** 主动退出（U6-01）：先注销并离开当前页，再清空登录状态，免得还挂着的页面拿空课程号去取数、收到 401。 */
    async logout(leave: () => Promise<unknown>) {
      this.leaving = true
      try {
        try { await api.post('/auth/logout') } catch { /* 已经失效也照常退出 */ }
        await leave()
      } finally {
        this.me = null
        this.leaving = false
      }
    },
  },
})
