"""风险评估领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RiskAssessmentService(BaseModuleService):
    MODULE = "risk_assessment"
    ENTITY = "评估报告"
    OPERATION_TERM = "开始评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["评估对象", "评估病种", "风险因素", "风险等级", "管控建议", "评估人", "评估日期", "备注说明"]
    REQUIRED_FIELDS = ["评估对象", "评估病种", "风险因素"]
    STATUS_ORDER = ["待评估", "评估中", "已完成", "已采纳", "需更新"]
    ACTION_RULES = {"开始评估": "评估中", "完成报告": "已完成", "建议采纳": "已采纳", "更新评估": "需更新"}
    NEGATIVE_ACTIONS = []
