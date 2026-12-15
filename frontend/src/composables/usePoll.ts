// 进度轮询（第 11 轮 U11-02d）：服务重启、网络抖动时不弹“出错了”。
// 网络错误和 5xx 静默重试，间隔从 every 起翻倍、最多 10 秒；连续失败满 30 秒才提示一次“连接断了，正在重连”，
// 接上后自动消失、按原来的间隔继续。其他错误（如 4xx）照常提示并停止轮询。
import { getCurrentInstance, onBeforeUnmount, ref } from 'vue'
import { ApiError } from '@/api/client'
import { toastError } from '@/ui'

export const OFFLINE_NOTICE_MS = 30000
const MAX_DELAY = 10000

export function transient(e: unknown) {
  return e instanceof ApiError && (e.status === 0 || e.status >= 500)
}

/** step 返回 true 表示还要接着轮询。start() 立即执行一次；stop() 停止。offline 为 true 时页面显示“连接断了，正在重连”。 */
export function usePoll(step: () => Promise<boolean>, every = 1200) {
  const offline = ref(false)
  let timer: ReturnType<typeof setTimeout> | undefined
  let failSince = 0
  let delay = every
  let gen = 0

  async function tick(g: number) {
    let again = false
    try {
      again = await step()
      failSince = 0
      delay = every
      offline.value = false
    } catch (e) {
      if (!transient(e)) {
        toastError(e)
        return
      }
      failSince = failSince || Date.now()
      delay = Math.min(MAX_DELAY, delay * 2)
      if (Date.now() - failSince >= OFFLINE_NOTICE_MS) offline.value = true
      again = true
    }
    if (again && g === gen) timer = setTimeout(() => tick(g), delay)
  }
  function start() {
    stop()
    delay = every
    return tick(gen)
  }
  function stop() {
    gen++
    clearTimeout(timer)
  }
  if (getCurrentInstance()) onBeforeUnmount(stop)
  return { start, stop, offline }
}
