// 导航（DOC-04 6.1、DOC-07 3.0 第 5 节）：教师用边栏，最多两级；学生只有一个区域，不设边栏。
// 2.0 起只有教师与学生（ADR-017）；教师端为五页：学情、对话记录、学生、课程、设置（U11-03：讲义、开放范围、导师设置归到课程）。
export interface NavItem { to: string; label: string; icon: string; match: string[] }
export interface NavGroup { title?: string; items: NavItem[] }

export const NAV: Record<string, NavGroup[]> = {
  teacher: [
    {
      items: [
        { to: '/teach', label: '学情', icon: 'chart', match: ['/teach'] },
        { to: '/teach/conversations', label: '对话记录', icon: 'bubble', match: ['/teach/conversations', '/teach/conversations/'] },
        { to: '/teach/students', label: '学生', icon: 'people', match: ['/teach/students', '/teach/students/'] },
        { to: '/teach/courses', label: '课程', icon: 'book', match: ['/teach/courses', '/teach/courses/'] },
        { to: '/teach/settings/models', label: '设置', icon: 'sliders', match: ['/teach/settings', '/teach/settings/'] },
      ],
    },
  ],
}
export const isActive = (item: NavItem, path: string) =>
  item.match.some((m) => (m.endsWith('/') ? path.startsWith(m) : path === m))
