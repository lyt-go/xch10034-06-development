"""扑杀处置领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CullDisposalService(BaseModuleService):
    MODULE = "cull_disposal"
    ENTITY = "处置档案"
    OPERATION_TERM = "下达处置"
    ACTION_HOLD = None
    LIST_FIELDS = ["关联疫情", "扑杀畜种", "扑杀数量", "处置方式", "消毒措施", "负责人", "处置日期", "备注说明"]
    REQUIRED_FIELDS = ["关联疫情", "扑杀畜种", "扑杀数量"]
    STATUS_ORDER = ["待处置", "处置中", "已完成", "已验收"]
    ACTION_RULES = {"下达处置": "处置中", "开始处置": "已完成", "完成处置": "已验收", "验收确认": "待处置"}
    NEGATIVE_ACTIONS = []
