// SSE 客户端（DOC-04 6.2）：封装原生 EventSource；断线后按 1、2、4…秒退避重连（最多 10 秒，服务重启后尽快接上，U11-01），
// 重连时浏览器带 Last-Event-ID，服务端只补发其后的事件；前端再按事件序号去重。服务端的序号重启后仍然递增。
// onDown / onUp：连接断开、重新接上（含收到事件）时回调，页面据此显示“连接断了，正在重连”（U11-02e）。
import { onBeforeUnmount, ref } from 'vue'

export interface StreamEvent<T = unknown> { id: number; type: string; data: T }
export interface StreamOptions {
  types: string[]
  terminal?: string[]
  onEvent: (e: StreamEvent) => void
  onGiveUp?: () => void
  onDown?: () => void
  onUp?: () => void
  EventSourceImpl?: typeof EventSource
  maxAttempts?: number
}

export function backoff(attempt: number) {
  return Math.min(10000, 1000 * 2 ** attempt)
}

export function openStream(url: string, opts: StreamOptions) {
  const ES = opts.EventSourceImpl || EventSource
  const terminal = new Set(opts.terminal || [])
  let lastId = 0
  let attempt = 0
  let es: EventSource | null = null
  let timer: ReturnType<typeof setTimeout> | null = null
  let closed = false
  let down = false
  const up = () => { if (down) { down = false; opts.onUp?.() } }

  const connect = () => {
    if (closed) return
    // 原生 EventSource 重连时自动带 Last-Event-ID；手动重建连接时用查询参数无法设置请求头，
    // 因此在 URL 上附 last_event_id，由服务端同等处理
    const u = lastId ? `${url}${url.includes('?') ? '&' : '?'}last_event_id=${lastId}` : url
    es = new ES(u, { withCredentials: true })
    es.onopen = up
    for (const t of opts.types) {
      es.addEventListener(t, (raw: Event) => {
        const m = raw as MessageEvent
        // 断线时浏览器自己也派发名为 error 的事件（不带 data），与服务端的 error 事件同名，交给 onerror 重连
        if (m.data === undefined) return
        const id = Number(m.lastEventId || 0)
        if (id && id <= lastId) return
        if (id) lastId = id
        attempt = 0
        up()
        let data: unknown = null
        try { data = JSON.parse(m.data) } catch { data = m.data }
        opts.onEvent({ id, type: t, data })
        if (terminal.has(t)) close()
      })
    }
    es.onerror = () => {
      if (closed) return
      es?.close()
      if (!down) { down = true; opts.onDown?.() }
      if (opts.maxAttempts !== undefined && attempt >= opts.maxAttempts) {
        opts.onGiveUp?.()
        return
      }
      timer = setTimeout(connect, backoff(attempt++))
    }
  }
  const close = () => {
    closed = true
    if (timer) clearTimeout(timer)
    es?.close()
  }
  connect()
  return { close, get lastId() { return lastId } }
}

/** 组件内使用：组件卸载时自动关闭。 */
export function useEventStream() {
  const handles: { close: () => void }[] = []
  const live = ref(false)
  const open = (url: string, opts: StreamOptions) => {
    live.value = true
    const h = openStream(url, { ...opts, onEvent: (e) => { opts.onEvent(e); if (opts.terminal?.includes(e.type)) live.value = false } })
    handles.push(h)
    return h
  }
  onBeforeUnmount(() => handles.forEach((h) => h.close()))
  return { open, live }
}
