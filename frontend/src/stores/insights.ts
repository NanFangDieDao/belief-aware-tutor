// 教师端筛选条件（DOC-04 6.2，变更 C-017 增量 4）：学情、学生与对话记录共用时间范围；对话记录另有学生、章节与“改写过”筛选；
// 班级（第 8 轮 N8-05）三页共用，讲义用于对话记录与薄弱章节
import { defineStore } from 'pinia'

const iso = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString().slice(0, 10)
export type Days = 7 | 30 | 90 | 0          // 0 为不限

export const useInsights = defineStore('insights', {
  state: () => ({ days: 7 as Days, student: null as number | null, section: null as number | null, rewritten: false,
    group: null as number | null, lecture: null as number | null }),
  getters: {
    /** 北京时间的日期范围；days 为 0 时不带参数（不限） */
    range: (s): Record<string, string> => {
      if (!s.days) return {}
      const to = new Date()
      return { from: iso(new Date(to.getTime() - (s.days - 1) * 86400e3)), to: iso(to) }
    },
  },
})
