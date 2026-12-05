// 导航（DOC-04 6.1、DOC-07 3.0 第 5 节）：教师用边栏，最多两级；学生只有一个区域，不设边栏。
// 2.0 起只有教师与学生（ADR-017）；教师端为五页：学情、讲义与知识、学生、对话记录、设置（原管理端各页并入设置的标签）。
export interface NavItem { to: string; label: string; icon: string; match: string[] }
export interface NavGroup { title?: string; items: NavItem[] }

export const NAV: Record<string, NavGroup[]> = {
  teacher: [
    {
      items: [
        { to: '/teach', label: '学情', icon: 'chart', match: ['/teach'] },
        { to: '/teach/lectures', label: '讲义与知识', icon: 'book', match: ['/teach/lectures', '/teach/lectures/'] },
        { to: '/teach/students', label: '学生', icon: 'people', match: ['/teach/students', '/teach/students/'] },
        { to: '/teach/conversations', label: '对话记录', icon: 'bubble', match: ['/teach/conversations', '/teach/conversations/'] },
        { to: '/teach/settings', label: '设置', icon: 'sliders', match: ['/teach/settings', '/teach/settings/'] },
      ],
    },
  ],
}
export const isActive = (item: NavItem, path: string) =>
  item.match.some((m) => (m.endsWith('/') ? path.startsWith(m) : path === m))
