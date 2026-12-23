// 讲义导入进度（DOC-05 4.16）：跟随某个讲义版本的事件流，给出当前步骤、已完成数与总数。
// 事件：progress（解析阶段带 step=parse；之后为已完成的工作项数；status=queued 表示轮转放回队尾，U9-11）、section（单个章节完成）、done、failed、cancelled。
import { reactive } from 'vue'
import { useEventStream } from './useEventStream'

export interface ImportState { done: number; total: number; step: string; status: string; lastTitle: string; offline: boolean }

const OFFLINE_AFTER_MS = 5000             // 断开超过 5 秒才提示，短暂抖动不打扰（U11-02e）

export function useLectureImport() {
  const { open, live } = useEventStream()
  const states = reactive<Record<number, ImportState>>({})

  /** onSection：每整理完一节调用一次，页面据此刷新章节行与知识点数（W11-01）。 */
  function follow(vid: number, onEnd?: (type: string, data: unknown) => void, onSection?: () => void) {
    // 先放进 reactive 对象、再从中取出：取到的是代理，之后改它页面才会更新（U11-01：原写法返回原始对象，进度条不动）
    if (!states[vid]) states[vid] = { done: 0, total: 0, step: '排队中', status: 'queued', lastTitle: '', offline: false }
    const st = states[vid]
    let offTimer: ReturnType<typeof setTimeout> | undefined
    open(`/api/v1/lecture-versions/${vid}/stream`, {
      types: ['progress', 'section', 'paused', 'done', 'failed', 'cancelled'],
      terminal: ['done', 'failed', 'cancelled'],
      onDown: () => { clearTimeout(offTimer); offTimer = setTimeout(() => { st.offline = true }, OFFLINE_AFTER_MS) },
      onUp: () => { clearTimeout(offTimer); st.offline = false },
      onEvent: (e) => {
        const d = (e.data || {}) as Record<string, unknown>
        if (e.type === 'progress') {
          if (d.step === 'parse') { st.status = 'parsing'; st.step = '读取文件'; return }
          st.done = Number(d.done || 0)
          st.total = Number(d.total || 0)
          if (d.status === 'queued') { st.status = 'queued'; st.step = '排队中'; return }
          st.status = 'building'
        } else if (e.type === 'section') {
          st.lastTitle = String(d.title || st.lastTitle || '')
          onSection?.()
        } else {
          st.status = { done: 'ready', failed: 'failed', cancelled: 'cancelled', paused: 'paused' }[e.type] || e.type
          onEnd?.(e.type, d)
          return
        }
        if (st.status === 'building') {
          st.step = st.total
            ? (st.done < st.total ? (st.lastTitle ? `刚整理完：${st.lastTitle.split(' › ').pop()}` : '整理知识点') : '收尾')   // W11-02
            : '切分章节'
        }
      },
    })
    return st
  }
  return { follow, states, live }
}
