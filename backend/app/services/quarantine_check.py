"""检疫监督领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class QuarantineCheckService(BaseModuleService):
    MODULE = "quarantine_check"
    ENTITY = "检疫档案"
    OPERATION_TERM = "开始检疫"
    ACTION_HOLD = None
    LIST_FIELDS = ["检疫对象", "检疫畜种", "检疫数量", "检疫结果", "检疫地点", "检疫员", "检疫日期", "备注说明"]
    REQUIRED_FIELDS = ["检疫对象", "检疫畜种", "检疫数量"]
    STATUS_ORDER = ["待检疫", "检疫中", "合格放行", "不合格处理", "补检"]
    ACTION_RULES = {"开始检疫": "检疫中", "合格放行": "合格放行", "不合格处理": "不合格处理", "安排补检": "补检"}
    NEGATIVE_ACTIONS = []
