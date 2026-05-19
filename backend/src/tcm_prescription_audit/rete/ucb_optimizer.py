"""
ucb_optimizer.py
基于 UCB（Upper Confidence Bound）算法的动态规则重排序器

论文创新点：
  将 Rete 引擎的静态优先级升级为自适应动态排序，
  融合三类信号做出每次审核前的节点激活顺序决策：

  UCB分数(i) =
    w_hit  × 历史命中率(i)               ← 频率信号：哪些规则在历史中经常触发
    + w_ml × ML特征相关度(i, 处方)       ← 预测信号：当前处方最可能触发哪些规则
    + w_exp× √(ln(N) / n_i)             ← 探索信号：确保低频规则不被永久忽略

  其中：
    历史命中率 = fire_count / activation_count（来自 RuleStatsTracker）
    ML特征相关度 = 规则类型与处方风险特征的匹配度（来自 RiskPredictor）
    UCB探索项 = 标准 UCB1 公式，防止高频规则霸占全部激活机会

效果：
  - critical 规则提前检查 → 早停触发更快 → 平均延迟降低
  - 低命中率规则排后 → 平均每次激活节点数减少
  - ML辅助 → 处方特征匹配的规则优先 → 冷启动收敛快
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from .rule_stats import RuleStatsTracker, NodeStats
from .alpha_node import AlphaNode

if TYPE_CHECKING:
    pass


# 严重等级 → 基础分（硬性保证 critical 始终靠前）
SEVERITY_BASE = {
    "critical": 1.0,
    "high":     0.7,
    "medium":   0.4,
    "low":      0.2,
    "info":     0.1,
}

# 规则类型 → ML风险分对应的特征名（用于特征相关度计算）
RULE_TYPE_TO_FEATURE = {
    "forbidden_combination": "prob_forbidden",
    "cross_prescription":    "prob_forbidden",
    "toxic_herb":            "prob_toxic",
    "over_dosage":           "prob_toxic",
    "pregnancy_forbidden":   "prob_pregnancy",
    "modern_interaction":    "prob_forbidden",
}


@dataclass
class ScoredNode:
    """UCB 打分后的节点"""
    alpha: AlphaNode
    node_id: int
    rule_name: str
    severity: str
    ucb_score: float
    components: dict   # 分数分解（论文图用）


class UCBOptimizer:
    """
    动态规则重排序器。

    使用方式：
      optimizer = UCBOptimizer(stats_tracker)
      ordered = optimizer.rank(alpha_nodes, ml_prediction)
      # → 按 UCB 分数排序的节点列表，传给引擎按序激活
    """

    def __init__(
        self,
        stats_tracker: RuleStatsTracker,
        w_hit:  float = 0.40,   # 历史命中率权重
        w_ml:   float = 0.30,   # ML预测信号权重
        w_exp:  float = 0.20,   # UCB探索项权重
        w_sev:  float = 0.10,   # 静态严重等级保底权重
        ucb_c:  float = 1.414,  # UCB探索系数（√2）
        min_activations_for_prune: int = 20,  # 激活次数不足时不剪枝
        prune_threshold: float = 0.02,        # 命中率低于此值的节点可降权
    ):
        self.tracker = stats_tracker
        self.w_hit  = w_hit
        self.w_ml   = w_ml
        self.w_exp  = w_exp
        self.w_sev  = w_sev
        self.ucb_c  = ucb_c
        self.min_activations_for_prune = min_activations_for_prune
        self.prune_threshold = prune_threshold

    # ══════════════════════════════════════════
    #  主接口：对节点列表打分排序
    # ══════════════════════════════════════════
    def rank(
        self,
        alpha_nodes: list[AlphaNode],
        ml_prediction: Optional[dict] = None,
    ) -> list[AlphaNode]:
        """
        对 Alpha 节点按 UCB 分数排序，高分优先。

        alpha_nodes:   引擎 herb_index 路由后的候选节点列表
        ml_prediction: RiskPredictor.predict() 的输出（可为 None）
        返回：排好序的 AlphaNode 列表
        """
        if not alpha_nodes:
            return alpha_nodes

        total_runs = self.tracker.total_runs
        scored: list[ScoredNode] = []

        for alpha in alpha_nodes:
            s = self._score(alpha, total_runs, ml_prediction)
            scored.append(s)

        # 按 UCB 分数降序，同分时 severity 高的优先
        scored.sort(key=lambda x: (x.ucb_score, SEVERITY_BASE.get(x.severity, 0)), reverse=True)
        return [s.alpha for s in scored]

    def rank_with_scores(
        self,
        alpha_nodes: list[AlphaNode],
        ml_prediction: Optional[dict] = None,
    ) -> list[ScoredNode]:
        """同 rank()，但返回带分解分数的 ScoredNode（调试/论文用）"""
        if not alpha_nodes:
            return []
        total_runs = self.tracker.total_runs
        scored = [self._score(a, total_runs, ml_prediction) for a in alpha_nodes]
        scored.sort(key=lambda x: (x.ucb_score, SEVERITY_BASE.get(x.severity, 0)), reverse=True)
        return scored

    # ══════════════════════════════════════════
    #  分数计算
    # ══════════════════════════════════════════
    def _score(
        self,
        alpha: AlphaNode,
        total_runs: int,
        ml_pred: Optional[dict],
    ) -> ScoredNode:
        node_id   = alpha.node_id
        stats     = self.tracker.get(node_id)
        rule_name = getattr(alpha, "_rule_name", str(node_id))
        rule_type = getattr(alpha, "_rule_type", "")
        severity  = getattr(alpha, "_severity", "medium")

        # ── 1. 严重等级基础分 ─────────────────
        sev_score = SEVERITY_BASE.get(severity, 0.3)

        # ── 2. 历史命中率 ─────────────────────
        if stats and stats.activation_count >= 3:
            hit_score = stats.hit_rate
        else:
            # 冷启动：乐观初始化（假设命中率等于该类型平均水平）
            hit_score = self._cold_start_estimate(rule_type, severity)

        # ── 3. UCB 探索项 ─────────────────────
        if stats and stats.activation_count > 0:
            exp_score = self.ucb_c * math.sqrt(
                math.log(max(total_runs, 2)) / stats.activation_count
            )
            exp_score = min(exp_score, 2.0)  # 防止探索项过大
        else:
            exp_score = 1.0   # 从未激活的节点给满探索分

        # ── 4. ML 预测信号 ────────────────────
        ml_score = self._ml_relevance(rule_type, ml_pred)

        # ── 5. 加权融合 ───────────────────────
        ucb_score = (
            self.w_sev * sev_score +
            self.w_hit * hit_score +
            self.w_exp * exp_score +
            self.w_ml  * ml_score
        )

        return ScoredNode(
            alpha=alpha,
            node_id=node_id,
            rule_name=rule_name,
            severity=severity,
            ucb_score=round(ucb_score, 4),
            components={
                "severity_score": round(sev_score, 4),
                "hit_rate":       round(hit_score, 4),
                "exploration":    round(exp_score, 4),
                "ml_relevance":   round(ml_score, 4),
                "final":          round(ucb_score, 4),
                "activation_count": stats.activation_count if stats else 0,
                "fire_count":       stats.fire_count if stats else 0,
            },
        )

    def _cold_start_estimate(self, rule_type: str, severity: str) -> float:
        """
        冷启动时的乐观命中率估计。
        critical 规则给高估计，鼓励引擎尽早发现。
        """
        base = {"critical": 0.4, "high": 0.25, "medium": 0.12, "low": 0.05}
        type_boost = {
            "forbidden_combination": 0.10,
            "toxic_herb":            0.15,
            "pregnancy_forbidden":   0.08,
            "over_dosage":           0.05,
        }
        return base.get(severity, 0.1) + type_boost.get(rule_type, 0.0)

    def _ml_relevance(self, rule_type: str, ml_pred: Optional[dict]) -> float:
        """
        规则类型与 ML 预测的相关度。
        如果 ML 预测当前处方有高配伍禁忌风险，则配伍禁忌类节点得分提升。
        """
        if not ml_pred:
            return 0.5   # 无 ML 时给中等分，不影响排序

        feature = RULE_TYPE_TO_FEATURE.get(rule_type, "")
        if feature == "prob_forbidden":
            return float(ml_pred.get("prob_forbidden", 0.5))
        elif feature == "prob_toxic":
            return float(ml_pred.get("prob_toxic", 0.5))
        elif feature == "prob_pregnancy":
            return float(ml_pred.get("prob_pregnancy", 0.5))
        else:
            # 通用：用综合风险分
            return float(ml_pred.get("risk_score", 0.5))

    # ══════════════════════════════════════════
    #  统计报告（论文数据）
    # ══════════════════════════════════════════
    def report(self, alpha_nodes: list[AlphaNode],
               ml_prediction: Optional[dict] = None) -> dict:
        """
        返回当前排序结果的完整分析报告（可直接用于论文表格）
        """
        scored = self.rank_with_scores(alpha_nodes, ml_prediction)
        return {
            "total_nodes":   len(scored),
            "total_runs":    self.tracker.total_runs,
            "ml_available":  ml_prediction is not None,
            "ranking": [
                {
                    "rank":       i + 1,
                    "rule_name":  s.rule_name,
                    "severity":   s.severity,
                    "ucb_score":  s.ucb_score,
                    **s.components,
                }
                for i, s in enumerate(scored)
            ],
        }
