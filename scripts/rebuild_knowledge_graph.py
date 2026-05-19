#!/usr/bin/env python3
"""
scripts/rebuild_knowledge_graph.py
知识图谱重建脚本（知识库变更后运行）

用法：
  cd backend
  python ../scripts/rebuild_knowledge_graph.py

作用：
  1. 用当前 herbs.json + rules.json 重建知识图谱
  2. 重新推理，更新 inferred_rules.json
  3. 重新生成 herb_graph_features.json（ML 特征）
  4. 重新生成 Neo4j 导出 Cypher 脚本
"""
import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend" / "src"))

from tcm_prescription_audit.knowledge_graph.knowledge_graph import TCMKnowledgeGraph
from tcm_prescription_audit.knowledge_graph.graph_reasoner import GraphReasoner
from tcm_prescription_audit.knowledge_graph.neo4j_exporter import export_cypher

KDIR = Path(__file__).parent.parent / "backend" / "src" / "tcm_prescription_audit" / "knowledge"
NEO4J_OUT = Path(__file__).parent.parent / "neo4j" / "tcm_graph.cypher"

print("[1/4] 构建知识图谱...")
kg = TCMKnowledgeGraph().build(str(KDIR / "herbs.json"), str(KDIR / "rules.json"))
s = kg.stats()
print(f"  {s['total_nodes']} 节点，{s['total_edges']} 条边")

print("[2/4] 图谱推理，生成 inferred_rules.json...")
reasoner = GraphReasoner(kg)
inferred = reasoner.export_new_rules()
(KDIR / "inferred_rules.json").write_text(
    json.dumps(inferred, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"  推理出 {len(inferred)} 条规则")

print("[3/4] 生成图嵌入特征 herb_graph_features.json...")
herbs = json.loads((KDIR / "herbs.json").read_text(encoding="utf-8"))
features = []
for h in herbs:
    feat = kg.get_herb_embedding_features(h["name"])
    feat["max_dosage"]  = h.get("max_dosage", 0)
    feat["toxic_label"] = int(h.get("toxic", False))
    features.append(feat)
(KDIR / "herb_graph_features.json").write_text(
    json.dumps(features, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"  {len(features)} 条，{len(features[0])} 维特征")

print("[4/4] 导出 Neo4j Cypher 脚本...")
export_cypher(kg, str(NEO4J_OUT), max_herbs=120)

print("\n✓ 完成！建议之后重新运行 train_ml.py 更新 ML 模型")
