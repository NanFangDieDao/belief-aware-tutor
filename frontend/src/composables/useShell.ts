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
