// 讲义开放范围的一句话说法（第 8 轮 N8-05）：讲义列表、讲义页、课程设置共用。
import type { LectureScope } from '@/api/types'

export const scopeEmpty = (s?: LectureScope | null) => !s || (!s.all && !s.groups.length && !s.users.length)
/** 新导入、还没选过开放范围（W10-02）：教师明确设为不开放的不算 */
export const scopeFresh = (s?: LectureScope | null) => scopeEmpty(s) && !s?.closed

export function scopeLabel(s?: LectureScope | null): string {
  if (!s || scopeEmpty(s)) return s?.closed ? '不开放' : '未开放'
  if (s.all) return '全体学生'
  const g = s.groups.map((x) => x.name)
  const parts = [g.length > 2 ? `${g.slice(0, 2).join('、')} 等 ${g.length} 个班` : g.join('、')]
  if (s.users.length) parts.push(s.users.length > 2 ? `${s.users.length} 名学生` : s.users.map((x) => x.login_name).join('、'))
  return parts.filter(Boolean).join(' · ')
}
