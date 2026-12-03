import '@fontsource/noto-sans-sc/400.css'
import '@fontsource/noto-sans-sc/500.css'
import '@fontsource/noto-sans-sc/700.css'
import '@fontsource/space-grotesk/500.css'
import '@fontsource/space-grotesk/700.css'
import '@fontsource/jetbrains-mono/400.css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import './styles/tokens.css'
import './styles/element-dark.css'
import './styles/base.css'
import './styles/motion.css'

import { createPinia } from 'pinia'
import { createApp } from 'vue'
import App from './App.vue'
import { setAuthLostHandler } from './api/client'
import { router } from './router'
import { useAuth } from './stores/auth'

document.documentElement.classList.add('dark')
const app = createApp(App)
app.use(createPinia())
app.use(router)
setAuthLostHandler(() => {
  const auth = useAuth()
  auth.me = null
  if (router.currentRoute.value.path !== '/login') router.push({ path: '/login', query: { next: router.currentRoute.value.fullPath } })
})
app.mount('#app')
