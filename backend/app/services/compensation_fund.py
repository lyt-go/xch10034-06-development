"""扑杀补偿领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CompensationFundService(BaseModuleService):
    MODULE = "compensation_fund"
    ENTITY = "补偿档案"
    OPERATION_TERM = "损失核算"
    ACTION_HOLD = None
    LIST_FIELDS = ["关联疫情", "补偿对象", "扑杀数量", "补偿标准", "补偿金额", "经办人", "登记日期", "备注说明"]
    REQUIRED_FIELDS = ["关联疫情", "补偿对象", "扑杀数量"]
    STATUS_ORDER = ["待核算", "已核算", "已公示", "已发放", "有异议"]
    ACTION_RULES = {"损失核算": "已核算", "公示确认": "已公示", "发放补偿": "已发放", "处理异议": "有异议"}
    NEGATIVE_ACTIONS = []
