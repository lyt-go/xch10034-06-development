"""免疫记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ImmunityRecordService(BaseModuleService):
    MODULE = "immunity_record"
    ENTITY = "免疫档案"
    OPERATION_TERM = "安排免疫"
    ACTION_HOLD = None
    LIST_FIELDS = ["关联场户", "畜种", "疫苗名称", "免疫数量", "免疫方式", "防疫员", "免疫日期", "备注说明"]
    REQUIRED_FIELDS = ["关联场户", "畜种", "疫苗名称"]
    STATUS_ORDER = ["待免疫", "已免疫", "免疫合格", "需补免"]
    ACTION_RULES = {"安排免疫": "已免疫", "确认免疫": "免疫合格", "抗体检测": "需补免", "安排补免": "待免疫"}
    NEGATIVE_ACTIONS = []
