<template>
  <section class="page dashboard">
    <header class="page-head">
      <div>
        <h2>防控业务链路仪表板</h2>
        <p class="page-desc">展示重大动物疫病防控系统中7条跨模块业务链路，反映各模块间的数据流转和联动状态。</p>
      </div>
    </header>
    <p v-if="state === 'error'" role="alert">仪表板数据暂时无法读取。<button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在读取跨模块数据链路…</p>
    <template v-if="state === 'ready'">
      <!-- 总览卡片 -->
      <div class="stat-row">
        <article v-for="card in summaryCards" :key="card.label" class="stat-card">
          <span class="stat-label">{{ card.label }}</span>
          <strong class="stat-value">{{ card.value }}</strong>
        </article>
      </div>

      <!-- 链路网格 -->
      <div class="chain-grid">
        <article
          v-for="chain in chains"
          :key="chain.id"
          class="chain-card"
          :class="{ 'chain-expanded': expandedChain === chain.id }"
          @click="toggleChain(chain.id)">
          <div class="chain-header">
            <div class="chain-name-row">
              <span class="chain-icon">{{ chainIcons[chain.id] || '🔗' }}</span>
              <div>
                <h3 class="chain-name">{{ chain.name }}</h3>
                <p class="chain-desc">{{ chainDesc[chain.id] || '' }}</p>
              </div>
            </div>
            <div class="chain-stats">
              <div class="chain-stat">
                <span class="cs-label">总记录</span>
                <strong class="cs-value">{{ chain.total_records }}</strong>
              </div>
              <div class="chain-stat">
                <span class="cs-label">待处理</span>
                <strong class="cs-value" :class="{ warn: chain.total_pending > 0 }">{{ chain.total_pending }}</strong>
              </div>
              <div class="chain-stat">
                <span class="cs-label">异常</span>
                <strong class="cs-value" :class="{ alert: chain.total_abnormal > 0 }">{{ chain.total_abnormal }}</strong>
              </div>
            </div>
            <span class="expand-icon">{{ expandedChain === chain.id ? '▾' : '▸' }}</span>
          </div>

          <!-- 展开后的模块流程 -->
          <div v-if="expandedChain === chain.id" class="chain-detail">
            <div class="chain-modules">
              <template v-for="(mod, idx) in chainDetail?.modules_data" :key="mod.module">
                <div class="module-node">
                  <div class="module-name">{{ moduleLabel(mod.module) }}</div>
                  <div class="module-metrics">
                    <span>共{{ mod.created }}条</span>
                    <span v-if="mod.pending" class="metric-warn">待处理{{ mod.pending }}</span>
                    <span v-if="mod.abnormal" class="metric-alert">异常{{ mod.abnormal }}</span>
                  </div>
                  <div class="status-bar">
                    <div
                      v-for="item in mod.by_status ? Object.entries(mod.by_status) : []"
                      :key="item[0]"
                      class="status-segment"
                      :style="{ flex: item[1] as number, background: statusColor(item[0]) }"
                      :title="`${item[0]}: ${item[1]}`">
                    </div>
                  </div>
                  <div class="status-tags">
                    <span
                      v-for="item in (mod.by_status ? Object.entries(mod.by_status).slice(0, 3) : [])"
                      :key="item[0]"
                      class="status-tag">
                      {{ item[0] }}:{{ item[1] }}
                    </span>
                    <span v-if="mod.by_status && Object.keys(mod.by_status).length > 3" class="status-tag">
                      +{{ Object.keys(mod.by_status).length - 3 }}项
                    </span>
                  </div>
                </div>
                <div v-if="idx < (chainDetail?.modules_data?.length || 0) - 1" class="flow-arrow">→</div>
              </template>
            </div>
            <!-- 模块明细表格 -->
            <div class="module-detail-tables">
              <div v-for="mod in chainDetail?.modules_data" :key="mod.module" class="module-table-section">
                <h4 class="module-table-title">{{ moduleLabel(mod.module) }} <span class="table-count">({{ mod.created }}条)</span></h4>
                <div class="table-scroll"><table class="data-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th v-for="fld in moduleFields(mod.module)" :key="fld">{{ fld }}</th>
                      <th>状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="row in mod.items" :key="String(row.id)">
                      <td>{{ row.id }}</td>
                      <td v-for="fld in moduleFields(mod.module)" :key="fld">{{ row[fld] ?? '—' }}</td>
                      <td>
                        <span :class="['badge', row.abnormal ? 'badge-alert' : row.pending ? 'badge-warn' : 'badge-ok']">
                          {{ row.status }}
                        </span>
                      </td>
                    </tr>
                  </tbody>
                </table></div>
              </div>
            </div>
          </div>
        </article>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { fetchJson } from '@/api/client'

