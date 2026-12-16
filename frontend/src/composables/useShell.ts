// 应用外壳的状态（DOC-04 6.1）：边栏显示与否、工具栏里的行内标题
import { ref } from 'vue'

const KEY = 'bat.sidebar'
const read = () => { try { return localStorage.getItem(KEY) } catch { return null } }
export const compactQuery = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 900px)') : null
export const compact = ref(!!compactQuery?.matches)
/** 宽窗口下默认显示边栏并记住用户的选择；窄窗口下边栏作为浮层，默认收起。 */
export const sidebarOpen = ref(compact.value ? false : read() !== '0')
compactQuery?.addEventListener('change', (e) => { compact.value = e.matches; sidebarOpen.value = e.matches ? false : read() !== '0' })

export function toggleSidebar(v = !sidebarOpen.value) {
  sidebarOpen.value = v
  if (!compact.value) try { localStorage.setItem(KEY, v ? '1' : '0') } catch { /* 存储不可用时只在本页生效 */ }
}
/** 大标题滚出视口后，工具栏中间显示的行内标题。 */
export const inlineTitle = ref('')
export const showInlineTitle = ref(false)
/** 不用大标题的页面（学生对话页）直接把标题放在工具栏里，始终显示（DOC-07 3.0 第 5.1 节）。 */
export const pinnedTitle = ref('')
/** 总览页的墨带滚出视口后，工具栏变成一条细墨条（第 13 轮 U13-02）。 */
export const inkBar = ref(false)

/** 显示或隐藏边栏的快捷键（toolbars.md › Desktop：工具栏里的每一项也要能用命令触发）。苹果电脑上与系统一致用 ⌃⌘S。 */
export const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)
export const SIDEBAR_SHORTCUT = isMac ? '⌃⌘S' : 'Ctrl+Alt+S'
export function isSidebarShortcut(e: KeyboardEvent) {
  return e.key.toLowerCase() === 's' && e.ctrlKey && (isMac ? e.metaKey && !e.altKey : e.altKey && !e.metaKey)
}
