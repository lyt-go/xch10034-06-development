"""抗体检测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AntibodyTestService(BaseModuleService):
    MODULE = "antibody_test"
    ENTITY = "检测报告"
    OPERATION_TERM = "采样送检"
    ACTION_HOLD = None
    LIST_FIELDS = ["关联场户", "样品编号", "检测病种", "检测方法", "抗体效价", "判定结论", "检测日期", "备注说明"]
    REQUIRED_FIELDS = ["关联场户", "样品编号", "检测病种"]
    STATUS_ORDER = ["待检测", "检测中", "合格", "不合格", "需重检"]
    ACTION_RULES = {"采样送检": "检测中", "开始检测": "合格", "判定合格": "不合格", "判定不合格": "需重检"}
    NEGATIVE_ACTIONS = []
