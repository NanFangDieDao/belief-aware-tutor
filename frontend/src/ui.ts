import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiError } from '@/api/client'

/** 出错提示不自动消失，由用户关闭（accessibility.md › Cognitive：少用限时消失的界面元素）。 */
// 提示条落在工具栏下方，不盖住工具栏里的分段标签和按钮（第 13 轮 R13-26a）
const TOAST_TOP = 72
export function toastError(e: unknown) {
  if (e instanceof ApiError && e.code === 'E_AUTH_REQUIRED') return   // 由登录失效的统一处理转到登录页（U6-01）
  ElMessage({ type: 'error', message: e instanceof ApiError ? e.message : '没有完成，请再试一次', grouping: true, offset: TOAST_TOP, duration: 0, showClose: true })
}
export function toastInfo(message: string) {
  ElMessage({ type: 'info', message, grouping: true, offset: TOAST_TOP, duration: 6000, showClose: true })
}
export function toastOk(message: string) {
  ElMessage({ type: 'success', message, grouping: true, offset: TOAST_TOP })
}
/** 确认框的按钮写出动作本身（alerts.md › Buttons：避免“确定”，用描述结果的动词）。 */
export function confirmAction(message: string, title = '请确认', ok = '确定', cancel = '取消', danger = false) {
  return ElMessageBox.confirm(message, title, {
    confirmButtonText: ok, cancelButtonText: cancel, type: 'warning',
    confirmButtonClass: danger ? 'is-danger' : '',            // 不能恢复的动作用朱红按钮
  })
    .then(() => true).catch(() => false)
}
/** 两个动作加关闭（关闭或按 Esc 表示都不做）：返回 'ok'、'alt' 或 null。 */
export function chooseAction(message: string, title: string, ok: string, alt: string) {
  return ElMessageBox.confirm(message, title, { confirmButtonText: ok, cancelButtonText: alt, distinguishCancelAndClose: true, type: 'warning' })
    .then(() => 'ok' as const).catch((a) => (a === 'cancel' ? 'alt' as const : null))
}
export const fmtTime = (ts?: string | null) => {
  if (!ts) return '—'
  const d = new Date(ts)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}
/** 按日说：今天、昨天、N 天前（一周内）、12月3日（今年）、2025年12月3日。 */
export const fmtDay = (ts?: string | null) => {
  if (!ts) return '—'
  const d = new Date(ts), now = new Date()
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const n = Math.round((day(now) - day(d)) / 86400e3)
  if (n <= 0) return '今天'
  if (n === 1) return '昨天'
  if (n < 7) return `${n} 天前`
  return d.getFullYear() === now.getFullYear() ? `${d.getMonth() + 1}月${d.getDate()}日` : `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
}
// 导师对一条讲义说法的表态（-1…1）用平实的话呈现
export const fmtStance = (x?: number | null) =>
  x === null || x === undefined ? '—' : x >= 1 ? '肯定' : x > 0 ? '倾向肯定' : x <= -1 ? '否定' : x < 0 ? '倾向否定' : '未表态'
