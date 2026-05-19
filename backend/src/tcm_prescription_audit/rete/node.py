"""
node.py —— 所有节点的基类
提供统一基类，支持节点ID、类型标识、激活统计（用于性能分析）。
"""
from abc import ABC, abstractmethod
from typing import Any


class Node(ABC):
    """Rete 网络节点基类"""

    _id_counter = 0

    def __init__(self, label: str = ""):
        Node._id_counter += 1
        self.node_id: int = Node._id_counter
        self.label: str = label
        self.activation_count: int = 0   # 激活次数，用于统计热点节点

    @abstractmethod
    def activate(self, fact: Any, **kwargs):
        pass

    def __repr__(self):
        return f"{self.__class__.__name__}(id={self.node_id}, label={self.label!r})"
