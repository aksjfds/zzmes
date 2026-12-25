import 'element-plus/dist/index.css'

import { createApp } from 'vue'
import { ElMessage } from 'element-plus'
import { createPinia } from 'pinia'

import App from './App.vue'
import { setupPermission } from './permission'
import router from './router'
import { useAuthStore } from './stores/auth'
import { erpMotionStyles } from '../shared/motion/tokens'
import '../shared/motion/motion.css'
import '../shared/layout/workspaceTabs.css'

for (const [property, value] of Object.entries(erpMotionStyles)) {
  document.documentElement.style.setProperty(property, value)
}

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)
setupPermission(app)

const authStore = useAuthStore(pinia)
window.addEventListener('zzmes:unauthorized', () => {
  const expired = authStore.isLoggedIn && !authStore.endingSession
  authStore.clearSession()
  if (router.currentRoute.value.path !== '/login') {
    if (expired) ElMessage.warning({ message: '登录已失效，请重新登录', grouping: true })
    router.replace('/login')
  }
})
window.addEventListener('zzmes:forbidden', (event) => {
  const detail = event instanceof CustomEvent ? event.detail : undefined
  const message = typeof detail === 'string' ? detail : detail?.message
  ElMessage.error({ message: typeof message === 'string' ? message : '无权执行此操作', grouping: true })
})

app.mount('#app')
