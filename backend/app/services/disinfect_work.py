"""消毒灭源领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DisinfectWorkService(BaseModuleService):
    MODULE = "disinfect_work"
    ENTITY = "消毒记录"
    OPERATION_TERM = "安排消毒"
    ACTION_HOLD = None
    LIST_FIELDS = ["消毒对象", "消毒范围", "消毒药剂", "消毒方式", "消毒频次", "操作人", "消毒日期", "备注说明"]
    REQUIRED_FIELDS = ["消毒对象", "消毒范围", "消毒药剂"]
    STATUS_ORDER = ["待消毒", "已消毒", "需重复消毒", "已完成"]
    ACTION_RULES = {"安排消毒": "已消毒", "执行消毒": "需重复消毒", "重复消毒": "已完成", "完成消毒": "待消毒"}
    NEGATIVE_ACTIONS = []
