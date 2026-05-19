"""
action_node.py —— Terminal / Action 节点（规则触发终点）
  1. 接收 Token 而不是裸 fact
  2. 按严重程度分级存储触发记录
  3. 支持早停策略（发现 CRITICAL 级别立刻标记）
"""
from __future__ import annotations
from typing import Callable, Any, Optional
from .node import Node
from .token import Token, Severity


class ActionNode(Node):
    """
    Terminal 节点。
    所有条件满足后，规则在这里"触发"，生成最终审核结论。
    """

    def __init__(self, rule_name: str, priority: int = 0):
        super().__init__(label=f"terminal:{rule_name}")
        self.rule_name = rule_name
        self.priority = priority
        self.fired_tokens: list[Token] = []      # 本轮触发的所有 Token
        self.has_critical: bool = False          # 是否存在一票否决项

    def activate(self, fact: Any, token: Optional[Token] = None, **kwargs):
        """接收 Token，记录触发"""
        self.activation_count += 1
        if token:
            self.fired_tokens.append(token)
            if token.severity.value == "critical":
                self.has_critical = True
        else:
            # 兼容没有 Token 的简单调用
            from .token import Token, Severity as _Sev
            t = Token(
                fact=fact,
                rule_name=self.rule_name,
                reason=f"规则 {self.rule_name} 触发",
                severity=_Sev.MEDIUM,
                confidence=1.0,
                source="",
            )
            self.fired_tokens.append(t)

    @property
    def _pending_tokens(self) -> list[Token]:
        """引擎早停检测用的只读视图（不消费 token）"""
        return self.fired_tokens

    def collect_and_reset(self) -> list[Token]:
        """收集本次触发结果并重置（供 Agenda 调用）"""
        if not self.fired_tokens:
            return []
        result = self.fired_tokens
        self.fired_tokens = []
        self.has_critical = False
        return result

    def __repr__(self):
        return f"ActionNode(rule={self.rule_name}, fired={len(self.fired_tokens)})"
