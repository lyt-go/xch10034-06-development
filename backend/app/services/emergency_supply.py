"""应急物资领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EmergencySupplyService(BaseModuleService):
    MODULE = "emergency_supply"
    ENTITY = "物资档案"
    OPERATION_TERM = "入库登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["物资名称", "物资类型", "数量", "存放地点", "保质期", "责任人", "登记日期", "备注说明"]
    REQUIRED_FIELDS = ["物资名称", "物资类型", "数量"]
    STATUS_ORDER = ["充足", "不足", "已调配", "已过期", "已消耗"]
    ACTION_RULES = {"入库登记": "充足", "调配登记": "不足", "过期处置": "已调配", "消耗登记": "已过期"}
    NEGATIVE_ACTIONS = []
