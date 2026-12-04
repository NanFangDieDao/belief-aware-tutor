// 导航（DOC-04 6.1、DOC-07 2.0 第 5 节）：教师与管理员用边栏，最多两级；学生只有一个区域，不设边栏
export interface NavItem { to: string; label: string; icon: string; match: string[] }
export interface NavGroup { title?: string; items: NavItem[] }

const TEACH: NavItem[] = [
  { to: '/teach', label: '看板', icon: 'chart', match: ['/teach'] },
  { to: '/teach/events', label: '干预记录', icon: 'shield', match: ['/teach/events'] },
  { to: '/teach/sessions', label: '会话与学生', icon: 'bubble', match: ['/teach/sessions', '/teach/session/', '/teach/student/'] },
]
export const NAV: Record<string, NavGroup[]> = {
  teacher: [{ items: [...TEACH, { to: '/teach/kb', label: '知识库', icon: 'book', match: ['/teach/kb'] }] }],
  admin: [
    { title: '教学', items: [...TEACH, { to: '/admin/kb', label: '知识库', icon: 'book', match: ['/admin/kb'] }] },
    {
      title: '管理',
      items: [
        { to: '/admin/models', label: '模型', icon: 'cpu', match: ['/admin/models', '/admin/checkup/', '/admin/compare'] },
        { to: '/admin/course', label: '课程配置', icon: 'sliders', match: ['/admin/course'] },
        { to: '/admin/invites', label: '账号', icon: 'people', match: ['/admin/invites'] },
        { to: '/admin/export', label: '导出', icon: 'export', match: ['/admin/export'] },
      ],
    },
  ],
}
export const isActive = (item: NavItem, path: string) =>
  item.match.some((m) => (m.endsWith('/') ? path.startsWith(m) : path === m))