interface ChainSummary {
  id: string
  name: string
  modules: string[]
  total_records: number
  total_pending: number
  total_abnormal: number
}

interface ModuleData {
  module: string
  created: number
  pending: number
  abnormal: number
  by_status: Record<string, number>
  items: Record<string, unknown>[]
}

interface ChainDetail {
  chain: string
  name: string
  desc: string
  modules: string[]
  summary: { total_records: number; total_pending: number; total_abnormal: number }
  modules_data: ModuleData[]
}

const chains = ref<ChainSummary[]>([])
const chainDetail = ref<ChainDetail | null>(null)
const expandedChain = ref<string | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')

const chainIcons: Record<string, string> = {
  immunity: '💉',
  outbreak: '⚠️',
  epidemiology: '🔬',
  quarantine: '🛡️',
  supply: '📦',
  compensation: '💰',
  management: '📋',
}

const chainDesc: Record<string, string> = {
  immunity: '养殖场登记 → 疫苗管理 → 免疫记录 → 抗体检测',
  outbreak: '疫情报告 → 疫区划定 → 扑杀处置 → 消毒灭源',
  epidemiology: '流行病学调查 → 疫情报告 → 风险评估',
  quarantine: '检疫监督 → 养殖场登记 → 疫情报告',
  supply: '应急物资 → 扑杀处置 → 消毒灭源',
  compensation: '扑杀处置 → 扑杀补偿 → 信息报送',
  management: '人员培训 + 实验室认证 + 跨境联防 + 年度总结',
}

const moduleLabels: Record<string, string> = {
  farm_register: '养殖场登记', vaccine_manage: '疫苗管理', immunity_record: '免疫记录',
  antibody_test: '抗体检测', outbreak_report: '疫情报告', cull_disposal: '扑杀处置',
  epidemic_zone: '疫区划定', quarantine_check: '检疫监督', disinfect_work: '消毒灭源',
  monitor_survey: '流行病学调查', emergency_supply: '应急物资', personnel_train: '人员培训',
  lab_accredit: '实验室认证', data_reporting: '信息报送', cross_border: '跨境联防',
  compensation_fund: '扑杀补偿', risk_assessment: '风险评估', annual_summary: '年度总结',
}

const moduleFieldsMap: Record<string, string[]> = {
  farm_register: ['场户编号', '场户名称', '所在区域', '养殖畜种', '存栏数量'],
  vaccine_manage: ['疫苗名称', '疫苗类型', '生产厂家', '批号', '接收数量'],
  immunity_record: ['关联场户', '畜种', '疫苗名称', '免疫数量', '防疫员'],
  antibody_test: ['关联场户', '样品编号', '检测病种', '检测方法', '判定结论'],
  outbreak_report: ['报告来源', '疑似病种', '发生场户', '发病数量', '死亡数量'],
  cull_disposal: ['关联疫情', '扑杀畜种', '扑杀数量', '处置方式', '负责人'],
  epidemic_zone: ['关联疫情', '疫点范围', '疫区范围', '封锁措施', '划定人'],
  quarantine_check: ['检疫对象', '检疫畜种', '检疫数量', '检疫结果', '检疫员'],
  disinfect_work: ['消毒对象', '消毒范围', '消毒药剂', '消毒方式', '操作人'],
  monitor_survey: ['调查病种', '调查区域', '采样数量', '阳性数量', '调查人'],
  emergency_supply: ['物资名称', '物资类型', '数量', '存放地点', '责任人'],
  personnel_train: ['培训主题', '培训对象', '培训讲师', '考核结果', '培训日期'],
  lab_accredit: ['实验室名称', '认证项目', '认证机构', '认证标准', '认证状态'],
  data_reporting: ['报送单位', '报送内容', '接收单位', '是否及时', '报送人'],
  cross_border: ['联防区域', '参与单位', '联防措施', '联合行动', '负责人'],
  compensation_fund: ['关联疫情', '补偿对象', '扑杀数量', '补偿标准', '补偿金额'],
  risk_assessment: ['评估对象', '评估病种', '风险因素', '风险等级', '评估人'],
  annual_summary: ['总结年份', '免疫密度', '疫情次数', '扑杀数量', '防控成效'],
}

