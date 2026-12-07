<template>
  <section class="page voucher-page" data-testid="voucher-page">
    <header class="page-head">
      <div>
        <h2>检疫凭证本库位领用批准单</h2>
        <p class="page-desc">
          检疫监督经办提交空白检疫凭证本领用申请，签发仓管按主库/备用库保留余量审批分库批准单；
          仓管按单实际出库并登记归还位置，批准单只对所列地点和凭证本数有效。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create-order" type="button" @click="openCreate">
          提交领用申请
        </button>
        <button class="btn" type="button" @click="reload">刷新台账</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-banner" data-testid="voucher-error" role="alert">
      {{ errorMessage }}
    </p>

    <h3 class="section-title">库位台账（每库保留 4 本，主库/备用库分别扣账）</h3>
    <div class="stat-row" data-testid="location-cards">
      <article v-for="loc in locations" :key="loc.code" class="stat-card" :data-testid="`loc-${loc.code}`">
        <span class="stat-label">{{ loc.name }}（{{ loc.code }}）</span>
        <strong class="stat-value">{{ loc.on_hand }} 本</strong>
        <ul class="loc-meta">
          <li>保留余量：{{ loc.reserve_qty }} 本</li>
          <li>在途占用：{{ loc.committed }} 本</li>
          <li :class="{ 'balance-warn': loc.available <= 0 }">可批/可出余量：{{ loc.available }} 本</li>
        </ul>
      </article>
    </div>

    <h3 class="section-title">库位领用批准单</h3>
    <div class="table-scroll"><table class="data-table" data-testid="order-table">
      <thead>
        <tr>
          <th>批准单号</th>
          <th>领用区域/领用人</th>
          <th>申请本数</th>
          <th>分库批准（只对所列地点和本数有效）</th>
          <th>当前状态</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="order in orders" :key="order.id" :data-testid="`order-row-${order.id}`" :data-status="order.status">
          <td>#{{ order.id }}</td>
          <td>{{ order.district }} · {{ order.applicant }}</td>
          <td>{{ order.request_qty }}</td>
          <td>
            <span v-if="!order.lines.length" class="muted">—</span>
            <span v-else class="line-tags">
              <span v-for="line in order.lines" :key="line.location" class="line-tag">
                {{ line.location_name }} 批{{ line.approved_qty }}/领{{ line.outbound_qty }}/还{{ line.returned_qty }}
              </span>
            </span>
          </td>
          <td><span class="status-pill" :data-status="order.status">{{ order.status }}</span></td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`detail-${order.id}`" @click="openDetail(order.id)">
              详情/还书
            </button>
            <template v-if="order.status === '待审批'">
              <label class="inline-num">
                备用库补
                <input
                  v-model.number="approveBackup[order.id]"
                  type="number"
                  min="0"
                  :max="order.request_qty"
                  :data-testid="`approve-input-${order.id}`"
                />
                本
              </label>
              <button
                class="link"
                type="button"
                :data-testid="`approve-${order.id}`"
                :disabled="busy"
                @click="doApprove(order.id)"
              >
                仓管批准
              </button>
            </template>
          </td>
        </tr>
        <tr v-if="!orders.length">
          <td colspan="6" class="empty-state">暂无领用申请，点击右上角「提交领用申请」</td>
        </tr>
      </tbody>
    </table></div>

    <!-- 提交领用申请 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-order-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>检疫监督经办 · 空白检疫凭证本领用申请</h3>
        <label class="create-field">
          <span>领用区域</span>
          <input v-model="createForm.district" data-testid="create-district" required placeholder="如：一区" />
        </label>
        <label class="create-field">
          <span>领用人（经办）</span>
          <input v-model="createForm.applicant" data-testid="create-applicant" required placeholder="如：甲" />
        </label>
        <label class="create-field">
          <span>申请凭证本数</span>
          <input v-model.number="createForm.request_qty" data-testid="create-qty" type="number" min="1" required />
        </label>
        <p v-if="modalError" class="error-text">{{ modalError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create-order" type="submit" :disabled="busy">
            {{ busy ? '提交中…' : '提交申请' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 批准单详情：出库确认、归还登记、打印、改派、台账 -->
    <div v-if="detail" class="modal-backdrop" data-testid="order-detail-modal">
      <div class="modal modal-wide">
        <div class="detail-head">
          <h3>批准单 #{{ detail.id }} 详情</h3>
          <button class="btn" type="button" @click="detail = null">关闭</button>
        </div>
        <p v-if="modalError" class="error-text">{{ modalError }}</p>

        <dl class="detail-grid">
          <dt>状态</dt><dd><span class="status-pill" :data-status="detail.status">{{ detail.status }}</span></dd>
          <dt>领用区域</dt><dd>{{ detail.district }}</dd>
          <dt>领用人</dt><dd>{{ detail.applicant }}</dd>
          <dt>申请本数</dt><dd>{{ detail.request_qty }} 本</dd>
          <dt>申请时间</dt><dd>{{ detail.created_at }}</dd>
          <dt>批准时间</dt><dd>{{ detail.approved_at ?? '—' }}</dd>
        </dl>

        <h4>分库批准行与出库确认</h4>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr><th>库位</th><th>批准本数</th><th>已签领</th><th>已归还</th><th>出库确认</th></tr>
          </thead>
          <tbody>
            <tr v-for="line in detail.lines" :key="line.location">
              <td>{{ line.location_name }}</td>
              <td>{{ line.approved_qty }}</td>
              <td>{{ line.outbound_qty }}</td>
              <td>{{ line.returned_qty }}</td>
              <td>
                <button
                  v-if="line.approved_qty - line.outbound_qty > 0 && canOutbound(detail.status)"
                  class="btn primary"
                  type="button"
                  :data-testid="`outbound-${detail.id}-${line.location}`"
                  :disabled="busy"
                  @click="doOutbound(detail.id, line)"
                >
                  确认出库 {{ line.approved_qty - line.outbound_qty }} 本
                </button>
                <span v-else class="muted">已签领完（扫码重试不重复扣账）</span>
              </td>
            </tr>
          </tbody>
        </table></div>

        <h4>归还登记（沿原批准单对账，记录归还位置）</h4>
        <div v-for="line in returnableLines(detail)" :key="`ret-${line.location}`" class="return-row">
          <span class="return-label">{{ line.location_name }}：待还 {{ line.outbound_qty - line.returned_qty }} 本</span>
          <input
            v-model.number="returnForms[`${detail.id}-${line.location}`].qty"
            type="number"
            min="1"
            :max="line.outbound_qty - line.returned_qty"
            :data-testid="`return-qty-${detail.id}-${line.location}`"
          />
          <input
            v-model="returnForms[`${detail.id}-${line.location}`].place"
            placeholder="归还位置，如：主库3号凭证柜"
            :data-testid="`return-place-${detail.id}-${line.location}`"
          />
          <button
            class="btn"
            type="button"
            :data-testid="`return-btn-${detail.id}-${line.location}`"
            :disabled="busy"
            @click="doReturn(detail.id, line)"
          >
            登记还书
          </button>
        </div>
        <p v-if="!returnableLines(detail).length" class="muted">该批准单暂无待归还的签领凭证本。</p>

        <h4>打印凭证（历史打印凭证不作废）</h4>
        <div class="print-row">
          <input v-model="printSerial" placeholder="凭证编号，如 QZ-2026-0008" data-testid="print-serial" />
          <button class="btn" type="button" data-testid="print-submit" :disabled="busy" @click="doPrint(detail.id)">
            登记打印
          </button>
        </div>
        <ul v-if="detail.printed.length" class="printed-list" data-testid="printed-list">
          <li v-for="item in detail.printed" :key="item.serial">
            {{ item.serial }} · {{ item.applicant }} · {{ item.time }}
          </li>
        </ul>

        <h4>改派（不作废历史打印与签领台账）</h4>
        <div v-if="detail.printed.length" class="muted">本单已有历史打印凭证，改派会被拒绝，请新建领用申请。</div>
        <div v-else-if="detail.status === '已出库' || detail.status === '已归还'" class="muted">
          已全部签领的批准单不能改派，后续业务沿原批准单对账。
        </div>
        <div v-else class="print-row">
          <input v-model="reassignForm.district" placeholder="新领用区域" data-testid="reassign-district" />
          <input v-model="reassignForm.applicant" placeholder="新领用人" data-testid="reassign-applicant" />
          <button class="btn" type="button" data-testid="reassign-submit" :disabled="busy" @click="doReassign(detail.id)">
            确认改派
          </button>
        </div>

        <h4>操作台账（对账留痕）</h4>
        <ol class="ledger-list" data-testid="ledger-list">
          <li v-for="(item, index) in detail.ledger" :key="`${item.time}-${index}`">
            <span class="ledger-time">{{ item.time }}</span>
            <strong>{{ item.action }}</strong>
            <span>{{ item.detail }}</span>
          </li>
        </ol>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  approveVoucherOrder,
  confirmOutbound,
  createVoucherOrder,
  fetchLocations,
  fetchOrderDetail,
  fetchOrders,
  newRequestId,
  reassignOrder,
  registerPrint,
  registerReturn,
} from '@/api/voucher'
import type { VoucherLine, VoucherLocation, VoucherOrder } from '@/api/voucher'

const locations = ref<VoucherLocation[]>([])
const orders = ref<VoucherOrder[]>([])
const detail = ref<VoucherOrder | null>(null)
const errorMessage = ref('')
const modalError = ref('')
const busy = ref(false)
const showCreate = ref(false)
const approveBackup = reactive<Record<number, number>>({})
const createForm = reactive({ district: '', applicant: '', request_qty: 4 })
const returnForms = reactive<Record<string, { qty: number; place: string }>>({})
const printSerial = ref('')
const reassignForm = reactive({ district: '', applicant: '' })
// 每个业务动作持有稳定幂等键，重试/双击/扫码重发都复用，保证余量只计算一次。
const idemKeys = reactive<Record<string, string>>({})

function idemKey(seed: string): string {
  if (!idemKeys[seed]) idemKeys[seed] = newRequestId()
  return idemKeys[seed]
}

function canOutbound(status: string): boolean {
  return status === '已批准' || status === '部分出库'
}

function returnableLines(order: VoucherOrder): VoucherLine[] {
  return order.lines.filter((line) => line.outbound_qty - line.returned_qty > 0)
}

function ensureReturnForm(orderId: number, line: VoucherLine) {
  const key = `${orderId}-${line.location}`
  if (!returnForms[key]) {
    returnForms[key] = { qty: line.outbound_qty - line.returned_qty, place: '' }
  }
  return returnForms[key]
}

async function reload() {
  errorMessage.value = ''
  try {
    const [locPayload, orderPayload] = await Promise.all([fetchLocations(), fetchOrders()])
    locations.value = locPayload.locations
    orders.value = orderPayload.orders
    for (const order of orders.value) {
      if (approveBackup[order.id] === undefined) approveBackup[order.id] = 0
      for (const line of order.lines) ensureReturnForm(order.id, line)
    }
    if (detail.value) {
      detail.value = await fetchOrderDetail(detail.value.id)
      for (const line of detail.value.lines) ensureReturnForm(detail.value.id, line)
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '凭证本台账读取失败'
  }
}

function openCreate() {
  createForm.district = ''
  createForm.applicant = ''
  createForm.request_qty = 4
  modalError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  busy.value = true
  modalError.value = ''
  try {
    const order = await createVoucherOrder({
      district: createForm.district.trim(),
      applicant: createForm.applicant.trim(),
      request_qty: Number(createForm.request_qty),
      requestId: idemKey('create'),
    })
    showCreate.value = false
    await reload()
    await openDetail(order.id)
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '领用申请提交失败'
  } finally {
    busy.value = false
  }
}

async function doApprove(orderId: number) {
  busy.value = true
  errorMessage.value = ''
  try {
    const updated = await approveVoucherOrder(
      orderId,
      Number(approveBackup[orderId] ?? 0),
      idemKey(`approve-${orderId}`),
    )
    if (detail.value?.id === orderId) detail.value = updated
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '仓管批准失败'
  } finally {
    busy.value = false
  }
}

async function doOutbound(orderId: number, line: VoucherLine) {
  busy.value = true
  errorMessage.value = ''
  try {
    detail.value = await confirmOutbound(
      orderId,
      line.location,
      idemKey(`outbound-${orderId}-${line.location}`),
    )
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '出库确认失败'
  } finally {
    busy.value = false
  }
}

async function doReturn(orderId: number, line: VoucherLine) {
  const form = ensureReturnForm(orderId, line)
  modalError.value = ''
  busy.value = true
  try {
    detail.value = await registerReturn(
      orderId,
      {
        location: line.location,
        return_qty: Number(form.qty),
        return_place: form.place.trim(),
      },
      idemKey(`return-${orderId}-${line.location}`),
    )
    form.place = ''
    await reload()
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '归还登记失败'
  } finally {
    busy.value = false
  }
}

async function doPrint(orderId: number) {
  modalError.value = ''
  busy.value = true
  try {
    detail.value = await registerPrint(orderId, printSerial.value.trim())
    printSerial.value = ''
    await reload()
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '打印登记失败'
  } finally {
    busy.value = false
  }
}

async function doReassign(orderId: number) {
  modalError.value = ''
  busy.value = true
  try {
    detail.value = await reassignOrder(orderId, {
      district: reassignForm.district.trim(),
      applicant: reassignForm.applicant.trim(),
    })
    reassignForm.district = ''
    reassignForm.applicant = ''
    await reload()
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '改派失败'
  } finally {
    busy.value = false
  }
}

async function openDetail(orderId: number) {
  modalError.value = ''
  try {
    detail.value = await fetchOrderDetail(orderId)
    for (const line of detail.value.lines) ensureReturnForm(orderId, line)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批准单详情读取失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.section-title {
  margin: 18px 0 10px;
  font-size: 16px;
}
.loc-meta {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
  font-size: 12px;
  color: var(--muted);
  display: grid;
  gap: 4px;
}
.balance-warn {
  color: #b42318;
  font-weight: 700;
}
.line-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.line-tag {
  background: #e6ede7;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  white-space: nowrap;
}
.status-pill {
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  background: #eef2f0;
}
.status-pill[data-status='已批准'] { background: #e0ecff; color: #1d4ed8; }
.status-pill[data-status='部分出库'] { background: #fef3c7; color: #92400e; }
.status-pill[data-status='已出库'] { background: #dcfce7; color: #166534; }
.status-pill[data-status='已归还'] { background: #d1fae5; color: #065f46; }
.inline-num {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.inline-num input {
  width: 64px;
  padding: 4px 6px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
}
.modal-wide {
  width: min(880px, 100%);
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.detail-grid {
  display: grid;
  grid-template-columns: 90px 1fr 90px 1fr;
  gap: 6px 12px;
  background: #f6f8f7;
  padding: 12px;
  border-radius: 8px;
  margin: 12px 0;
}
.detail-grid dt {
  color: var(--muted);
  font-size: 12px;
}
.detail-grid dd {
  margin: 0;
  font-size: 13px;
}
.modal h4 {
  margin: 16px 0 8px;
  font-size: 14px;
}
.return-row,
.print-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.return-row input,
.print-row input {
  padding: 7px 9px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
}
.return-row input:first-of-type {
  width: 90px;
}
.return-row input:nth-of-type(2),
.print-row input {
  flex: 1;
  min-width: 200px;
}
.return-label {
  font-size: 13px;
  white-space: nowrap;
}
.printed-list,
.ledger-list {
  margin: 8px 0 0;
  padding-left: 20px;
  font-size: 12px;
  display: grid;
  gap: 6px;
}
.ledger-list li {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.ledger-time {
  color: var(--muted);
  font-family: 'IBM Plex Mono', monospace;
}
.muted {
  color: var(--muted);
  font-size: 12px;
}
.error-banner {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #b42318;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
}
</style>
