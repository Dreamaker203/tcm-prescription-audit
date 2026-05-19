"""
alpha_node.py —— Alpha 节点（单条件过滤层）
  1. memory 改用 set（O(1) 查重）
  2. 继承 Node 基类，统一接口
  3. 增加 remove_fact 支持事实撤回（原版完全没有）
  4. 增加 condition_desc 描述，用于生成可读的推理说明
"""
from __future__ import annotations
from typing import Callable, Any
from .node import Node


class AlphaNode(Node):
    """
    单条件过滤节点。
    每个 AlphaNode 只负责一个条件测试，通过的 fact 存入 memory
    并向下游 BetaNode 广播。
    """

    def __init__(self, condition: Callable[[Any], bool], condition_desc: str = ""):
        super().__init__(label=condition_desc or "alpha")
        self.condition = condition
        self.condition_desc = condition_desc    # 人类可读描述，用于推理链
        self.memory: set = set()               # 升级：O(1) 查重
        self.children: list[Node] = []         # 下游 BetaNode 列表

    def activate(self, fact: Any, **kwargs):
        """测试 fact，通过则存入 memory 并传播"""
        self.activation_count += 1
        fact_key = self._fact_key(fact)
        if self.condition(fact) and fact_key not in self.memory:
            self.memory.add(fact_key)
            for child in self.children:
                child.activate(fact)

    def remove_fact(self, fact: Any):
        """撤回事实（原版缺失）——支持处方修改后重新审核"""
        fact_key = self._fact_key(fact)
        self.memory.discard(fact_key)
        for child in self.children:
            if hasattr(child, 'remove_fact'):
                child.remove_fact(fact)

    def _fact_key(self, fact: Any) -> int:
        """用对象 id 作为 key，O(1) 且无序列化开销"""
        return id(fact)

    def __repr__(self):
        return f"AlphaNode(id={self.node_id}, desc={self.condition_desc!r}, memory_size={len(self.memory)})"
