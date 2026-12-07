"""检疫凭证本库位领用批准单路由。

路径前缀 /api/voucher/* 为固定路径，不与通用 /api/{module} 资源路由冲突；
幂等键优先取 X-Request-Id 头，其次取请求体 request_id，覆盖扫码重试/双击重送。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.services.voucher_requisition import VoucherError, voucher_service

router = APIRouter(prefix="/api/voucher", tags=["检疫凭证本领用"])


class OrderCreatePayload(BaseModel):
    applicant: str = ""
    district: str = ""
    request_qty: int = Field(gt=0)
    request_id: str | None = None


class ApprovePayload(BaseModel):
    backup_supplement: int = 0
    request_id: str | None = None


class OutboundPayload(BaseModel):
    request_id: str | None = None


class ReturnPayload(BaseModel):
    location: str
    return_qty: int = Field(gt=0)
    return_place: str
    request_id: str | None = None


class PrintPayload(BaseModel):
    serial: str


class ReassignPayload(BaseModel):
    applicant: str
    district: str


def _idem_key(request: Request, payload: BaseModel | None) -> str | None:
    header = request.headers.get("X-Request-Id")
    if header and header.strip():
        return header.strip()
    return getattr(payload, "request_id", None) if payload else None


def _run(call):
    try:
        return call()
    except VoucherError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/locations")
def locations() -> dict[str, Any]:
    """库位台账：在库、保留余量、在途占用、当前可批/可出余量。"""
    return voucher_service.list_locations()


@router.get("/orders")
def orders() -> dict[str, Any]:
    return voucher_service.list_orders()


@router.get("/orders/{order_id}")
def order_detail(order_id: int) -> dict[str, Any]:
    return _run(lambda: voucher_service.detail(order_id))


@router.post("/orders")
def create_order(payload: OrderCreatePayload, request: Request) -> dict[str, Any]:
    """检疫监督经办提交空白检疫凭证本领用申请。"""
    return _run(
        lambda: voucher_service.create_order(
            applicant=payload.applicant,
            district=payload.district,
            request_qty=payload.request_qty,
            request_id=_idem_key(request, payload),
        )
    )


@router.post("/orders/{order_id}/approve")
def approve(order_id: int, payload: ApprovePayload, request: Request) -> dict[str, Any]:
    """签发仓管办理库位领用批准单；backup_supplement 为备用库补领本数。"""
    return _run(
        lambda: voucher_service.approve(
            order_id,
            backup_supplement=payload.backup_supplement,
            request_id=_idem_key(request, payload),
        )
    )


@router.post("/orders/{order_id}/outbound/{location}")
def confirm_outbound(
    order_id: int, location: str, payload: OutboundPayload, request: Request
) -> dict[str, Any]:
    """仓管按批准单所列库位实际出库，分库扣账并校验保留余量。"""
    return _run(
        lambda: voucher_service.confirm_outbound(
            order_id, location, request_id=_idem_key(request, payload)
        )
    )


@router.post("/orders/{order_id}/returns")
def register_return(order_id: int, payload: ReturnPayload, request: Request) -> dict[str, Any]:
    """从批准单详情页登记还书，沿原批准单原库位行对账并记录归还位置。"""
    return _run(
        lambda: voucher_service.register_return(
            order_id,
            payload.location,
            return_qty=payload.return_qty,
            return_place=payload.return_place,
            request_id=_idem_key(request, payload),
        )
    )


@router.post("/orders/{order_id}/prints")
def register_print(order_id: int, payload: PrintPayload) -> dict[str, Any]:
    return _run(lambda: voucher_service.register_print(order_id, payload.serial))


@router.post("/orders/{order_id}/reassign")
def reassign(order_id: int, payload: ReassignPayload) -> dict[str, Any]:
    """改派只换责任归属；历史打印凭证与已签领/归还台账不作废。"""
    return _run(
        lambda: voucher_service.reassign(
            order_id, applicant=payload.applicant, district=payload.district
        )
    )
