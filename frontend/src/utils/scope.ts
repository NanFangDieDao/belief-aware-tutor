// 课程开放范围的一句话说法（第 8 轮 N8-05）。讲义不单独设开放范围（第 17 轮 U17-01）。
import type { CourseScopeOut } from '@/api/types'

type Scope = CourseScopeOut

/** 一项都没选：学生看不到这门课 */
export const scopeEmpty = (s?: Scope | null) => !s || (!s.all && !s.groups.length && !s.users.length)

export function scopeLabel(s?: Scope | null): string {
  if (!s || scopeEmpty(s)) return s?.closed ? '不开放' : '未开放'
  if (s.all) return '全体学生'
  // 列举一律用顿号；多于两项时只写数目（U12-07）
  const g = s.groups.map((x) => x.name)
  const parts = [g.length > 2 ? `${g.length} 个班级` : g.join('、')]
  if (s.users.length) parts.push(s.users.length > 2 ? `${s.users.length} 名学生` : s.users.map((x) => x.login_name).join('、'))
  return parts.filter(Boolean).join('、')
}

/** 开放范围 + 总人数：“3 个班级、3 名学生 · 共 6 人”；范围本身就是人数（“4 名学生”）或全体时不再重复（U12-07） */
export function withHeadcount(label: string, students?: number | null): string {
  if (students == null || label === '全体学生' || /^\d+ 名学生$/.test(label)) return label
  return `${label} · 共 ${students} 人`
}

/** “开放给” + 范围；范围以数字或账号开头时中间空一格（“开放给 2 个班级”“开放给一班”，W11-10） */
export const openTo = (label: string, lead = '开放给') => `${lead}${/^[\dA-Za-z]/.test(label) ? ' ' : ''}${label}`
