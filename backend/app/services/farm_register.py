"""养殖场登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FarmRegisterService(BaseModuleService):
    MODULE = "farm_register"
    ENTITY = "场户档案"
    OPERATION_TERM = "确认登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["场户编号", "场户名称", "所在区域", "养殖畜种", "存栏数量", "负责人", "登记日期", "备注说明"]
    REQUIRED_FIELDS = ["场户编号", "场户名称", "所在区域"]
    STATUS_ORDER = ["待登记", "已登记", "正常运营", "暂停运营", "已注销"]
    ACTION_RULES = {"确认登记": "已登记", "标记运营": "正常运营", "暂停运营": "暂停运营", "注销场户": "已注销"}
    NEGATIVE_ACTIONS = []
