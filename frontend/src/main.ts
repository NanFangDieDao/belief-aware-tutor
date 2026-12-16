import '@fontsource/noto-sans-sc/400.css'
import '@fontsource/noto-sans-sc/500.css'
import '@fontsource/noto-sans-sc/600.css'
import '@fontsource/noto-sans-sc/700.css'
import '@fontsource/jetbrains-mono/400.css'
// 蓝黑墨水方案的字体（DOC-07 5.0 第 3 节）：苹果设备用系统的 SF 与苹方；其余系统用随包的 Manrope（西文与数字，含细字重的大数字）与思源黑体
import './styles/fonts.css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import './styles/tokens.css'
import './styles/element-theme.css'
import './styles/base.css'
import './styles/motion.css'

import { createPinia } from 'pinia'
import { createApp } from 'vue'
import App from './App.vue'
import { setAuthLostHandler } from './api/client'
import { router } from './router'
import { useAuth } from './stores/auth'
import { toastInfo } from './ui'

// 第 13 轮色彩方向比较：地址带 ?scheme=b 时切到方案 B（审查选定一套后删掉）
try {
  const q = new URLSearchParams(location.search).get('scheme')
  if (q) sessionStorage.setItem('bat.scheme', q)
  const s = sessionStorage.getItem('bat.scheme')
  if (s && s !== 'a') document.documentElement.dataset.scheme = s
} catch { /* 无痕窗口里拿不到会话存储时用默认方案 */ }

const app = createApp(App)
app.use(createPinia())
app.use(router)
setAuthLostHandler(() => {
  const auth = useAuth()
  if (auth.leaving) return                       // 主动退出途中的 401 不算过期（U6-01）
  const was = !!auth.me
  auth.me = null
  if (router.currentRoute.value.path === '/login') return
  router.push({ path: '/login', query: { next: router.currentRoute.value.fullPath } })
  if (was) toastInfo('请重新登录')                 // 真的过期（如账号被作废）才提示一次
})
app.mount('#app')
