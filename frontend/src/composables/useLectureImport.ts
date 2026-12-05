// 讲义导入进度（DOC-05 4.16）：跟随某个讲义版本的事件流，给出当前步骤、已完成数与总数。
// 事件：progress（解析阶段带 step=parse；之后为已完成的工作项数）、section（单个章节完成）、done、failed、cancelled。
import { reactive } from 'vue'
import { useEventStream } from './useEventStream'

export interface ImportState { done: number; total: number; step: string; status: string; lastTitle: string }

export function useLectureImport() {
  const { open, live } = useEventStream()
  const states = reactive<Record<number, ImportState>>({})

  function follow(vid: number, onEnd?: (type: string, data: unknown) => void) {
    const st: ImportState = states[vid] || (states[vid] = { done: 0, total: 0, step: '正在排队，马上开始', status: 'queued', lastTitle: '' })
    open(`/api/v1/lecture-versions/${vid}/stream`, {
      types: ['progress', 'section', 'paused', 'done', 'failed', 'cancelled'],
      terminal: ['done', 'failed', 'cancelled'],
      onEvent: (e) => {
        const d = (e.data || {}) as Record<string, unknown>
        if (e.type === 'progress') {
          if (d.step === 'parse') { st.status = 'parsing'; st.step = '正在读取讲义文件，识别标题、段落与代码'; return }
          st.status = 'building'
          st.done = Number(d.done || 0)
          st.total = Number(d.total || 0)
        } else if (e.type === 'section') {
          st.lastTitle = String(d.title || st.lastTitle || '')
        } else {
          st.status = { done: 'ready', failed: 'failed', cancelled: 'cancelled', paused: 'paused' }[e.type] || e.type
          onEnd?.(e.type, d)
          return
        }
        if (st.status === 'building') {
          st.step = st.total
            ? (st.done < st.total ? `正在整理并核对知识点${st.lastTitle ? `：${st.lastTitle.split(' › ').pop()}` : ''}` : '正在汇总质量摘要')
            : '正在切分章节'
        }
      },
    })
    return st
  }
  return { follow, states, live }
}
