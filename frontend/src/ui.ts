import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiError } from '@/api/client'

export function toastError(e: unknown) {
  ElMessage({ type: 'error', message: e instanceof ApiError ? e.message : '操作失败，请重试。', grouping: true })
}
export function toastOk(message: string) {
  ElMessage({ type: 'success', message, grouping: true })
}
export function confirmAction(message: string, title = '请确认') {
  return ElMessageBox.confirm(message, title, { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' })
    .then(() => true).catch(() => false)
}
export const fmtTime = (ts?: string | null) => {
  if (!ts) return '—'
  const d = new Date(ts)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}
export const fmtStance = (x?: number | null) => (x === null || x === undefined ? '—' : x > 0 ? `+${x}` : `${x}`)
