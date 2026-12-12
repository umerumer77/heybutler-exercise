import { createApp, defineAsyncComponent } from 'vue'
import App from './App.vue'
import './style.css'

const isAssignmentGuide = /^\/docs\/?$/.test(location.pathname)
const page = isAssignmentGuide ? defineAsyncComponent(() => import('./components/AssignmentGuide.vue')) : App

createApp(page).mount('#app')
