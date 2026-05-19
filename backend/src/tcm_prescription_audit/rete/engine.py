"""
engine.py —— 改进 Rete 推理引擎（含 UCB 动态重排序）

在原有四项创新基础上新增第五项：
  ⑤ 基于 UCB 算法的动态规则重排序
     - 融合历史命中率、ML预测信号、探索项三类信号
     - 每次审核前动态调整 Alpha 节点激活顺序
     - 保留向后兼容：optimizer=None 时退化为原静态排序
"""
from __future__ import annotations
from typing import Any, Optional
from .alpha_node import AlphaNode
from .beta_node import BetaNode
from .action_node import ActionNode
from .agenda import Agenda
from .working_memory import WorkingMemory
from .token import Severity


class ReteEngine:
    """
    中医审核专用 Rete 引擎。

    网络结构：
        事实输入
           │
      ┌────┴─────┐
    Alpha-1   Alpha-2  ...   （单条件过滤，O(1) 索引）
      │           │
      └────┬──────┘
         Beta-1             （多条件 Join，生成 Token）
           │
        Terminal             （触发规则，写入 Agenda）
           │
         Agenda              （优先级调度 + 早停）
           ↑
      UCBOptimizer           （动态重排序，可选）
    """

    def __init__(self, early_stop_on_critical: bool = True):
        self.early_stop_on_critical = early_stop_on_critical
        self.working_memory = WorkingMemory()
        self.agenda = Agenda(early_stop_on_critical)

        self._alpha_nodes: list[AlphaNode] = []
        self._terminal_nodes: list[ActionNode] = []
        self._herb_index: dict[str, list[AlphaNode]] = {}
        self._global_alphas: list[AlphaNode] = []
        self._compiled = False

        # 跨处方专用
        self._beta_nodes: list = []
        self._cross_terminals: list[ActionNode] = []
        self._cross_herb_index: dict[str, list[AlphaNode]] = {}

        # UCB 动态重排序（后置注入）
        self._optimizer    = None
        self._stats_tracker = None
        self._ucb_enabled  = False

    # ══════════════════════════════════════════
    #  UCB 注入接口
    # ══════════════════════════════════════════
    def enable_ucb(self, optimizer, stats_tracker) -> "ReteEngine":
        """启用 UCB 动态重排序。编译后调用，不影响网络结构。"""
        self._optimizer     = optimizer
        self._stats_tracker = stats_tracker
        self._ucb_enabled   = True
        self._register_nodes_to_tracker()
        return self

    def _register_nodes_to_tracker(self):
        for alpha in self._alpha_nodes:
            rule_name = getattr(alpha, "_rule_name", f"node_{alpha.node_id}")
            rule_type = getattr(alpha, "_rule_type", "unknown")
            severity  = getattr(alpha, "_severity",  "medium")
            priority  = getattr(alpha, "_priority",  50)
            self._stats_tracker.register(
                alpha.node_id, rule_name, rule_type, severity, priority
            )

    # ══════════════════════════════════════════
    #  网络构建 API
    # ══════════════════════════════════════════
    def add_alpha_node(self, alpha: AlphaNode, herb_keys: list[str] = None):
        self._alpha_nodes.append(alpha)
        if herb_keys:
            for key in herb_keys:
                self._herb_index.setdefault(key, []).append(alpha)
        else:
            self._global_alphas.append(alpha)

    def add_terminal_node(self, terminal: ActionNode):
        self._terminal_nodes.append(terminal)

    def add_cross_terminal_node(self, terminal: ActionNode):
        self._cross_terminals.append(terminal)

    def add_cross_alpha_node(self, alpha: AlphaNode, herb_keys: list = None):
        self._alpha_nodes.append(alpha)
        if herb_keys:
            for key in herb_keys:
                self._cross_herb_index.setdefault(key, []).append(alpha)

    def mark_compiled(self):
        self._compiled = True

    # ══════════════════════════════════════════
    #  运行 API
    # ══════════════════════════════════════════
    def run(self, fact: dict, ml_prediction: Optional[dict] = None) -> dict:
        """
        断言事实，触发网络传播，返回审核结果。

        ml_prediction: RiskPredictor 输出（可选）
                       传入时 UCB 的 ML 信号更准确
        """
        assert self._compiled, "引擎尚未编译，请先调用 RuleCompiler.compile(engine)"

        for t in self._terminal_nodes:
            t.collect_and_reset()
        self.agenda = Agenda(self.early_stop_on_critical)
        self.working_memory.assert_fact(fact)

        # 路由候选节点
        herb_names = [h["name"] for h in fact.get("herb_items", [])]
        candidate_alphas: list[AlphaNode] = []
        seen_ids: set[int] = set()

        for herb_name in herb_names:
            for alpha in self._herb_index.get(herb_name, []):
                if alpha.node_id not in seen_ids:
                    seen_ids.add(alpha.node_id)
                    candidate_alphas.append(alpha)

        global_alphas: list[AlphaNode] = [
            a for a in self._global_alphas if a.node_id not in seen_ids
        ]

        # UCB 重排序
        if self._ucb_enabled and self._optimizer:
            candidate_alphas = self._optimizer.rank(candidate_alphas, ml_prediction)
            global_alphas    = self._optimizer.rank(global_alphas, ml_prediction)

        # 按序激活 + 统计
        self._activate_with_stats(candidate_alphas, fact, allow_early_stop=True)
        if not (self.early_stop_on_critical and self._has_critical_token()):
            self._activate_with_stats(global_alphas, fact, allow_early_stop=True)

        # 收集 → Agenda → fire
        for terminal in self._terminal_nodes:
            for token in terminal.collect_and_reset():
                self.agenda.add(token)
        result = self.agenda.fire()

        # 更新总运行次数，定期持久化
        if self._ucb_enabled and self._stats_tracker:
            self._stats_tracker.increment_run()
            if self._stats_tracker.total_runs % 100 == 0:
                self._stats_tracker.save()

        return result

    def _activate_with_stats(self, alphas: list[AlphaNode],
                              fact: dict, allow_early_stop: bool = False):
        """激活节点列表，同时记录统计"""
        for alpha in alphas:
            if self._ucb_enabled and self._stats_tracker:
                self._stats_tracker.record_activation(alpha.node_id)

            tokens_before = self._count_pending_tokens()
            alpha.activate(fact)
            tokens_after  = self._count_pending_tokens()

            if self._ucb_enabled and self._stats_tracker and tokens_after > tokens_before:
                self._stats_tracker.record_fire(alpha.node_id)

            if allow_early_stop and self.early_stop_on_critical and self._has_critical_token():
                break

    def _count_pending_tokens(self) -> int:
        return sum(
            len(getattr(t, "_pending_tokens", []))
            for t in self._terminal_nodes
        )

    def _has_critical_token(self) -> bool:
        for t in self._terminal_nodes:
            for token in getattr(t, "_pending_tokens", []):
                if hasattr(token, "severity") and token.severity == Severity.CRITICAL:
                    return True
        return False

    # ══════════════════════════════════════════
    #  统计与报告
    # ══════════════════════════════════════════
    def stats(self) -> dict:
        base = {
            "alpha_nodes": [
                {"id": n.node_id, "label": n.label, "activations": n.activation_count}
                for n in self._alpha_nodes
            ],
            "terminal_nodes": [
                {"id": n.node_id, "rule": n.rule_name, "activations": n.activation_count}
                for n in self._terminal_nodes
            ],
            "working_memory_size": len(self.working_memory),
        }
        if self._ucb_enabled and self._stats_tracker:
            base["ucb_stats"] = self._stats_tracker.summary()
        return base

    def ucb_report(self, herb_names: list[str],
                   ml_prediction: Optional[dict] = None) -> Optional[dict]:
        """生成 UCB 排序报告（论文数据用）"""
        if not self._ucb_enabled or not self._optimizer:
            return None
        seen_ids: set[int] = set()
        candidates: list[AlphaNode] = []
        for name in herb_names:
            for alpha in self._herb_index.get(name, []):
                if alpha.node_id not in seen_ids:
                    seen_ids.add(alpha.node_id)
                    candidates.append(alpha)
        return self._optimizer.report(candidates, ml_prediction)

    # ══════════════════════════════════════════
    #  跨处方审核（保持不变）
    # ══════════════════════════════════════════
    def cross_audit(self, session) -> dict:
        assert self._compiled, "引擎尚未编译"

        # 修复：清空跨处方 Alpha 节点的 memory
        # 原因：Alpha 节点的 _fact_key 用 id() 实现，combined 字典被回收后
        # Python 会复用相同的 id，导致第二次审核时 memory 中的旧 id 误命中，
        # 节点跳过触发，问题检测不出来
        for alphas in self._cross_herb_index.values():
            for alpha in alphas:
                alpha.memory.clear()

        for beta in self._beta_nodes:
            beta.left_memory.clear()
            beta.right_memory.clear()
        for t in self._cross_terminals:
            t.collect_and_reset()

        cross_agenda = Agenda(self.early_stop_on_critical)
        facts = session.facts

        if len(facts) < 2:
            return {
                "passed": True, "status": "ok", "total_issues": 0,
                "issues": [],
                "summary": f"患者 {session.patient} 仅有1张处方，无需跨处方审核。",
            }

        from itertools import combinations
        for fact_a, fact_b in combinations(facts, 2):
            herb_a = {h["name"] for h in fact_a.get("herb_items", [])}
            herb_b = {h["name"] for h in fact_b.get("herb_items", [])}
            combined = {
                "type":    "cross_prescription",
                "patient": session.patient,
                "fact_a":  fact_a,
                "fact_b":  fact_b,
                "herb_a":  herb_a,
                "herb_b":  herb_b,
            }
            all_herbs = herb_a | herb_b
            activated: set[int] = set()
            for herb_name in all_herbs:
                for alpha in self._cross_herb_index.get(herb_name, []):
                    if alpha.node_id not in activated:
                        activated.add(alpha.node_id)
                        alpha.activate(combined)

        for terminal in self._cross_terminals:
            for token in terminal.collect_and_reset():
                cross_agenda.add(token)

        return cross_agenda.fire()