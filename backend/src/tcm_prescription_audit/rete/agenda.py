"""
agenda.py —— 议程（规则触发调度器）
  1. 按 Severity 分桶存储，保证高优先级先处理
  2. 支持早停：CRITICAL 级别触发后可选择不再处理低优先级
  3. fire() 返回结构化结果，包含分级统计
"""
from __future__ import annotations
from collections import defaultdict
from typing import Optional
from .token import Token, Severity


# 严重程度 → 数字优先级（越大越先处理）
SEVERITY_ORDER = {
    Severity.CRITICAL: 100,
    Severity.HIGH:     80,
    Severity.MEDIUM:   50,
    Severity.LOW:      20,
    Severity.INFO:     5,
}


class Agenda:
    """
    规则触发调度器。
    维护一个按严重程度分桶的激活队列，
    支持优先级触发和 CRITICAL 早停。
    """

    def __init__(self, early_stop_on_critical: bool = True):
        self.early_stop_on_critical = early_stop_on_critical
        self._buckets: dict[Severity, list[Token]] = defaultdict(list)

    def add(self, token: Optional[Token]):
        """将触发的 Token 加入对应优先级桶"""
        if token is None:
            return
        self._buckets[token.severity].append(token)

    def add_many(self, tokens: list[Token]):
        for t in tokens:
            self.add(t)

    # 预计算排好序的严重程度列表，避免每次 fire() 重复排序
    _SORTED_SEVERITIES = sorted(SEVERITY_ORDER, key=lambda s: SEVERITY_ORDER[s], reverse=True)

    def fire(self) -> dict:
        """
        按优先级顺序触发所有激活项。
        返回结构化审核结果。
        """
        results: list[Token] = []
        has_critical = False

        for severity in self._SORTED_SEVERITIES:
            bucket = self._buckets.get(severity, [])
            if not bucket:
                continue
            results.extend(bucket)
            if severity == Severity.CRITICAL:
                has_critical = True
                if self.early_stop_on_critical:
                    break   # 一票否决：发现致命禁忌，不再检查低优先级

        self._buckets.clear()

        passed = len(results) == 0
        return {
            "passed":       passed,
            "status":       "ok" if passed else ("critical" if has_critical else "warning"),
            "total_issues": len(results),
            "issues":       [t.to_dict() for t in results],
            "summary":      self._summarize(results),
        }

    def _summarize(self, tokens: list[Token]) -> str:
        if not tokens:
            return "处方审核通过，未发现问题。"
        counts = defaultdict(int)
        for t in tokens:
            counts[t.severity.value] += 1
        parts = [f"{v}个{k}级问题" for k, v in counts.items()]
        return f"发现 {', '.join(parts)}，请及时处理。"

    def is_empty(self) -> bool:
        return all(len(v) == 0 for v in self._buckets.values())
