"""跨境联防领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CrossBorderService(BaseModuleService):
    MODULE = "cross_border"
    ENTITY = "联防档案"
    OPERATION_TERM = "发起协调"
    ACTION_HOLD = None
    LIST_FIELDS = ["联防区域", "参与单位", "联防措施", "信息共享", "联合行动", "负责人", "登记日期", "备注说明"]
    REQUIRED_FIELDS = ["联防区域", "参与单位", "联防措施"]
    STATUS_ORDER = ["待协调", "已协调", "联动中", "已结束"]
    ACTION_RULES = {"发起协调": "已协调", "达成协议": "联动中", "联动实施": "已结束", "结束联动": "待协调"}
    NEGATIVE_ACTIONS = []
