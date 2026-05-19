"""
rule_stats.py
规则触发统计器

职责：
  - 记录每个 Alpha 节点在历史审核中的激活次数、命中次数
  - 支持持久化（JSON）保证重启后统计不丢失
  - 提供给 UCBOptimizer 所需的统计量

数据结构（每个节点）：
  activation_count : 被激活（检查）的总次数
  fire_count       : 实际命中（条件为真）的次数
  hit_rate         : fire_count / max(activation_count, 1)
  last_fire_run    : 最近一次命中是第几次审核（用于时间衰减）
"""
from __future__ import annotations
import json
import math
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class NodeStats:
    """单个 Alpha 节点的历史统计"""
    node_id: int
    rule_name: str
    rule_type: str          # forbidden_combination / toxic_herb / pregnancy_forbidden 等
    severity: str           # critical / high / medium / low
    priority: int           # 规则声明的静态优先级

    activation_count: int = 0   # 被激活（参与检查）的次数
    fire_count: int = 0         # 实际命中（触发告警）的次数
    total_runs_snapshot: int = 0  # 上次更新时引擎总运行次数（用于 UCB 探索项）

    @property
    def hit_rate(self) -> float:
        """历史命中率 ∈ [0, 1]"""
        return self.fire_count / max(self.activation_count, 1)

    @property
    def miss_rate(self) -> float:
        return 1.0 - self.hit_rate

    def ucb_exploration(self, total_runs: int, c: float = 1.414) -> float:
        """
        UCB 探索项：c × √(ln(N) / n_i)
        N = 总审核次数，n_i = 本节点激活次数
        未激活过的节点返回 inf（确保至少激活一次）
        """
        if self.activation_count == 0:
            return float("inf")
        if total_runs <= 1:
            return c
        return c * math.sqrt(math.log(total_runs) / self.activation_count)

    def to_dict(self) -> dict:
        return {
            "node_id":          self.node_id,
            "rule_name":        self.rule_name,
            "rule_type":        self.rule_type,
            "severity":         self.severity,
            "priority":         self.priority,
            "activation_count": self.activation_count,
            "fire_count":       self.fire_count,
            "hit_rate":         round(self.hit_rate, 4),
        }


class RuleStatsTracker:
    """
    所有节点的统计汇总管理器。
    线程安全考虑：目前单线程，如需并发扩展请加锁。
    """

    DEFAULT_PATH = Path(__file__).parent.parent / "models" / "rule_stats.json"

    def __init__(self, persist_path: Optional[str] = None):
        self._path = Path(persist_path) if persist_path else self.DEFAULT_PATH
        self._stats: dict[int, NodeStats] = {}   # node_id → NodeStats
        self._total_runs: int = 0                 # 引擎总审核次数
        self._load()

    # ══════════════════════════════════════════
    #  注册节点
    # ══════════════════════════════════════════
    def register(self, node_id: int, rule_name: str, rule_type: str,
                 severity: str, priority: int):
        """编译阶段注册节点，如果已有历史统计则保留"""
        if node_id not in self._stats:
            self._stats[node_id] = NodeStats(
                node_id=node_id,
                rule_name=rule_name,
                rule_type=rule_type,
                severity=severity,
                priority=priority,
            )
        else:
            # 更新静态元信息（规则可能被修改）
            s = self._stats[node_id]
            s.rule_name = rule_name
            s.rule_type = rule_type
            s.severity  = severity
            s.priority  = priority

    # ══════════════════════════════════════════
    #  运行时更新
    # ══════════════════════════════════════════
    def record_activation(self, node_id: int):
        """记录节点被激活（无论是否命中）"""
        if node_id in self._stats:
            self._stats[node_id].activation_count += 1

    def record_fire(self, node_id: int):
        """记录节点命中（条件为真，产生告警）"""
        if node_id in self._stats:
            self._stats[node_id].fire_count += 1
            self._stats[node_id].total_runs_snapshot = self._total_runs

    def increment_run(self):
        """每次完整审核后调用，累加总审核次数"""
        self._total_runs += 1

    # ══════════════════════════════════════════
    #  查询
    # ══════════════════════════════════════════
    def get(self, node_id: int) -> Optional[NodeStats]:
        return self._stats.get(node_id)

    def get_all(self) -> list[NodeStats]:
        return list(self._stats.values())

    @property
    def total_runs(self) -> int:
        return self._total_runs

    def summary(self) -> dict:
        """返回统计摘要（论文数据用）"""
        stats = list(self._stats.values())
        fired = [s for s in stats if s.fire_count > 0]
        return {
            "total_runs":      self._total_runs,
            "total_nodes":     len(stats),
            "ever_fired":      len(fired),
            "never_fired":     len(stats) - len(fired),
            "top_fired": sorted(
                [s.to_dict() for s in stats],
                key=lambda x: x["fire_count"], reverse=True
            )[:10],
        }

    # ══════════════════════════════════════════
    #  持久化
    # ══════════════════════════════════════════
    def save(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "total_runs": self._total_runs,
            "stats": {str(k): asdict(v) for k, v in self._stats.items()},
        }
        self._path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _load(self):
        if not self._path.exists():
            return
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            self._total_runs = payload.get("total_runs", 0)
            for k, v in payload.get("stats", {}).items():
                ns = NodeStats(**v)
                self._stats[ns.node_id] = ns
        except Exception as e:
            print(f"[RuleStatsTracker] 加载统计文件失败: {e}，将重新计数")
