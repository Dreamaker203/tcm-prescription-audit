"""
working_memory.py —— 工作内存
  1. 支持 retract_fact（撤回事实），完善 Rete 增量更新语义
  2. 按事实类型建立索引，O(1) 按类型查找
  3. 防重复断言
"""
from __future__ import annotations
from collections import defaultdict
from typing import Any, Optional


class WorkingMemory:
    """
    Rete 引擎的工作内存。
    存储当前所有"已知事实"，支持增量 assert / retract。
    """

    def __init__(self):
        self._facts: list[dict] = []
        # 按 fact_type 建立索引，加速 Alpha 层过滤
        self._index: dict[str, list[dict]] = defaultdict(list)

    def assert_fact(self, fact: dict) -> bool:
        """
        断言一个事实。
        返回 True 表示新增成功，False 表示已存在（防重复）。
        """
        if fact in self._facts:
            return False
        self._facts.append(fact)
        fact_type = fact.get("type", "unknown")
        self._index[fact_type].append(fact)
        return True

    def retract_fact(self, fact: dict) -> bool:
        """
        撤回一个事实（原版完全缺失）。
        用于处方修改后更新审核状态。
        """
        if fact not in self._facts:
            return False
        self._facts.remove(fact)
        fact_type = fact.get("type", "unknown")
        if fact in self._index[fact_type]:
            self._index[fact_type].remove(fact)
        return True

    def get_facts(self, fact_type: Optional[str] = None) -> list[dict]:
        """获取事实，可按类型过滤"""
        if fact_type:
            return self._index.get(fact_type, [])
        return self._facts.copy()

    def clear(self):
        self._facts.clear()
        self._index.clear()

    def __len__(self):
        return len(self._facts)

    def __repr__(self):
        return f"WorkingMemory(facts={len(self._facts)}, types={list(self._index.keys())})"
