"""疫区划定领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EpidemicZoneService(BaseModuleService):
    MODULE = "epidemic_zone"
    ENTITY = "疫区档案"
    OPERATION_TERM = "划定区域"
    ACTION_HOLD = None
    LIST_FIELDS = ["关联疫情", "疫点范围", "疫区范围", "受威胁区", "封锁措施", "划定人", "划定日期", "备注说明"]
    REQUIRED_FIELDS = ["关联疫情", "疫点范围", "疫区范围"]
    STATUS_ORDER = ["待划定", "已划定", "封锁中", "已解封"]
    ACTION_RULES = {"划定区域": "已划定", "实施封锁": "封锁中", "监测运行": "已解封", "解除封锁": "待划定"}
    NEGATIVE_ACTIONS = []
