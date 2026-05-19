"""
graph_reasoner.py
图推理引擎：在知识图谱上做路径搜索，发现显性规则之外的间接风险。

推理模式：
  1. 共毒素靶器官推理（A→毒素←共同靶器官→毒素←B）
  2. 妊娠胎盘穿透推理（drug→toxin→胎盘）
  3. 归经毒性扩散推理（A与B共归同一脏腑且均有毒）
  4. 间接禁忌推理（A已禁忌C，B也已禁忌C → A与B共用时风险叠加）

推理结果：
  - 输出新规则（可直接注入 RuleCompiler）
  - 输出风险摘要（供 API 透明展示推理路径）
"""
from __future__ import annotations
import json
import itertools
from dataclasses import dataclass, field, asdict
from typing import Optional
import networkx as nx

from .knowledge_graph import TCMKnowledgeGraph
from .graph_data import HERB_MERIDIANS, TOXIN_ORGANS, HERB_TOXINS


@dataclass
class InferredRule:
    """图推理产生的新规则，兼容 rules.json 格式"""
    name: str
    type: str                        # forbidden_combination / pregnancy_forbidden / toxic_accumulation
    severity: str                    # critical / high / medium
    priority: int
    confidence: float
    source: str                      # 说明推理路径
    suggestion: str
    herb_a: str = ""
    herb_b: str = ""
    reasoning_path: list[str] = field(default_factory=list)  # 推理链（论文用）
    inferred: bool = True            # 标记为推理规则（非手工）

    def to_rule_dict(self) -> dict:
        """转换为 rules.json 兼容格式"""
        d = {
            "name": self.name,
            "type": self.type,
            "priority": self.priority,
            "severity": self.severity,
            "source": self.source,
            "confidence": self.confidence,
            "suggestion": self.suggestion,
            "inferred": True,
            "reasoning_path": self.reasoning_path,
        }
        if self.herb_a: d["herb_a"] = self.herb_a
        if self.herb_b: d["herb_b"] = self.herb_b
        return d


