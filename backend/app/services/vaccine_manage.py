"""疫苗管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VaccineManageService(BaseModuleService):
    MODULE = "vaccine_manage"
    ENTITY = "疫苗档案"
    OPERATION_TERM = "接收登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["疫苗名称", "疫苗类型", "生产厂家", "批号", "有效期", "接收数量", "管理员", "备注说明"]
    REQUIRED_FIELDS = ["疫苗名称", "疫苗类型", "生产厂家"]
    STATUS_ORDER = ["待接收", "已接收", "已分发", "已过期", "已报废"]
    ACTION_RULES = {"接收登记": "已接收", "分发登记": "已分发", "过期标记": "已过期", "报废处置": "已报废"}
    NEGATIVE_ACTIONS = []
