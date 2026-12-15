// 第 11 轮 U11-01、U11-02d：讲义导入进度跟着事件实时变化；进度轮询遇到断线静默重试，满 30 秒才显示“连接断了，正在重连”。
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, effectScope, nextTick } from 'vue'
import { ApiError } from '@/api/client'
import { useLectureImport } from '@/composables/useLectureImport'
import { usePoll } from '@/composables/usePoll'

vi.mock('@/ui', () => ({ toastError: vi.fn() }))

type Listener = (e: Event) => void
class FakeES {
  static all: FakeES[] = []
  listeners: Record<string, Listener[]> = {}
  onerror: (() => void) | null = null
  onopen: (() => void) | null = null
  constructor(public url: string) { FakeES.all.push(this) }
  addEventListener(t: string, fn: Listener) { (this.listeners[t] ||= []).push(fn) }
  close() {}
  emit(type: string, id: number, data: unknown) {
    const ev = new MessageEvent(type, { data: JSON.stringify(data), lastEventId: String(id) })
    for (const fn of this.listeners[type] || []) fn(ev)
  }
  fail() { this.onerror?.() }
}

beforeEach(() => { FakeES.all = []; vi.useFakeTimers(); vi.stubGlobal('EventSource', FakeES) })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe('讲义导入进度（U11-01）', () => {
  it('停在页面上，进度、x/x、当前一节跟着事件变化', async () => {
    const scope = effectScope()
    await scope.run(async () => {
      const { follow, states } = useLectureImport()
      follow(7)
      const bar = computed(() => `${states[7].step} ${states[7].done}/${states[7].total}`)
      expect(bar.value).toBe('排队中 0/0')
      const es = FakeES.all[0]
      es.emit('progress', 1, { done: 0, total: 40 })
      await nextTick()
      expect(bar.value).toBe('整理知识点 0/40')
      es.emit('section', 2, { title: '第一章 › 变量' })
      es.emit('progress', 3, { done: 12, total: 40 })
      await nextTick()
      expect(bar.value).toBe('整理知识点：变量 12/40')
      es.fail()                                            // 断开 5 秒后才提示
      vi.advanceTimersByTime(4000)
      expect(states[7].offline).toBe(false)
      vi.advanceTimersByTime(1500)
      expect(states[7].offline).toBe(true)
      FakeES.all[FakeES.all.length - 1].emit('progress', 1797358050971, { done: 13, total: 40 })
      await nextTick()
      expect(states[7].offline).toBe(false)
      expect(bar.value).toBe('整理知识点：变量 13/40')
    })
    scope.stop()
  })
})

describe('进度轮询（U11-02d）', () => {
  it('断线时静默退避重试，满 30 秒才显示断线，接上后恢复', async () => {
    let n = 0
    const step = vi.fn(async () => {
      n++
      if (n >= 2 && n <= 7) throw new ApiError(0, { code: 'E_NETWORK', message: '网络断了' })
      return n < 9
    })
    const { toastError } = await import('@/ui')
    const p = usePoll(step, 1000)
    await p.start()
    expect(step).toHaveBeenCalledTimes(1)
    // 间隔 1、2、4、8、10、10 秒：第 2～7 次在 1、3、7、15、25、35 秒时失败
    await vi.advanceTimersByTimeAsync(30000)
    expect(step).toHaveBeenCalledTimes(6)
    expect(p.offline.value).toBe(false)                     // 失败才 24 秒
    await vi.advanceTimersByTimeAsync(6000)
    expect(toastError).not.toHaveBeenCalled()
    expect(p.offline.value).toBe(true)                      // 连续失败已满 30 秒
    await vi.advanceTimersByTimeAsync(10000)                 // 第 8 次成功
    expect(p.offline.value).toBe(false)
    await vi.advanceTimersByTimeAsync(1000)                 // 第 9 次成功并结束
    await vi.advanceTimersByTimeAsync(5000)
    expect(step).toHaveBeenCalledTimes(9)
  })

  it('其他错误照常提示并停止', async () => {
    const { toastError } = await import('@/ui')
    const step = vi.fn(async () => { throw new ApiError(404, { code: 'E_NOT_FOUND', message: '没找到' }) })
    const p = usePoll(step, 1000)
    await p.start()
    await vi.advanceTimersByTimeAsync(5000)
    expect(step).toHaveBeenCalledTimes(1)
    expect(toastError).toHaveBeenCalled()
  })
})