function moduleLabel(key: string): string {
  return moduleLabels[key] || key
}

function moduleFields(key: string): string[] {
  return moduleFieldsMap[key] || []
}

const summaryCards = computed(() => {
  const totalChains = chains.value.length
  const totalRecords = chains.value.reduce((s, c) => s + c.total_records, 0)
  const totalPending = chains.value.reduce((s, c) => s + c.total_pending, 0)
  const totalAbnormal = chains.value.reduce((s, c) => s + c.total_abnormal, 0)
  return [
    { label: '业务链路', value: totalChains },
    { label: '链路记录总数', value: totalRecords },
    { label: '待处理总数', value: totalPending },
    { label: '异常总数', value: totalAbnormal },
  ]
})

function statusColor(status: string): string {
  const colors: Record<string, string> = {
    '正常运营': '#22c55e', '免疫合格': '#22c55e', '合格': '#22c55e',
    '合格放行': '#22c55e', '已完成': '#22c55e', '已消毒': '#22c55e',
    '已接收': '#22c55e', '已发布': '#22c55e', '已通过': '#22c55e',
    '已发放': '#22c55e', '已核算': '#22c55e', '已公示': '#22c55e',
    '已编制': '#22c55e', '已审核': '#22c55e', '已分发': '#22c55e',
    '联动中': '#3b82f6', '封锁中': '#3b82f6',
    '充足': '#22c55e', '已协调': '#22c55e',
    '已登记': '#3b82f6', '已免疫': '#3b82f6',
    '检测中': '#f59e0b', '核实中': '#f59e0b', '处置中': '#f59e0b',
    '调查中': '#f59e0b', '评估中': '#f59e0b', '培训中': '#f59e0b',
    '检疫中': '#f59e0b', '已划定': '#f59e0b',
    '待登记': '#94a3b8', '待接收': '#94a3b8', '待免疫': '#94a3b8',
    '待检测': '#94a3b8', '待检疫': '#94a3b8', '待消毒': '#94a3b8',
    '待处置': '#94a3b8', '待划定': '#94a3b8', '待调查': '#94a3b8',
    '待核算': '#94a3b8', '待评估': '#94a3b8', '待培训': '#94a3b8',
    '待认证': '#94a3b8', '待报送': '#94a3b8', '待协调': '#94a3b8',
    '需补免': '#ef4444', '不合格': '#ef4444', '不合格处理': '#ef4444',
    '需重复消毒': '#f59e0b', '编制中': '#94a3b8',
    '新接报': '#ef4444', '已确诊': '#ef4444',
    '不足': '#f59e0b', '已调配': '#3b82f6',
    '已认证': '#22c55e', '已申请': '#94a3b8',
    '已报送': '#3b82f6', '待执行': '#94a3b8',
  }
  return colors[status] || '#94a3b8'
}

async function toggleChain(chainId: string) {
  if (expandedChain.value === chainId) {
    expandedChain.value = null
    chainDetail.value = null
    return
  }
  expandedChain.value = chainId
  try {
    const detail = await fetchJson<ChainDetail>(`/api/cross-module/${chainId}`)
    chainDetail.value = detail
  } catch {
    chainDetail.value = null
  }
}

