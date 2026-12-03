import { defineStore } from 'pinia'
import { api } from '@/api/client'
import type { Me } from '@/api/types'

export const HOME: Record<string, string> = { student: '/learn', teacher: '/teach', admin: '/admin/models' }

export const useAuth = defineStore('auth', {
  state: () => ({ me: null as Me | null, loaded: false, courseId: null as number | null }),
  getters: {
    role: (s) => s.me?.user.role ?? null,
    course: (s) => s.me?.courses.find((c) => c.id === s.courseId) ?? s.me?.courses[0] ?? null,
  },
  actions: {
    async load() {
      try {
        this.me = await api.get<Me>('/me')
      } catch {
        this.me = null
      }
      this.loaded = true
      this.courseId = this.me?.courses[0]?.id ?? null
      return this.me
    },
    async login(login_name: string, invite_code: string) {
      this.me = await api.post<Me>('/auth/login', { login_name, invite_code })
      this.loaded = true
      this.courseId = this.me.courses[0]?.id ?? null
      return this.me
    },
    async logout() {
      try { await api.post('/auth/logout') } finally { this.me = null }
    },
  },
})
