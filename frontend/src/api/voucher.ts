/** 检疫凭证本库位领用批准单接口封装。
 * 每个写操作都带 requestId：同号重放由后端幂等处理，双击/扫码重试不重复扣账。
 */
import { request } from './client'

export type VoucherLocation = {
  code: string
  name: string
  on_hand: number
  reserve_qty: number
  committed: number
  available: number
}

export type VoucherLine = {
  location: string
  location_name: string
  approved_qty: number
  outbound_qty: number
  returned_qty: number
  requestId?: string
}

export type VoucherLedgerItem = {
  time: string
  action: string
  detail: string
}

export type PrintedVoucher = {
  serial: string
  time: string
  applicant: string
}

export type VoucherOrder = {
  id: number
  status: string
  applicant: string
  district: string
  request_qty: number
  created_at: string
  approved_at: string | null
  lines: VoucherLine[]
  ledger: VoucherLedgerItem[]
  printed: PrintedVoucher[]
  idem_key: string | null
  locations?: VoucherLocation[]
}

async function send<T>(
  method: string,
  path: string,
  body: Record<string, unknown> | null,
  requestId?: string,
): Promise<T> {
  const response = await request(path, {
    method,
    body: body === null ? null : JSON.stringify(body),
    headers: {
      'Content-Type': 'application/json',
      ...(requestId ? { 'X-Request-Id': requestId } : {}),
    },
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.detail ?? `接口返回 ${response.status}，操作未生效`)
  }
  return payload as T
}

export async function fetchLocations(): Promise<{ locations: VoucherLocation[] }> {
  const response = await request('/api/voucher/locations')
  if (!response.ok) throw new Error('库位台账读取失败')
  return await response.json()
}

export async function fetchOrders(): Promise<{ orders: VoucherOrder[] }> {
  const response = await request('/api/voucher/orders')
  if (!response.ok) throw new Error('批准单列表读取失败')
  return await response.json()
}

export async function fetchOrderDetail(id: number): Promise<VoucherOrder> {
  return send('GET', `/api/voucher/orders/${id}`, null)
}

export function createVoucherOrder(input: {
  applicant: string
  district: string
  request_qty: number
  requestId: string
}): Promise<VoucherOrder> {
  const { requestId, ...body } = input
  return send('POST', '/api/voucher/orders', body, requestId)
}

export function approveVoucherOrder(
  id: number,
  backupSupplement: number,
  requestId: string,
): Promise<VoucherOrder> {
  return send('POST', `/api/voucher/orders/${id}/approve`, {
    backup_supplement: backupSupplement,
  }, requestId)
}

export function confirmOutbound(
  id: number,
  location: string,
  requestId: string,
): Promise<VoucherOrder> {
  return send('POST', `/api/voucher/orders/${id}/outbound/${location}`, {}, requestId)
}

export function registerReturn(
  id: number,
  input: { location: string; return_qty: number; return_place: string },
  requestId: string,
): Promise<VoucherOrder> {
  return send('POST', `/api/voucher/orders/${id}/returns`, input, requestId)
}

export function registerPrint(id: number, serial: string): Promise<VoucherOrder> {
  return send('POST', `/api/voucher/orders/${id}/prints`, { serial })
}

export function reassignOrder(
  id: number,
  input: { applicant: string; district: string },
): Promise<VoucherOrder> {
  return send('POST', `/api/voucher/orders/${id}/reassign`, input)
}

/** 生成稳定的幂等键；同一业务动作（如一次扫码）重试时复用同一个键。 */
export function newRequestId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}