async function reload() {
  state.value = 'loading'
  try {
    const payload = await fetchJson<{ chains: ChainSummary[] }>('/api/cross-module/overview')
    chains.value = payload.chains
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

onMounted(reload)
</script>

<style scoped>
.dashboard {
  --chain-gap: 16px;
}

.chain-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
  gap: var(--chain-gap);
  margin-top: 16px;
}

.chain-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  overflow: hidden;
  cursor: pointer;
  transition: box-shadow 0.15s, border-color 0.15s;
}

.chain-card:hover {
  border-color: var(--brand);
  box-shadow: 0 2px 8px rgb(23 60 50 / 8%);
}

.chain-card.chain-expanded {
  grid-column: 1 / -1;
  border-color: var(--brand);
  border-width: 2px;
}

.chain-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
}

.chain-name-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  flex: 1;
}

.chain-icon {
  font-size: 24px;
  flex-shrink: 0;
}

.chain-name {
  font-size: 15px;
  font-weight: 700;
  margin: 0;
  color: #173c32;
}

.chain-desc {
  font-size: 11px;
  color: var(--muted);
  margin: 2px 0 0;
}

.chain-stats {
  display: flex;
  gap: 14px;
  flex-shrink: 0;
}

.chain-stat {
  text-align: center;
}

.cs-label {
  display: block;
  font-size: 10px;
  color: var(--muted);
}

.cs-value {
  font-size: 18px;
  font-weight: 700;
  color: #173c32;
}

.cs-value.warn { color: #f59e0b; }
.cs-value.alert { color: #ef4444; }

.expand-icon {
  font-size: 14px;
  color: var(--muted);
  flex-shrink: 0;
}

.chain-detail {
  border-top: 1px solid var(--border);
  padding: 16px;
  background: #f8faf8;
}

.chain-modules {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.module-node {
  flex: 1;
  min-width: 160px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
}

.module-name {
  font-size: 13px;
  font-weight: 700;
  color: #173c32;
  margin-bottom: 4px;
}

.module-metrics {
  display: flex;
  gap: 8px;
  font-size: 11px;
  color: var(--muted);
  margin-bottom: 6px;
}

.metric-warn { color: #f59e0b; font-weight: 600; }
.metric-alert { color: #ef4444; font-weight: 600; }

.status-bar {
  display: flex;
  height: 6px;
  border-radius: 3px;
  overflow: hidden;
  background: #e5e7eb;
  margin-bottom: 6px;
}

.status-segment {
  min-width: 3px;
}

.status-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.status-tag {
  font-size: 10px;
  padding: 1px 5px;
  background: #f0f2f5;
  border-radius: 3px;
  color: var(--muted);
}

.flow-arrow {
  display: flex;
  align-items: center;
  font-size: 18px;
  font-weight: 700;
  color: var(--brand);
  padding-top: 20px;
  flex-shrink: 0;
}

.module-detail-tables {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 12px;
}

.module-table-section {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}

.module-table-title {
  margin: 0;
  padding: 10px 12px;
  font-size: 13px;
  background: #e6ede7;
  color: #344e40;
}

.table-count {
  font-weight: 400;
  color: var(--muted);
  font-size: 12px;
}

.module-table-section .table-scroll {
  border: none;
  border-radius: 0;
}

.module-table-section .data-table th,
.module-table-section .data-table td {
  font-size: 12px;
  padding: 6px 8px;
}

.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
}

.badge-ok { background: #dcfce7; color: #166534; }
.badge-warn { background: #fef3c7; color: #92400e; }
.badge-alert { background: #fecaca; color: #991b1b; }

@media (max-width: 720px) {
  .chain-grid {
    grid-template-columns: 1fr;
  }
  .chain-modules {
    flex-direction: column;
  }
  .flow-arrow {
    transform: rotate(90deg);
    padding: 0;
    justify-content: center;
  }
  .chain-stats {
    gap: 8px;
  }
}
</style>