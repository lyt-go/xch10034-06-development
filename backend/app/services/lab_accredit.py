"""实验室认证领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LabAccreditService(BaseModuleService):
    MODULE = "lab_accredit"
    ENTITY = "认证档案"
    OPERATION_TERM = "提交申请"
    ACTION_HOLD = None
    LIST_FIELDS = ["实验室名称", "认证项目", "认证机构", "认证标准", "认证状态", "负责人", "认证日期", "备注说明"]
    REQUIRED_FIELDS = ["实验室名称", "认证项目", "认证机构"]
    STATUS_ORDER = ["待认证", "已申请", "已通过", "整改中", "已失效"]
    ACTION_RULES = {"提交申请": "已申请", "通过评审": "已通过", "整改处理": "整改中", "换证申请": "已失效"}
    NEGATIVE_ACTIONS = []
