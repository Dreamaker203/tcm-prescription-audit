"""
token.py —— 可解释推理链的核心数据结构

原版问题：没有 Token，只有字符串 warning，无法追溯推理过程。
升级：每个 Token 携带完整推理链，支持生成审核报告。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum


class Severity(str, Enum):
    """严重程度分级，对应中医规则的优先级层次"""
    CRITICAL = "critical"   # P0：毒性/绝对禁忌，一票否决
    HIGH     = "high"       # P1：妊娠禁忌、十八反
    MEDIUM   = "medium"     # P2：十九畏、超剂量
    LOW      = "low"        # P3：剂量偏高建议
    INFO     = "info"       # P4：君臣佐使软性提示


@dataclass
class Token:
    """
    推理链节点。
    用链表结构存储推理路径：每个 Token 指向父 Token，
    从 terminal 追溯到 root 即可还原完整推理过程。
    """
    fact: Any                          # 触发本节点的事实
    rule_name: str                     # 触发的规则名称
    reason: str                        # 人类可读的原因
    severity: Severity                 # 严重程度
    confidence: float                  # 置信度 0.0~1.0
    source: str                        # 知识来源（如"《中国药典》2020版"）
    suggestion: str = ""               # 改进建议
    parent: Optional[Token] = field(default=None, repr=False)  # 父 Token（推理链）

    def trace(self) -> list[Token]:
        """返回从 root 到当前节点的完整推理链"""
        chain, node = [], self
        while node:
            chain.append(node)
            node = node.parent
        return list(reversed(chain))

    def to_dict(self) -> dict:
        return {
            "rule":       self.rule_name,
            "reason":     self.reason,
            "severity":   self.severity.value,
            "confidence": self.confidence,
            "source":     self.source,
            "suggestion": self.suggestion,
            "trace":      [t.reason for t in self.trace()],
        }
