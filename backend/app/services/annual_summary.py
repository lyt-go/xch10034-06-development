"""年度总结领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AnnualSummaryService(BaseModuleService):
    MODULE = "annual_summary"
    ENTITY = "总结报告"
    OPERATION_TERM = "开始编制"
    ACTION_HOLD = None
    LIST_FIELDS = ["总结年份", "免疫密度", "疫情次数", "扑杀数量", "防控成效", "编制人", "编制日期", "备注说明"]
    REQUIRED_FIELDS = ["总结年份", "免疫密度", "疫情次数"]
    STATUS_ORDER = ["编制中", "已编制", "已审核", "已发布", "已归档"]
    ACTION_RULES = {"开始编制": "已编制", "完成编制": "已审核", "审核发布": "已发布", "归档备案": "已归档"}
    NEGATIVE_ACTIONS = []
