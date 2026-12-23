// TC-012：SSE 断线重连与去重（DOC-04 6.2）
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backoff, openStream } from '@/composables/useEventStream'

type Listener = (e: Event) => void
class FakeES {
  static all: FakeES[] = []
  url: string
  listeners: Record<string, Listener[]> = {}
  onerror: (() => void) | null = null
  closed = false
  constructor(url: string) { this.url = url; FakeES.all.push(this) }
  addEventListener(t: string, fn: Listener) { (this.listeners[t] ||= []).push(fn) }
  close() { this.closed = true }
  emit(type: string, id: number, data: unknown) {
    const ev = new MessageEvent(type, { data: JSON.stringify(data), lastEventId: String(id) })
    for (const fn of this.listeners[type] || []) fn(ev)
  }
  // 与浏览器一致：断线时先派发不带 data 的 error 事件，再调 onerror
  fail() { for (const fn of this.listeners.error || []) fn(new Event('error')); this.onerror?.() }
}

beforeEach(() => { FakeES.all = []; vi.useFakeTimers() })
afterEach(() => vi.useRealTimers())

describe('backoff', () => {
  it('1、2、4…秒，最多 10 秒（服务重启后尽快接上，U11-01）', () => {
    expect([0, 1, 2, 3, 4, 5, 6].map(backoff)).toEqual([1000, 2000, 4000, 8000, 10000, 10000, 10000])
  })
})

describe('断线与接上（U11-02e）', () => {
  it('断开时 onDown 一次，收到事件后 onUp 一次', () => {
    const log: string[] = []
    openStream('/api/v1/turns/1/stream', {
      types: ['stage'], onEvent: () => log.push('ev'), onDown: () => log.push('down'), onUp: () => log.push('up'),
      EventSourceImpl: FakeES as unknown as typeof EventSource,
    })
    FakeES.all[0].emit('stage', 5, {})
    FakeES.all[0].fail()
    vi.advanceTimersByTime(1000)
    FakeES.all[1].fail()
    vi.advanceTimersByTime(2000)
    FakeES.all[2].emit('stage', 1797358050971, {})          // 重启后的新序号比旧的大
    expect(log).toEqual(['ev', 'down', 'up', 'ev'])
  })
})

describe('openStream', () => {
  it('重连时带上最后一个事件序号，并丢弃重复事件', () => {
    const got: number[] = []
    const h = openStream('/api/v1/turns/1/stream', {
      types: ['stage', 'done'], terminal: ['done'],
      onEvent: (e) => got.push(e.id), EventSourceImpl: FakeES as unknown as typeof EventSource,
    })
    const a = FakeES.all[0]
    expect(a.url).toBe('/api/v1/turns/1/stream')
    a.emit('stage', 1, { stage: 'classify' })
    a.emit('stage', 2, { stage: 'draft' })
    a.fail()
    expect(a.closed).toBe(true)
    vi.advanceTimersByTime(999)
    expect(FakeES.all.length).toBe(1)
    vi.advanceTimersByTime(1)
    const b = FakeES.all[1]
    expect(b.url).toBe('/api/v1/turns/1/stream?last_event_id=2')
    b.emit('stage', 2, { stage: 'draft' })   // 服务端补发的重复事件
    b.emit('stage', 3, { stage: 'review' })
    b.emit('done', 4, {})
    expect(got).toEqual([1, 2, 3, 4])
    expect(b.closed).toBe(true)
    expect(h.lastId).toBe(4)
  })

  it('断线时浏览器派发的 error 不当作服务端的 error 事件，照常重连', () => {
    const got: string[] = []
    openStream('/api/v1/turns/1/stream', {
      types: ['stage', 'final', 'error'], terminal: ['final', 'error'],
      onEvent: (e) => got.push(e.type), EventSourceImpl: FakeES as unknown as typeof EventSource,
    })
    FakeES.all[0].emit('stage', 1, { stage: 'drafting' })
    FakeES.all[0].fail()
    vi.advanceTimersByTime(1000)
    expect(FakeES.all.length).toBe(2)
    FakeES.all[1].emit('error', 2, { code: 'E_MODEL', message: '模型没有响应' })
    expect(got).toEqual(['stage', 'error'])
    expect(FakeES.all[1].closed).toBe(true)
  })

  it('连续失败时退避加倍，超过上限后放弃', () => {
    const giveUp = vi.fn()
    openStream('/s?x=1', { types: ['progress'], onEvent: () => {}, onGiveUp: giveUp, maxAttempts: 2,
      EventSourceImpl: FakeES as unknown as typeof EventSource })
    FakeES.all[0].fail()
    vi.advanceTimersByTime(1000)
    expect(FakeES.all.length).toBe(2)
    FakeES.all[1].fail()
    vi.advanceTimersByTime(1999)
    expect(FakeES.all.length).toBe(2)
    vi.advanceTimersByTime(1)
    expect(FakeES.all.length).toBe(3)
    FakeES.all[2].fail()
    expect(giveUp).toHaveBeenCalledOnce()
  })

  it('收到事件后重置退避计数；主动关闭后不再重连', () => {
    const h = openStream('/s', { types: ['progress'], onEvent: () => {}, EventSourceImpl: FakeES as unknown as typeof EventSource })
    FakeES.all[0].fail()
    vi.advanceTimersByTime(1000)
    FakeES.all[1].emit('progress', 5, { done: 1 })
    FakeES.all[1].fail()
    vi.advanceTimersByTime(1000)
    expect(FakeES.all[2].url).toBe('/s?last_event_id=5')
    h.close()
    FakeES.all[2].fail()
    vi.advanceTimersByTime(60000)
    expect(FakeES.all.length).toBe(3)
  })
})
