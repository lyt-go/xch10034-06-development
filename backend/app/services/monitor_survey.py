"""流行病学调查领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MonitorSurveyService(BaseModuleService):
    MODULE = "monitor_survey"
    ENTITY = "流调档案"
    OPERATION_TERM = "制定方案"
    ACTION_HOLD = None
    LIST_FIELDS = ["调查病种", "调查区域", "调查户数", "采样数量", "阳性数量", "调查人", "调查日期", "备注说明"]
    REQUIRED_FIELDS = ["调查病种", "调查区域", "调查户数"]
    STATUS_ORDER = ["待调查", "调查中", "已完成", "已分析", "需复查"]
    ACTION_RULES = {"制定方案": "调查中", "开展调查": "已完成", "数据分析": "已分析", "复查确认": "需复查"}
    NEGATIVE_ACTIONS = []
