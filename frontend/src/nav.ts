// 导航（DOC-04 6.1、DOC-07 3.0 第 5 节）：教师用边栏，最多两级；学生只有一个区域，不设边栏。
// 2.0 起只有教师与学生（ADR-017）；原管理端的页面并入教师端“设置”。教师端五页在增量 4 完成，此前沿用 1.x 的教学页面。
export interface NavItem { to: string; label: string; icon: string; match: string[] }
export interface NavGroup { title?: string; items: NavItem[] }

export const NAV: Record<string, NavGroup[]> = {
  teacher: [
    {
      title: '教学',
      items: [
        { to: '/teach', label: '看板', icon: 'chart', match: ['/teach'] },
        { to: '/teach/events', label: '干预记录', icon: 'shield', match: ['/teach/events'] },
        { to: '/teach/sessions', label: '会话与学生', icon: 'bubble', match: ['/teach/sessions', '/teach/session/', '/teach/student/'] },
        { to: '/teach/lectures', label: '讲义与知识', icon: 'book', match: ['/teach/lectures', '/teach/lectures/'] },
      ],
    },
    {
      title: '设置',
      items: [
        { to: '/teach/settings', label: '课程设置', icon: 'sliders', match: ['/teach/settings'] },
        { to: '/teach/settings/models', label: '模型与体检', icon: 'cpu', match: ['/teach/settings/models', '/teach/settings/checkups/', '/teach/settings/compare'] },
        { to: '/teach/settings/people', label: '邀请与协作教师', icon: 'people', match: ['/teach/settings/people'] },
        { to: '/teach/settings/export', label: '导出', icon: 'export', match: ['/teach/settings/export'] },
      ],
    },
  ],
}
export const isActive = (item: NavItem, path: string) =>
  item.match.some((m) => (m.endsWith('/') ? path.startsWith(m) : path === m))
