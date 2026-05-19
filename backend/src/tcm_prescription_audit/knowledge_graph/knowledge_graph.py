"""
knowledge_graph.py
中药知识图谱构建器

节点类型（node_type属性）：
  herb     药材
  meridian 归经
  organ    毒性靶器官
  toxin    毒性成分
  effect   功效类别

边类型（edge_type属性）：
  BELONGS_TO_MERIDIAN  herb → meridian
  CONTAINS_TOXIN       herb → toxin
  TOXIN_DAMAGES        toxin → organ
  CROSSES_PLACENTA     toxin → organ[胎盘]
  FORBIDDEN_WITH       herb ↔ herb
  TARGETS_ORGAN        herb → organ（快捷路径）
  HAS_EFFECT           herb → effect
  SAME_MERIDIAN        herb ↔ herb（共享归经，相似性边）
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
import networkx as nx

from .graph_data import (
    HERB_MERIDIANS, TOXINS, HERB_TOXINS, TOXIN_ORGANS,
    HERB_DIRECT_ORGANS, CATEGORY_TO_EFFECT, MERIDIANS, ORGANS,
)


class TCMKnowledgeGraph:
    """
    中药知识图谱。
    使用 networkx.MultiDiGraph 支持多种边类型。
    """

    def __init__(self):
        self.G: nx.MultiDiGraph = nx.MultiDiGraph()
        self._herb_names: set[str] = set()
        self._built = False

    # ══════════════════════════════════════════
    #  构建图
    # ══════════════════════════════════════════
    def build(self, herbs_path: str, rules_path: str) -> "TCMKnowledgeGraph":
        """从知识库 JSON 文件构建完整图谱"""
        herbs = json.loads(Path(herbs_path).read_text(encoding="utf-8"))
        rules = json.loads(Path(rules_path).read_text(encoding="utf-8"))

        self._add_fixed_nodes()
        self._add_herbs(herbs)
        self._add_meridian_edges(herbs)
        self._add_toxin_edges(herbs)
        self._add_forbidden_edges(herbs, rules)
        self._add_effect_edges(herbs)
        self._add_same_meridian_edges()
        self._built = True

        return self

    def _add_fixed_nodes(self):
        """添加固定本体节点（归经、靶器官、毒素、功效）"""
        for m in MERIDIANS:
            self.G.add_node(f"meridian:{m}", node_type="meridian", label=m)
        for o in ORGANS:
            self.G.add_node(f"organ:{o}", node_type="organ", label=o)
        for t, meta in TOXINS.items():
            self.G.add_node(
                f"toxin:{t}", node_type="toxin", label=t,
                crosses_placenta=meta["crosses_placenta"],
                category=meta["category"], desc=meta["desc"],
            )

    def _add_herbs(self, herbs: list[dict]):
        for h in herbs:
            name = h["name"]
            self._herb_names.add(name)
            self.G.add_node(
                f"herb:{name}",
                node_type="herb",
                label=name,
                toxic=h.get("toxic", False),
                toxicity_level=h.get("toxicity_level", ""),
                pregnancy_safe=h.get("pregnancy_safe", True),
                pregnancy_status=h.get("pregnancy_status", ""),
                max_dosage=h.get("max_dosage", 0),
                category=h.get("category", ""),
            )

    def _add_meridian_edges(self, herbs: list[dict]):
        for h in herbs:
            name = h["name"]
            for m in HERB_MERIDIANS.get(name, []):
                if self.G.has_node(f"meridian:{m}"):
                    self.G.add_edge(
                        f"herb:{name}", f"meridian:{m}",
                        edge_type="BELONGS_TO_MERIDIAN", weight=1.0,
                    )

    def _add_toxin_edges(self, herbs: list[dict]):
        for h in herbs:
            name = h["name"]
            # herb → toxin
            for toxin in HERB_TOXINS.get(name, []):
                tkey = f"toxin:{toxin}"
                if self.G.has_node(tkey):
                    self.G.add_edge(
                        f"herb:{name}", tkey,
                        edge_type="CONTAINS_TOXIN", weight=1.0,
                    )
                    # toxin → organ
                    for organ in TOXIN_ORGANS.get(toxin, []):
                        okey = f"organ:{organ}"
                        if self.G.has_node(okey):
                            # 普通损伤边
                            self.G.add_edge(
                                tkey, okey,
                                edge_type="TOXIN_DAMAGES", weight=1.0,
                            )
                            # 胎盘穿透边
                            if TOXINS.get(toxin, {}).get("crosses_placenta") and organ == "胎盘":
                                self.G.add_edge(
                                    tkey, okey,
                                    edge_type="CROSSES_PLACENTA", weight=1.5,
                                )
            # 直接靶器官快捷路径
            for organ in HERB_DIRECT_ORGANS.get(name, []):
                okey = f"organ:{organ}"
                if self.G.has_node(okey):
                    self.G.add_edge(
                        f"herb:{name}", okey,
                        edge_type="TARGETS_ORGAN", weight=0.8,
                    )

    def _add_forbidden_edges(self, herbs: list[dict], rules: list[dict]):
        """已知配伍禁忌双向边"""
        added = set()
        for h in herbs:
            a = h["name"]
            for b in h.get("forbidden_with", []):
                key = tuple(sorted([a, b]))
                if key not in added and b in self._herb_names:
                    self.G.add_edge(
                        f"herb:{a}", f"herb:{b}",
                        edge_type="FORBIDDEN_WITH", weight=2.0,
                        source="herbs_json",
                    )
                    self.G.add_edge(
                        f"herb:{b}", f"herb:{a}",
                        edge_type="FORBIDDEN_WITH", weight=2.0,
                        source="herbs_json",
                    )
                    added.add(key)

        # 从规则库补充
        for r in rules:
            if r.get("type") == "forbidden_combination":
                a, b = r.get("herb_a", ""), r.get("herb_b", "")
                key = tuple(sorted([a, b]))
                if a and b and key not in added and a in self._herb_names and b in self._herb_names:
                    self.G.add_edge(
                        f"herb:{a}", f"herb:{b}",
                        edge_type="FORBIDDEN_WITH", weight=2.0,
                        source="rules_json", rule_name=r["name"],
                    )
                    self.G.add_edge(
                        f"herb:{b}", f"herb:{a}",
                        edge_type="FORBIDDEN_WITH", weight=2.0,
                        source="rules_json", rule_name=r["name"],
                    )
                    added.add(key)

    def _add_effect_edges(self, herbs: list[dict]):
        effect_nodes: set[str] = set()
        for h in herbs:
            cat = h.get("category", "")
            effect = CATEGORY_TO_EFFECT.get(cat)
            if effect:
                ekey = f"effect:{effect}"
                if ekey not in effect_nodes:
                    self.G.add_node(ekey, node_type="effect", label=effect)
                    effect_nodes.add(ekey)
                self.G.add_edge(
                    f"herb:{h['name']}", ekey,
                    edge_type="HAS_EFFECT", weight=0.5,
                )

    def _add_same_meridian_edges(self):
        """同归经的药材添加相似性边（用于图嵌入中的结构相似度）"""
        meridian_herbs: dict[str, list[str]] = {}
        for node, data in self.G.nodes(data=True):
            if data.get("node_type") == "herb":
                herb_name = data["label"]
                for m in HERB_MERIDIANS.get(herb_name, []):
                    meridian_herbs.setdefault(m, []).append(f"herb:{herb_name}")

        for meridian, herb_nodes in meridian_herbs.items():
            # 只连接毒性药材与同归经其他药材（降低噪声）
            toxic_herbs = [
                n for n in herb_nodes
                if self.G.nodes[n].get("toxic")
            ]
            for t in toxic_herbs:
                for other in herb_nodes:
                    if t != other:
                        self.G.add_edge(
                            t, other,
                            edge_type="SAME_MERIDIAN",
                            meridian=meridian,
                            weight=0.3,
                        )

    # ══════════════════════════════════════════
    #  查询接口
    # ══════════════════════════════════════════
    def get_herb_node(self, name: str) -> Optional[dict]:
        key = f"herb:{name}"
        return self.G.nodes.get(key)

    def get_shared_organs(self, herb_a: str, herb_b: str) -> list[str]:
        """两个药材共同损伤的靶器官（经毒素路径）"""
        def organs_of(herb: str) -> set[str]:
            result = set()
            hkey = f"herb:{herb}"
            # 直接靶器官
            for _, organ_key, data in self.G.out_edges(hkey, data=True):
                if data.get("edge_type") == "TARGETS_ORGAN":
                    result.add(self.G.nodes[organ_key]["label"])
            # 经毒素路径
            for _, toxin_key, data in self.G.out_edges(hkey, data=True):
                if data.get("edge_type") == "CONTAINS_TOXIN":
                    for _, organ_key2, data2 in self.G.out_edges(toxin_key, data=True):
                        if data2.get("edge_type") in ("TOXIN_DAMAGES", "CROSSES_PLACENTA"):
                            result.add(self.G.nodes[organ_key2]["label"])
            return result

        return list(organs_of(herb_a) & organs_of(herb_b))

    def get_shared_toxin_path(self, herb_a: str, herb_b: str) -> list[dict]:
        """
        两个药材是否通过共同靶器官形成间接配伍风险。
        返回 [{"herb_a", "toxin_a", "herb_b", "toxin_b", "shared_organ", "risk_level"}]
        """
        results = []
        hkey_a = f"herb:{herb_a}"
        hkey_b = f"herb:{herb_b}"
        if not (self.G.has_node(hkey_a) and self.G.has_node(hkey_b)):
            return results

        # herb_a 的毒素 → 靶器官
        path_a: dict[str, str] = {}  # organ → toxin
        for _, tkey, d in self.G.out_edges(hkey_a, data=True):
            if d.get("edge_type") == "CONTAINS_TOXIN":
                for _, okey, d2 in self.G.out_edges(tkey, data=True):
                    if d2.get("edge_type") in ("TOXIN_DAMAGES", "CROSSES_PLACENTA"):
                        path_a[okey] = tkey

        # herb_b 的毒素 → 靶器官
        path_b: dict[str, str] = {}
        for _, tkey, d in self.G.out_edges(hkey_b, data=True):
            if d.get("edge_type") == "CONTAINS_TOXIN":
                for _, okey, d2 in self.G.out_edges(tkey, data=True):
                    if d2.get("edge_type") in ("TOXIN_DAMAGES", "CROSSES_PLACENTA"):
                        path_b[okey] = tkey

        # 找共享靶器官
        shared = set(path_a.keys()) & set(path_b.keys())
        for okey in shared:
            toxin_a = self.G.nodes[path_a[okey]]["label"]
            toxin_b = self.G.nodes[path_b[okey]]["label"]
            organ   = self.G.nodes[okey]["label"]
            # 判断风险等级
            risk = "high" if organ in ("心", "神经系统", "胎盘") else "medium"
            results.append({
                "herb_a": herb_a, "toxin_a": toxin_a,
                "herb_b": herb_b, "toxin_b": toxin_b,
                "shared_organ": organ, "risk_level": risk,
            })
        return results

    def get_pregnancy_risk_herbs(self, herb_names: list[str]) -> list[dict]:
        """
        检测处方中通过毒素→胎盘路径存在妊娠风险的药材。
        """
        risks = []
        placenta_key = "organ:胎盘"
        for name in herb_names:
            hkey = f"herb:{name}"
            if not self.G.has_node(hkey):
                continue
            # 路径：herb → toxin → 胎盘
            for _, tkey, d in self.G.out_edges(hkey, data=True):
                if d.get("edge_type") != "CONTAINS_TOXIN":
                    continue
                for _, okey, d2 in self.G.out_edges(tkey, data=True):
                    if okey == placenta_key and d2.get("edge_type") in (
                        "TOXIN_DAMAGES", "CROSSES_PLACENTA"
                    ):
                        toxin = self.G.nodes[tkey]["label"]
                        risks.append({
                            "herb": name, "toxin": toxin,
                            "risk": "穿透胎盘屏障",
                            "severity": "critical",
                        })
        return risks

    def get_herb_embedding_features(self, herb_name: str) -> dict:
        """
        为 ML 层提供图结构特征（不依赖 node2vec，手工提取结构特征）
        """
        hkey = f"herb:{herb_name}"
        if not self.G.has_node(hkey):
            return self._zero_features()

        node_data = self.G.nodes[hkey]

        # 度特征
        out_deg  = self.G.out_degree(hkey)
        in_deg   = self.G.in_degree(hkey)

        # 归经特征（独热，12经）
        meridian_vec = {m: 0 for m in MERIDIANS}
        for _, mkey, d in self.G.out_edges(hkey, data=True):
            if d.get("edge_type") == "BELONGS_TO_MERIDIAN":
                m = self.G.nodes[mkey]["label"]
                meridian_vec[m] = 1

        # 靶器官特征（独热，8器官）
        organ_vec = {o: 0 for o in ORGANS}
        for _, okey, d in self.G.out_edges(hkey, data=True):
            if d.get("edge_type") == "TARGETS_ORGAN":
                o = self.G.nodes[okey].get("label", "")
                if o in organ_vec:
                    organ_vec[o] = 1
        # 经毒素的靶器官
        for _, tkey, d in self.G.out_edges(hkey, data=True):
            if d.get("edge_type") == "CONTAINS_TOXIN":
                for _, okey2, d2 in self.G.out_edges(tkey, data=True):
                    if d2.get("edge_type") in ("TOXIN_DAMAGES", "CROSSES_PLACENTA"):
                        o = self.G.nodes[okey2].get("label", "")
                        if o in organ_vec:
                            organ_vec[o] = 1

        # 毒素数量
        toxin_count = sum(
            1 for _, _, d in self.G.out_edges(hkey, data=True)
            if d.get("edge_type") == "CONTAINS_TOXIN"
        )

        # 已知配伍禁忌数
        forbidden_count = sum(
            1 for _, _, d in self.G.out_edges(hkey, data=True)
            if d.get("edge_type") == "FORBIDDEN_WITH"
        )

        # 同归经毒性相邻药材数（结构特征）
        toxic_neighbors = sum(
            1 for _, nbr, d in self.G.out_edges(hkey, data=True)
            if d.get("edge_type") == "SAME_MERIDIAN"
            and self.G.nodes[nbr].get("toxic")
        )

        # PageRank（危险中心性）
        try:
            pr = nx.pagerank(self.G, weight="weight")
            pagerank = pr.get(hkey, 0.0)
        except Exception:
            pagerank = 0.0

        return {
            "herb": herb_name,
            "out_degree": out_deg,
            "in_degree": in_deg,
            "toxin_count": toxin_count,
            "forbidden_count": forbidden_count,
            "toxic_neighbors": toxic_neighbors,
            "pagerank": round(pagerank, 6),
            "is_toxic": int(node_data.get("toxic", False)),
            "pregnancy_unsafe": int(not node_data.get("pregnancy_safe", True)),
            "crosses_placenta": int(organ_vec.get("胎盘", 0)),
            "targets_heart": int(organ_vec.get("心", 0)),
            "targets_liver": int(organ_vec.get("肝", 0)),
            "targets_kidney": int(organ_vec.get("肾", 0)),
            "targets_nerve": int(organ_vec.get("神经系统", 0)),
            **{f"meridian_{m}": v for m, v in meridian_vec.items()},
            **{f"organ_{o}": v for o, v in organ_vec.items()},
        }

    def _zero_features(self) -> dict:
        return {
            "herb": "", "out_degree": 0, "in_degree": 0,
            "toxin_count": 0, "forbidden_count": 0,
            "toxic_neighbors": 0, "pagerank": 0.0,
            "is_toxic": 0, "pregnancy_unsafe": 0,
            "crosses_placenta": 0,
            "targets_heart": 0, "targets_liver": 0,
            "targets_kidney": 0, "targets_nerve": 0,
            **{f"meridian_{m}": 0 for m in MERIDIANS},
            **{f"organ_{o}": 0 for o in ORGANS},
        }

    # ══════════════════════════════════════════
    #  图统计
    # ══════════════════════════════════════════
    def stats(self) -> dict:
        node_types = {}
        for _, d in self.G.nodes(data=True):
            t = d.get("node_type", "unknown")
            node_types[t] = node_types.get(t, 0) + 1

        edge_types = {}
        for _, _, d in self.G.edges(data=True):
            t = d.get("edge_type", "unknown")
            edge_types[t] = edge_types.get(t, 0) + 1

        return {
            "total_nodes": self.G.number_of_nodes(),
            "total_edges": self.G.number_of_edges(),
            "node_types": node_types,
            "edge_types": edge_types,
            "herb_count": node_types.get("herb", 0),
        }
