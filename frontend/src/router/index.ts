import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import AnimalDiseaseDashboard from '@/views/AnimalDiseaseDashboard.vue'
import VoucherRequisitionView from '@/views/VoucherRequisitionView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: AnimalDiseaseDashboard },
    { path: '/voucher-requisition', name: 'voucher-requisition', component: VoucherRequisitionView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
