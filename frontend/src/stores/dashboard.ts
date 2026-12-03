// 教师端筛选条件（DOC-04 6.2）：在看板、干预记录之间共享
import { defineStore } from 'pinia'

const iso = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString().slice(0, 10)

export const useDashboard = defineStore('dashboard', {
  state: () => ({ days: 7 as 7 | 14 | 30, unit: '' as string, type: '' as string }),
  getters: {
    range: (s) => {
      const to = new Date()
      const from = new Date(to.getTime() - (s.days - 1) * 86400e3)
      return { from: iso(from), to: iso(to) }
    },
  },
})