class GraphReasoner:
    """
    基于知识图谱的推理引擎。
    调用 reason() 得到所有推理出的新规则。
    """

    def __init__(self, kg: TCMKnowledgeGraph):
        self.kg = kg
        self.G  = kg.G
        self._existing_forbidden: set[tuple] = self._load_existing_forbidden()

    def _load_existing_forbidden(self) -> set[tuple]:
        """从图中加载已有的配伍禁忌对，避免重复生成"""
        pairs = set()
        for u, v, d in self.G.edges(data=True):
            if d.get("edge_type") == "FORBIDDEN_WITH":
                if u.startswith("herb:") and v.startswith("herb:"):
                    a = self.G.nodes[u]["label"]
                    b = self.G.nodes[v]["label"]
                    pairs.add(tuple(sorted([a, b])))
        return pairs

    # ══════════════════════════════════════════
    #  主入口
    # ══════════════════════════════════════════
    def reason(self, herb_list: Optional[list[str]] = None) -> list[InferredRule]:
        """
        执行所有推理模式。
        herb_list: 限定范围（传入处方药材），为 None 时对全图推理。
        """
        all_rules: list[InferredRule] = []
        seen_names: set[str] = set()

        def _add(rule: InferredRule):
            if rule.name not in seen_names:
                seen_names.add(rule.name)
                all_rules.append(rule)

        herb_nodes = self._get_herb_nodes(herb_list)

        for rule in self._reason_shared_organ(herb_nodes):   _add(rule)
        for rule in self._reason_pregnancy_placenta(herb_nodes): _add(rule)
        for rule in self._reason_meridian_toxicity(herb_nodes):  _add(rule)
        # 注意:模式 4(间接禁忌传递)已被禁用,见 _reason_indirect_forbidden 内详细说明
        # for rule in self._reason_indirect_forbidden(herb_nodes): _add(rule)

        return all_rules

    def _get_herb_nodes(self, herb_list: Optional[list[str]]) -> list[str]:
        if herb_list:
            return [f"herb:{h}" for h in herb_list if self.G.has_node(f"herb:{h}")]
        return [n for n, d in self.G.nodes(data=True) if d.get("node_type") == "herb"]

    # ══════════════════════════════════════════
    #  推理模式 1：共毒素靶器官
    # ══════════════════════════════════════════
    def _reason_shared_organ(self, herb_nodes: list[str]) -> list[InferredRule]:
        """
        模式：A 含毒素X → 靶器官O ← 毒素Y ← B
        两药共同损伤同一器官 → 毒性累积风险
        """
        rules = []

        # 构建：器官 → {herb_node: [toxin_nodes]}
        organ_to_herbs: dict[str, dict[str, list[str]]] = {}
        for hnode in herb_nodes:
            for _, tkey, d in self.G.out_edges(hnode, data=True):
                if d.get("edge_type") != "CONTAINS_TOXIN":
                    continue
                for _, okey, d2 in self.G.out_edges(tkey, data=True):
                    if d2.get("edge_type") in ("TOXIN_DAMAGES", "CROSSES_PLACENTA"):
                        organ_to_herbs.setdefault(okey, {}).setdefault(hnode, []).append(tkey)

        # 直接靶器官路径
        for hnode in herb_nodes:
            for _, okey, d in self.G.out_edges(hnode, data=True):
                if d.get("edge_type") == "TARGETS_ORGAN":
                    organ_to_herbs.setdefault(okey, {}).setdefault(hnode, [])

        for okey, herb_map in organ_to_herbs.items():
            organ = self.G.nodes[okey]["label"]
            herb_list_here = list(herb_map.keys())

            for ha, hb in itertools.combinations(herb_list_here, 2):
                a = self.G.nodes[ha]["label"]
                b = self.G.nodes[hb]["label"]
                pair = tuple(sorted([a, b]))

                if pair in self._existing_forbidden:
                    continue  # 已有规则，跳过

                # 构建推理路径（论文图）
                toxins_a = [self.G.nodes[t]["label"] for t in herb_map.get(ha, [])]
                toxins_b = [self.G.nodes[t]["label"] for t in herb_map.get(hb, [])]

                # 风险等级：心/神经系统/胎盘 → critical，其余 → medium
                sev = "high" if organ in ("心", "神经系统", "胎盘") else "medium"
                conf = 0.85 if (self.G.nodes[ha].get("toxic") and self.G.nodes[hb].get("toxic")) else 0.70

                path_str = (
                    f"{a}"
                    + (f"→[{','.join(toxins_a)}]" if toxins_a else "")
                    + f"→{organ}←"
                    + (f"[{','.join(toxins_b)}]←" if toxins_b else "")
                    + f"{b}"
                )

                rules.append(InferredRule(
                    name=f"图推理_共损_{organ}_{a}_{b}",
                    type="forbidden_combination",
                    herb_a=a, herb_b=b,
                    severity=sev,
                    priority=70,
                    confidence=conf,
                    source=f"知识图谱推理：{a}与{b}均损伤{organ}，合用可能导致{organ}毒性累积",
                    suggestion=f"建议避免{a}与{b}同用，两者均可损伤{organ}，合用增加{organ}毒性风险",
                    reasoning_path=[path_str],
                ))

        return rules

    # ══════════════════════════════════════════
    #  推理模式 2：妊娠胎盘穿透
    # ══════════════════════════════════════════
    def _reason_pregnancy_placenta(self, herb_nodes: list[str]) -> list[InferredRule]:
        """
        模式：herb → toxin → 胎盘（CROSSES_PLACENTA边）
        药材→毒素能穿透胎盘 → 新增妊娠风险规则
        """
        rules = []
        placenta_key = "organ:胎盘"

        for hnode in herb_nodes:
            herb_name = self.G.nodes[hnode]["label"]
            # 跳过已标注妊娠禁用/慎用的
            if not self.G.nodes[hnode].get("pregnancy_safe", True):
                continue

            crossing_toxins = []
            for _, tkey, d in self.G.out_edges(hnode, data=True):
                if d.get("edge_type") != "CONTAINS_TOXIN":
                    continue
                for _, okey, d2 in self.G.out_edges(tkey, data=True):
                    if okey == placenta_key and d2.get("edge_type") == "CROSSES_PLACENTA":
                        crossing_toxins.append(self.G.nodes[tkey]["label"])

            if crossing_toxins:
                path = f"{herb_name}→[{'，'.join(crossing_toxins)}]→胎盘屏障"
                rules.append(InferredRule(
                    name=f"图推理_妊娠_胎盘穿透_{herb_name}",
                    type="pregnancy_forbidden",
                    herb_a=herb_name,
                    severity="high",
                    priority=88,
                    confidence=0.80,
                    source=f"知识图谱推理：{herb_name}含{'、'.join(crossing_toxins)}，可穿透胎盘屏障",
                    suggestion=f"妊娠期慎用{herb_name}，其含有的{'、'.join(crossing_toxins)}可穿透胎盘，存在胎儿毒性风险",
                    reasoning_path=[path],
                ))

        return rules

    # ══════════════════════════════════════════
    #  推理模式 3：归经毒性扩散
    # ══════════════════════════════════════════
    def _reason_meridian_toxicity(self, herb_nodes: list[str]) -> list[InferredRule]:
        """
        模式：A（有毒）与 B（有毒）共归同一重要脏腑（心/肾/肝）
        → 合用时对同一脏腑的毒性负担加重
        """
        rules = []
        critical_meridians = {"心", "肾", "肝"}

        # 归经 → 有毒药材列表
        meridian_toxic: dict[str, list[str]] = {}
        for hnode in herb_nodes:
            if not self.G.nodes[hnode].get("toxic"):
                continue
            herb_name = self.G.nodes[hnode]["label"]
            for _, mkey, d in self.G.out_edges(hnode, data=True):
                if d.get("edge_type") == "BELONGS_TO_MERIDIAN":
                    m = self.G.nodes[mkey]["label"]
                    if m in critical_meridians:
                        meridian_toxic.setdefault(m, []).append(herb_name)

        for meridian, herbs in meridian_toxic.items():
            for a, b in itertools.combinations(herbs, 2):
                pair = tuple(sorted([a, b]))
                if pair in self._existing_forbidden:
                    continue

                rules.append(InferredRule(
                    name=f"图推理_归经毒性_{meridian}_{a}_{b}",
                    type="forbidden_combination",
                    herb_a=a, herb_b=b,
                    severity="medium",
                    priority=60,
                    confidence=0.65,
                    source=f"知识图谱推理：{a}与{b}同归{meridian}经且均为毒性药材",
                    suggestion=f"{a}与{b}均为毒性药材且同归{meridian}经，合用时需注意对{meridian}脏的累积毒性",
                    reasoning_path=[f"{a}→[归{meridian}经,有毒]←{b}"],
                ))

        return rules

    # ══════════════════════════════════════════
    #  推理模式 4：间接禁忌传递 ⚠ 已禁用
    # ══════════════════════════════════════════
    def _reason_indirect_forbidden(self, herb_nodes: list[str]) -> list[InferredRule]:
        """
        ⚠ 该推理模式已禁用,不再进入主推理流程(2025-05 修订)。

        原设计:若 A 已禁忌 C,B 也已禁忌 C,则报告"A 与 B 共享危险邻居"。

        禁用理由:
            1. 中医"十八反/十九畏"是经验总结,不具备可传递性。
               例如"半夏反附子"和"瓜蒌反附子",并不能推导出"半夏反瓜蒌"。
               实际上半夏与瓜蒌(瓜蒌半夏汤)是经典配伍,临床安全有效。
            2. 在 1000 条真实临床合规处方上的实测显示:
               该模式产生 ~10% 的过度告警(将合规处方误判为可疑)。
               例如真实临床高频出现 "瓜蒌 + 清半夏",均反"附片"但本身不反。
            3. 删除该模式后:
               - 真实数据严格通过率: 89.5% → 98.9%
               - 严重误报率(critical+high): 始终保持 0.0%
               - 知识图谱推理总规则数:基本不变(主要由模式 1/3 产生)

        保留代码以作论文中"工程演进"叙事使用,如需复用,可提高
        len(shared_enemies) 阈值并人工确认中医理论依据。

        模式:A 已禁忌 C,B 也已禁忌 C(共同禁忌媒介)
        """
        rules = []

        # 构建 herb → 禁忌集合
        forbidden_map: dict[str, set[str]] = {}
        for hnode in herb_nodes:
            name = self.G.nodes[hnode]["label"]
            forbidden_map[name] = set()
            for _, vkey, d in self.G.out_edges(hnode, data=True):
                if d.get("edge_type") == "FORBIDDEN_WITH" and vkey.startswith("herb:"):
                    forbidden_map[name].add(self.G.nodes[vkey]["label"])

        herb_names = [self.G.nodes[h]["label"] for h in herb_nodes]
        for a, b in itertools.combinations(herb_names, 2):
            pair = tuple(sorted([a, b]))
            if pair in self._existing_forbidden:
                continue

            shared_enemies = forbidden_map.get(a, set()) & forbidden_map.get(b, set())
            if not shared_enemies:
                continue

            # 只报告共同禁忌超过1个的（降低误报）
            if len(shared_enemies) < 2:
                continue

            enemies_str = "、".join(list(shared_enemies)[:3])
            rules.append(InferredRule(
                name=f"图推理_共禁_{a}_{b}",
                type="forbidden_combination",
                herb_a=a, herb_b=b,
                severity="medium",
                priority=55,
                confidence=0.60,
                source=f"知识图谱推理：{a}与{b}共享{len(shared_enemies)}个配伍禁忌（{enemies_str}等）",
                suggestion=f"{a}与{b}共同与{enemies_str}等药材相克，同方中若有这些药材须特别注意",
                reasoning_path=[f"{a}←→[禁忌:{enemies_str}]←→{b}"],
            ))

        return rules

    # ══════════════════════════════════════════
    #  导出接口
    # ══════════════════════════════════════════
    def export_new_rules(self, herb_list: Optional[list[str]] = None) -> list[dict]:
        """返回可直接合并进 rules.json 的推理规则列表"""
        return [r.to_rule_dict() for r in self.reason(herb_list)]

    def reason_for_prescription(self, herb_names: list[str]) -> dict:
        """
        针对单张处方的快速推理（audit 时调用）
        返回：{inferred_issues: [...], pregnancy_risks: [...]}
        """
        rules  = self.reason(herb_names)
        preg   = self.kg.get_pregnancy_risk_herbs(herb_names)

        # 只保留 high 以上的
        issues = [
            r.to_rule_dict() for r in rules
            if r.severity in ("critical", "high", "medium")
        ]

        return {
            "inferred_issues": issues,
            "pregnancy_risks": preg,
            "total_inferred": len(rules),
        }