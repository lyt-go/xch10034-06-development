"""疫情报告领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class OutbreakReportService(BaseModuleService):
    MODULE = "outbreak_report"
    ENTITY = "疫情档案"
    OPERATION_TERM = "接报登记"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告来源", "疑似病种", "发生场户", "发病数量", "死亡数量", "报告人", "报告日期", "备注说明"]
    REQUIRED_FIELDS = ["报告来源", "疑似病种", "发生场户"]
    STATUS_ORDER = ["新接报", "核实中", "已确诊", "已排除", "误报"]
    ACTION_RULES = {"接报登记": "核实中", "现场核实": "已确诊", "确诊登记": "已排除", "排除疫情": "误报"}
    NEGATIVE_ACTIONS = []
