// 接口客户端的错误映射（DOC-04 6.2，DOC-05 1.4 错误格式）
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, setAuthLostHandler } from '@/api/client'

const fail = (p: Promise<unknown>) => p.then(() => { throw new Error('应当失败') }, (e: ApiError) => e)
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

afterEach(() => vi.unstubAllGlobals())

describe('api client', () => {
  it('带跨站请求头与查询参数，忽略空值', async () => {
    const f = vi.fn().mockResolvedValue(json(200, { ok: 1 }))
    vi.stubGlobal('fetch', f)
    expect(await api.get('/x', { a: 1, b: '', c: undefined, d: null, from: '2026-12-01' })).toEqual({ ok: 1 })
    const [u, init] = f.mock.calls[0]
    expect(u).toBe('/api/v1/x?a=1&from=2026-12-01')
    expect(init.headers['X-Requested-With']).toBe('fetch')
    expect(init.headers['Content-Type']).toBeUndefined()
  })

  it('把统一错误体映射为 ApiError，并在登录失效时回调', async () => {
    const lost = vi.fn()
    setAuthLostHandler(lost)
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(json(409, { error: { code: 'E_SESSION_BUSY', message: '上一轮还在处理', detail: { turn_id: 3 } } }))
      .mockResolvedValueOnce(json(401, { error: { code: 'E_AUTH_REQUIRED', message: 'x' } })))
    const e1 = await fail(api.post('/sessions/1/turns', { text: 'a' }))
    expect(e1).toBeInstanceOf(ApiError)
    expect([e1.status, e1.code, e1.message, e1.detail.turn_id]).toEqual([409, 'E_SESSION_BUSY', '上一轮还在处理', 3])
    const e2 = await fail(api.get('/me'))
    expect(e2.code).toBe('E_AUTH_REQUIRED')
    expect(e2.message).toBe('请重新登录')
    expect(lost).toHaveBeenCalledOnce()
  })

  it('网络中断与非 JSON 错误', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(new Response('bad gateway', { status: 502 }))
      .mockResolvedValueOnce(new Response('<html>', { status: 500 })))
    expect((await fail(api.get('/a'))).code).toBe('E_NETWORK')
    const e = await fail(api.get('/b'))                        // 网关返回网页：按状态码给一句话（R16-08）
    expect([e.status, e.code, e.message]).toEqual([502, 'E_UNAVAILABLE', '服务暂时不可用，稍后再试'])
    const e5 = await fail(api.get('/c'))
    expect([e5.status, e5.code, e5.message]).toEqual([500, 'E_INTERNAL', '出错了，可以重试'])
  })
})
