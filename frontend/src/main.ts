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
  if (was) toastInfo('登录已失效，请重新登录')       // 真的过期（如账号被作废）才提示一次
})
app.mount('#app')
// 思源黑体与等宽字体的 400 多条字体声明另成一个样式表，页面先用系统字体画出来，再换上（R16-10，首屏少约 150 KB）
import('./styles/webfonts')
