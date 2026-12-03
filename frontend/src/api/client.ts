// 接口客户端（DOC-04 6.2）：统一前缀、跨站请求头、错误码到提示文案的映射。
export const API = '/api/v1'

export interface ApiErrorBody { code: string; message: string; detail?: Record<string, unknown> }

const HINTS: Record<string, string> = {
  E_AUTH_REQUIRED: '登录已过期，请重新登录。',
  E_NETWORK: '网络连接中断，请检查网络后重试。',
}

export class ApiError extends Error {
  code: string
  status: number
  detail: Record<string, unknown>
  constructor(status: number, body: ApiErrorBody) {
    super(HINTS[body.code] || body.message || '请求失败。')
    this.code = body.code
    this.status = status
    this.detail = body.detail || {}
  }
}

type Query = Record<string, string | number | undefined | null>
let onAuthLost: (() => void) | null = null
export function setAuthLostHandler(fn: () => void) { onAuthLost = fn }

function url(path: string, query?: Query) {
  const q = query ? Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== '') : []
  return API + path + (q.length ? '?' + new URLSearchParams(q.map(([k, v]) => [k, String(v)])).toString() : '')
}

export async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  let res: Response
  try {
    res = await fetch(url(path, query), {
      method,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'fetch', ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, { code: 'E_NETWORK', message: HINTS.E_NETWORK })
  }
  if (res.status === 204) return undefined as T
  const type = res.headers.get('content-type') || ''
  const data = type.includes('json') ? await res.json() : await res.text()
  if (!res.ok) {
    const err = new ApiError(res.status, (data && data.error) || { code: 'E_INTERNAL', message: '服务内部错误，可以重试。' })
    if (err.code === 'E_AUTH_REQUIRED' && onAuthLost) onAuthLost()
    throw err
  }
  return data as T
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>('GET', path, undefined, query),
  post: <T>(path: string, body: unknown = {}) => request<T>('POST', path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  url,
}
