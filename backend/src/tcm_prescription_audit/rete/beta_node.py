"""
beta_node.py —— Beta 节点（多条件 Join 层）
  1. BetaNode 接收来自 AlphaNode 的"已通过事实"，只做跨条件 Join
  2. 生成带推理链的 ExplainableToken
  3. 支持左右两侧内存（left_memory: 已有部分匹配, right_memory: 新进事实）
  4. join_test 支持自定义跨事实约束（如"必须是同一患者"）
"""
from __future__ import annotations
from typing import Callable, Any, Optional
from .node import Node
from .token import Token, Severity


class BetaNode(Node):
    """
    多条件 Join 节点。
    left_memory: 存储上游传来的部分匹配 Token
    right_memory: 存储本层新加入的事实
    当两侧都有匹配时，生成新 Token 向下传播。
    """

    def __init__(
        self,
        rule_name: str,
        join_test: Optional[Callable[[Any, Any], bool]] = None,
        rule_meta: Optional[dict] = None,
    ):
        super().__init__(label=rule_name)
        self.rule_name = rule_name
        self.join_test = join_test or (lambda left, right: True)
        self.rule_meta = rule_meta or {}       # 规则元信息：severity, source, etc.
        self.left_memory: list[Token] = []     # 部分匹配的 Token 链
        self.right_memory: list[Any] = []      # 新事实
        self.children: list[Node] = []         # 下游节点（更深的 Beta 或 Terminal）

    def activate_left(self, token: Token):
        """左侧激活：上游 Beta 传来部分匹配 Token"""
        self.activation_count += 1
        self.left_memory.append(token)
        # 尝试与已有右侧事实 join
        for right_fact in self.right_memory:
            self._try_join(token, right_fact)

    def activate_right(self, fact: Any):
        """右侧激活：Alpha 节点传来通过测试的事实"""
        self.activation_count += 1
        self.right_memory.append(fact)
        # 尝试与已有左侧 Token join
        for token in self.left_memory:
            self._try_join(token, fact)

    def activate(self, fact: Any, **kwargs):
        """兼容 Alpha → Beta 直接连接的情况（单条件规则）"""
        token = Token(
            fact=fact,
            rule_name=self.rule_name,
            reason=self.rule_meta.get("reason_template", "条件匹配").format(fact=fact),
            severity=Severity(self.rule_meta.get("severity", "medium")),
            confidence=self.rule_meta.get("confidence", 1.0),
            source=self.rule_meta.get("source", ""),
            suggestion=self.rule_meta.get("suggestion", ""),
            parent=None,
        )
        for child in self.children:
            child.activate(fact, token=token)

    def _try_join(self, token: Token, right_fact: Any):
        """尝试将左侧 Token 与右侧事实合并"""
        if self.join_test(token.fact, right_fact):
            new_token = Token(
                fact=right_fact,
                rule_name=self.rule_name,
                reason=self.rule_meta.get("reason_template", "").format(fact=right_fact),
                severity=Severity(self.rule_meta.get("severity", "medium")),
                confidence=self.rule_meta.get("confidence", 1.0),
                source=self.rule_meta.get("source", ""),
                suggestion=self.rule_meta.get("suggestion", ""),
                parent=token,                  # ← 关键：链接到父 Token
            )
            for child in self.children:
                child.activate(right_fact, token=new_token)

    def remove_fact(self, fact: Any):
        """撤回事实，清理相关 Token"""
        self.right_memory = [f for f in self.right_memory if f != fact]
        self.left_memory = [t for t in self.left_memory if t.fact != fact]
