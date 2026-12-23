// 接口客户端（DOC-04 6.2）：统一前缀、跨站请求头、错误码到提示文案的映射。
export const API = '/api/v1'

export interface ApiErrorBody { code: string; message: string; detail?: Record<string, unknown> }

const HINTS: Record<string, string> = {
  E_AUTH_REQUIRED: '请重新登录',
  E_NETWORK: '网络断了，检查后再试',
}

export class ApiError extends Error {
  code: string
  status: number
  detail: Record<string, unknown>
  constructor(status: number, body: ApiErrorBody) {
    super(HINTS[body.code] || body.message || '请求失败')
    this.code = body.code
    this.status = status
    this.detail = body.detail || {}
  }
}

type Query = Record<string, string | number | undefined | null>
let onAuthLost: (() => void) | null = null
export function setAuthLostHandler(fn: () => void) { onAuthLost = fn }

// 接口没有给出结构化错误时（网关超时、服务重启中、返回了网页）按状态码给一句话
function fallback(status: number): ApiErrorBody {
  if (status === 413) return { code: 'E_TOO_LARGE', message: '文件太大，换一个小一点的' }
  if (status === 404) return { code: 'E_NOT_FOUND', message: '找不到这项内容，可能已被删除' }
  if (status >= 502 && status <= 504) return { code: 'E_UNAVAILABLE', message: '服务暂时不可用，稍后再试' }
  return { code: 'E_INTERNAL', message: '出错了，可以重试' }
}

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
    const err = new ApiError(res.status, (data && typeof data === 'object' && data.error) || fallback(res.status))
    if (err.code === 'E_AUTH_REQUIRED' && onAuthLost) onAuthLost()
    throw err
  }
  return data as T
}

/** 上传文件（DOC-04 6.2）：fetch 不报告上传进度，这里用 XMLHttpRequest，onProgress 给出 0–1。 */
export function upload<T>(path: string, form: FormData, onProgress?: (p: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', API + path)
    xhr.withCredentials = true
    xhr.setRequestHeader('X-Requested-With', 'fetch')
    xhr.responseType = 'json'
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress?.(e.loaded / e.total) }
    xhr.onerror = () => reject(new ApiError(0, { code: 'E_NETWORK', message: HINTS.E_NETWORK }))
    xhr.onload = () => {
      const data = xhr.response
      if (xhr.status >= 200 && xhr.status < 300) return resolve(data as T)
      const err = new ApiError(xhr.status, (data && typeof data === 'object' && data.error) || fallback(xhr.status))
      if (err.code === 'E_AUTH_REQUIRED' && onAuthLost) onAuthLost()
      reject(err)
    }
    xhr.send(form)
  })
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>('GET', path, undefined, query),
  post: <T>(path: string, body: unknown = {}) => request<T>('POST', path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
  url,
}
