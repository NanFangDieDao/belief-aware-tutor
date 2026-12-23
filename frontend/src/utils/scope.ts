// 开放范围的一句话说法（第 8 轮 N8-05；第 11 轮 U11-03 加“随课程”）：讲义列表、讲义页、课程详情共用。
import type { CourseScopeOut, LectureScope } from '@/api/types'

type Scope = LectureScope | CourseScopeOut
const follows = (s?: Scope | null): s is LectureScope => !!s && 'mode' in s && s.mode === 'course'

/** 学生看不到：自定范围一项都没选，或随课程而课程不开放 */
export const scopeEmpty = (s?: Scope | null) =>
  !s || (follows(s) ? !!s.course?.closed : !s.all && !s.groups.length && !s.users.length)
/** 新导入、还没选过开放范围（W10-02）：U11-03 起新讲义随课程，只剩旧数据里可能出现 */
export const scopeFresh = (s?: LectureScope | null) => !!s && s.mode === 'custom' && scopeEmpty(s) && !s.closed

export function scopeLabel(s?: Scope | null): string {
  if (follows(s)) return s.course ? `随课程（${s.course.label}）` : '随课程'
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
