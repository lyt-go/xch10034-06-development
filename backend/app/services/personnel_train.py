"""人员培训领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PersonnelTrainService(BaseModuleService):
    MODULE = "personnel_train"
    ENTITY = "培训记录"
    OPERATION_TERM = "组织培训"
    ACTION_HOLD = None
    LIST_FIELDS = ["培训主题", "培训对象", "培训讲师", "培训内容", "培训时长", "考核结果", "培训日期", "备注说明"]
    REQUIRED_FIELDS = ["培训主题", "培训对象", "培训讲师"]
    STATUS_ORDER = ["待培训", "培训中", "已完成", "考核通过", "需补训"]
    ACTION_RULES = {"组织培训": "培训中", "开展培训": "已完成", "考核评分": "考核通过", "安排补训": "需补训"}
    NEGATIVE_ACTIONS = []
