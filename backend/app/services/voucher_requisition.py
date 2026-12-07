"""检疫凭证本库位领用批准单领域服务。

规则要点：
- 库位（主库/备用库）各自独立建账，批准单只对所列地点和凭证本数有效；
- 每个库必须保留 reserve_qty 本，出库扣账后在库余量不得低于保留量；
- 已批准未出库的数量计入在途占用，余量只计算一次（批准重送/部分签领不重复占用）；
- 出库确认在数据库 BEGIN IMMEDIATE 事务内串行执行，两席同时确认不会超扣；
- request_id 幂等：同号请求重放直接返回首次结果，不重复扣账；
- 已签领/已归还沿原批准单对账，改派不允许作废历史打印凭证。
"""
from __future__ import annotations

import json
from contextlib import closing
from typing import Any

from app.store import store

MAIN = "MAIN"
BACKUP = "BACKUP"


class VoucherError(Exception):
    """业务规则冲突，路由层映射成 409。"""


class VoucherRequisitionService:
    # ── 读取 ──
    def list_locations(self) -> dict[str, Any]:
        with closing(store.connect()) as db:
            locations = store.voucher_locations(db)
            orders = store.voucher_orders(db)
        for loc in locations:
            loc["committed"] = self._committed(orders, loc["code"])
            loc["available"] = loc["on_hand"] - loc["reserve_qty"] - loc["committed"]
        return {"locations": locations}

    def list_orders(self) -> dict[str, Any]:
        with closing(store.connect()) as db:
            return {"orders": store.voucher_orders(db)}

    def detail(self, order_id: int) -> dict[str, Any]:
        with closing(store.connect()) as db:
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            return self._with_balance(db, order)

    # ── 检疫监督经办：提交领用申请 ──
    def create_order(
        self, *, applicant: str, district: str, request_qty: int, request_id: str | None
    ) -> dict[str, Any]:
        applicant = (applicant or "").strip()
        district = (district or "").strip()
        missing = [
            name for name, value in (("领用人", applicant), ("领用区域", district)) if not value
        ]
        if missing:
            raise VoucherError(f"缺少必填字段：{'、'.join(missing)}")
        if not isinstance(request_qty, int) or request_qty <= 0:
            raise VoucherError("领用凭证本数必须是正整数")

        with store.voucher_tx() as db:
            cached = self._idem_get(db, request_id, "create")
            if cached is not None:
                return cached
            order = {
                "id": self._next_id(db),
                "status": "待审批",
                "applicant": applicant,
                "district": district,
                "request_qty": request_qty,
                "created_at": store.now_text(),
                "approved_at": None,
                "lines": [],
                "ledger": [
                    {
                        "time": store.now_text(),
                        "action": "提交申请",
                        "detail": f"{district}{applicant}申请领用空白检疫凭证本{request_qty}本",
                    }
                ],
                "printed": [],
                "idem_key": request_id,
            }
            self._insert_order(db, order)
            result = self._with_balance(db, order)
            self._idem_put(db, request_id, "create", result)
            return result

    # ── 签发仓管：库位领用批准单审批 ──
    def approve(
        self, order_id: int, *, backup_supplement: int = 0, request_id: str | None = None
    ) -> dict[str, Any]:
        if not isinstance(backup_supplement, int) or backup_supplement < 0:
            raise VoucherError("备用库补领本数必须是非负整数")
        with store.voucher_tx() as db:
            cached = self._idem_get(db, request_id, f"approve:{order_id}")
            if cached is not None:
                return cached
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            if order["status"] != "待审批":
                # 批准重送：原批准单保持有效，按幂等语义返回现状，不重复生成/占用。
                raise VoucherError(f"批准单当前为「{order['status']}」，不能重复审批")
            request_qty = order["request_qty"]
            if backup_supplement > request_qty:
                raise VoucherError("备用库补领本数不能超过申请总本数")
            main_qty = request_qty - backup_supplement

            locations = {loc["code"]: loc for loc in store.voucher_locations(db)}
            orders = store.voucher_orders(db)
            # 主库先分，剩余由备用库补；两个库分别校验保留余量（在途占用只算一次）。
            allocation = self._plan_allocation(
                locations, orders, main_qty, backup_supplement
            )

            order["status"] = "已批准"
            order["approved_at"] = store.now_text()
            order["lines"] = [
                {
                    "location": code,
                    "location_name": locations[code]["name"],
                    "approved_qty": qty,
                    "outbound_qty": 0,
                    "returned_qty": 0,
                }
                for code, qty in allocation
            ]
            order["ledger"].append(
                {
                    "time": store.now_text(),
                    "action": "仓管批准",
                    "detail": "；".join(
                        f"{locations[code]['name']} {qty}本" for code, qty in allocation
                    ),
                }
            )
            self._update_order(db, order)
            result = self._with_balance(db, order)
            self._idem_put(db, request_id, f"approve:{order_id}", result)
            return result

    # ── 仓管实际出库确认（两席并发由数据库事务串行化）──
    def confirm_outbound(
        self, order_id: int, location_code: str, *, request_id: str | None = None
    ) -> dict[str, Any]:
        with store.voucher_tx() as db:
            scope = f"outbound:{order_id}:{location_code}"
            cached = self._idem_get(db, request_id, scope)
            if cached is not None:
                return cached
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            line = next((ln for ln in order["lines"] if ln["location"] == location_code), None)
            if line is None:
                raise VoucherError("批准单未列明该库位，批准单只对所列地点和凭证本数有效")
            outstanding = line["approved_qty"] - line["outbound_qty"]
            if outstanding <= 0:
                # 扫码重试 / 重复确认（含整单已出库）：该库位行已签领完，
                # 直接返回现状，余量绝不二次扣减。
                result = self._with_balance(db, order)
                self._idem_put(db, request_id, scope, result)
                return result
            if order["status"] not in ("已批准", "部分出库"):
                raise VoucherError(f"批准单当前为「{order['status']}」，不能出库确认")

            locations = {loc["code"]: loc for loc in store.voucher_locations(db)}
            loc = locations.get(location_code)
            if loc is None:
                raise VoucherError(f"未知库位：{location_code}")
            orders = store.voucher_orders(db)
            # 本单行之外的在途占用仍要保留；本行的待出部分正是本次要扣的。
            other_committed = self._committed(orders, location_code) - outstanding
            if loc["on_hand"] - outstanding < loc["reserve_qty"]:
                raise VoucherError(
                    f"{loc['name']}出库{outstanding}本后在库{loc['on_hand'] - outstanding}本，"
                    f"低于保留余量{loc['reserve_qty']}本（其他在途占用{other_committed}本），"
                    "出库确认冲突，已拒绝"
                )

            db.execute(
                "UPDATE voucher_locations SET on_hand = on_hand - ? WHERE code = ?",
                (outstanding, location_code),
            )
            line["outbound_qty"] += outstanding
            order["status"] = (
                "已出库"
                if all(ln["outbound_qty"] == ln["approved_qty"] for ln in order["lines"])
                else "部分出库"
            )
            order["ledger"].append(
                {
                    "time": store.now_text(),
                    "action": "出库确认",
                    "detail": f"{line['location_name']}实际出库{outstanding}本，"
                    f"本批准单该行累计签领{line['outbound_qty']}/{line['approved_qty']}本",
                }
            )
            self._update_order(db, order)
            result = self._with_balance(db, order)
            self._idem_put(db, request_id, scope, result)
            return result

    # ── 归还登记：沿原批准单、原库位行对账，记录归还位置 ──
    def register_return(
        self,
        order_id: int,
        location_code: str,
        *,
        return_qty: int,
        return_place: str,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        return_place = (return_place or "").strip()
        if not isinstance(return_qty, int) or return_qty <= 0:
            raise VoucherError("归还本数必须是正整数")
        if not return_place:
            raise VoucherError("缺少归还位置")
        with store.voucher_tx() as db:
            scope = f"return:{order_id}:{location_code}:{return_qty}:{return_place}"
            cached = self._idem_get(db, request_id, scope)
            if cached is not None:
                return cached
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            line = next((ln for ln in order["lines"] if ln["location"] == location_code), None)
            if line is None:
                raise VoucherError("该批准单没有此库位的签领记录，不能跨单归还")
            not_returned = line["outbound_qty"] - line["returned_qty"]
            if return_qty > not_returned:
                raise VoucherError(
                    f"该库位行未归还{not_returned}本，不能登记归还{return_qty}本"
                )

            db.execute(
                "UPDATE voucher_locations SET on_hand = on_hand + ? WHERE code = ?",
                (return_qty, location_code),
            )
            line["returned_qty"] += return_qty
            order["ledger"].append(
                {
                    "time": store.now_text(),
                    "action": "归还登记",
                    "detail": f"向{line['location_name']}（归还位置：{return_place}）"
                    f"归还{return_qty}本，沿原批准单#{order_id}对账",
                }
            )
            if all(
                ln["returned_qty"] == ln["outbound_qty"] and ln["outbound_qty"] > 0
                for ln in order["lines"]
            ):
                order["status"] = "已归还"
            self._update_order(db, order)
            result = self._with_balance(db, order)
            self._idem_put(db, request_id, scope, result)
            return result

    # ── 打印凭证：历史打印凭证不可被改派作废 ──
    def register_print(self, order_id: int, serial: str) -> dict[str, Any]:
        serial = (serial or "").strip()
        if not serial:
            raise VoucherError("缺少打印凭证编号")
        with store.voucher_tx() as db:
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            if any(item["serial"] == serial for item in order["printed"]):
                raise VoucherError(f"凭证编号 {serial} 已在本批准单登记打印")
            order["printed"].append(
                {"serial": serial, "time": store.now_text(), "applicant": order["applicant"]}
            )
            order["ledger"].append(
                {
                    "time": store.now_text(),
                    "action": "凭证打印",
                    "detail": f"打印空白检疫凭证 {serial}（签领人：{order['applicant']}）",
                }
            )
            self._update_order(db, order)
            return self._with_balance(db, order)

    # ── 改派：只改责任归属，历史打印与签领/归还台账原样保留 ──
    def reassign(self, order_id: int, *, applicant: str, district: str) -> dict[str, Any]:
        applicant = (applicant or "").strip()
        district = (district or "").strip()
        if not applicant or not district:
            raise VoucherError("改派必须提供新的领用人和领用区域")
        with store.voucher_tx() as db:
            order = self._find(db, order_id)
            if order is None:
                raise VoucherError(f"批准单 {order_id} 不存在")
            if order["printed"]:
                raise VoucherError(
                    "批准单已有历史打印凭证，改派不能作废旧凭证；请新建领用申请"
                )
            if order["status"] in ("已出库", "已归还"):
                raise VoucherError("已全部签领的批准单不能改派，后续业务沿原批准单对账")
            before = f"{order['district']}{order['applicant']}"
            order["applicant"] = applicant
            order["district"] = district
            order["ledger"].append(
                {
                    "time": store.now_text(),
                    "action": "改派",
                    "detail": f"领用人/区域由 {before} 改派为 {district}{applicant}，"
                    "库位行与历史台账不变、历史打印凭证不作废",
                }
            )
            self._update_order(db, order)
            return self._with_balance(db, order)

    # ── 内部工具 ──
    def _plan_allocation(
        self,
        locations: dict[str, dict],
        orders: list[dict],
        main_qty: int,
        backup_qty: int,
    ) -> list[tuple[str, int]]:
        wants = []
        if main_qty:
            wants.append((MAIN, main_qty))
        if backup_qty:
            wants.append((BACKUP, backup_qty))
        allocation: list[tuple[str, int]] = []
        for code, qty in wants:
            loc = locations[code]
            available = loc["on_hand"] - loc["reserve_qty"] - self._committed(orders, code)
            if available < qty:
                raise VoucherError(
                    f"{loc['name']}可批余量仅{available}本（在库{loc['on_hand']}本、"
                    f"保留余量{loc['reserve_qty']}本、在途占用{self._committed(orders, code)}本），"
                    f"无法批准{qty}本"
                )
            allocation.append((code, qty))
        return allocation

    @staticmethod
    def _committed(orders: list[dict], location_code: str) -> int:
        """已批准但尚未签领出库的本数；部分签领只计剩余部分，故余量只占用一次。"""
        total = 0
        for order in orders:
            if order["status"] not in ("已批准", "部分出库"):
                continue
            for line in order["lines"]:
                if line["location"] == location_code:
                    total += line["approved_qty"] - line["outbound_qty"]
        return total

    def _with_balance(self, db, order: dict) -> dict[str, Any]:
        result = dict(order)
        result["locations"] = []
        orders = store.voucher_orders(db)
        for loc in store.voucher_locations(db):
            committed = self._committed(orders, loc["code"])
            result["locations"].append(
                {
                    **loc,
                    "committed": committed,
                    "available": loc["on_hand"] - loc["reserve_qty"] - committed,
                }
            )
        return result

    @staticmethod
    def _find(db, order_id: int) -> dict[str, Any] | None:
        return next(
            (row for row in store.voucher_orders(db) if row["id"] == order_id), None
        )

    @staticmethod
    def _next_id(db) -> int:
        row = db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM voucher_orders").fetchone()
        return row[0]

    @staticmethod
    def _insert_order(db, order: dict) -> None:
        db.execute(
            """
            INSERT INTO voucher_orders
                (id, status, applicant, district, request_qty, created_at, approved_at,
                 lines, ledger, printed, idem_key)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order["id"], order["status"], order["applicant"], order["district"],
                order["request_qty"], order["created_at"], order["approved_at"],
                json.dumps(order["lines"], ensure_ascii=False),
                json.dumps(order["ledger"], ensure_ascii=False),
                json.dumps(order["printed"], ensure_ascii=False),
                order["idem_key"],
            ),
        )

    @staticmethod
    def _update_order(db, order: dict) -> None:
        db.execute(
            """
            UPDATE voucher_orders SET status=?, applicant=?, district=?, request_qty=?,
                approved_at=?, lines=?, ledger=?, printed=?, idem_key=? WHERE id=?
            """,
            (
                order["status"], order["applicant"], order["district"], order["request_qty"],
                order["approved_at"],
                json.dumps(order["lines"], ensure_ascii=False),
                json.dumps(order["ledger"], ensure_ascii=False),
                json.dumps(order["printed"], ensure_ascii=False),
                order["idem_key"], order["id"],
            ),
        )

    @staticmethod
    def _idem_get(db, request_id: str | None, scope: str) -> dict[str, Any] | None:
        if not request_id:
            return None
        row = db.execute(
            "SELECT response FROM voucher_idem WHERE request_id=? AND scope=?",
            (request_id, scope),
        ).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def _idem_put(db, request_id: str | None, scope: str, response: dict) -> None:
        if not request_id:
            return
        db.execute(
            "INSERT OR IGNORE INTO voucher_idem VALUES (?,?,?,?)",
            (request_id, scope, json.dumps(response, ensure_ascii=False), store.now_text()),
        )


voucher_service = VoucherRequisitionService()
