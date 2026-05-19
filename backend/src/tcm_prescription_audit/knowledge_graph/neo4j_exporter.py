"""
neo4j_exporter.py
将 networkx 图导出为 Neo4j Cypher 脚本
用于论文截图，不需要运行时 Neo4j 服务

使用方法：
  python3 neo4j_exporter.py
  # 生成 tcm_graph.cypher
  # 在 Neo4j Browser 中粘贴执行，然后截图

Neo4j 本地安装（可选）：
  docker run -p 7474:7474 -p 7687:7687 neo4j:latest
  # 浏览器打开 http://localhost:7474
"""
from __future__ import annotations
from pathlib import Path
from .knowledge_graph import TCMKnowledgeGraph


# 颜色方案（与前端宣纸墨绿体系一致）
NODE_COLORS = {
    "herb":     "#2E4D3A",   # 墨绿
    "meridian": "#1A5F8A",   # 青金蓝
    "organ":    "#C0392B",   # 朱砂红
    "toxin":    "#B7600A",   # 琥珀橙
    "effect":   "#2D7A4F",   # 松绿
}


def export_cypher(kg: TCMKnowledgeGraph, output_path: str = "tcm_graph.cypher",
                  max_herbs: int = 80) -> str:
    """
    生成 Neo4j Cypher 导入脚本。
    max_herbs: 限制药材数量（图太大 Neo4j 浏览器渲染慢）
    """
    G = kg.G
    lines = []

    lines.append("// 中医知识图谱 — Neo4j Cypher 导入脚本")
    lines.append("// 生成工具：TCM Audit Engine v0.6")
    lines.append("// 用途：论文图谱可视化")
    lines.append("")
    lines.append("// ─── 清空（仅用于重新导入时）───")
    lines.append("// MATCH (n) DETACH DELETE n;")
    lines.append("")
    lines.append("// ─── 创建约束 ───")
    lines.append("CREATE CONSTRAINT IF NOT EXISTS FOR (h:Herb) REQUIRE h.name IS UNIQUE;")
    lines.append("CREATE CONSTRAINT IF NOT EXISTS FOR (m:Meridian) REQUIRE m.name IS UNIQUE;")
    lines.append("CREATE CONSTRAINT IF NOT EXISTS FOR (o:Organ) REQUIRE o.name IS UNIQUE;")
    lines.append("CREATE CONSTRAINT IF NOT EXISTS FOR (t:Toxin) REQUIRE t.name IS UNIQUE;")
    lines.append("")

    # 固定本体节点
    lines.append("// ─── 归经节点 ───")
    for node, data in G.nodes(data=True):
        if data.get("node_type") == "meridian":
            name = _esc(data["label"])
            lines.append(f'MERGE (:Meridian {{name: "{name}", color: "{NODE_COLORS["meridian"]}"}});')

    lines.append("")
    lines.append("// ─── 靶器官节点 ───")
    for node, data in G.nodes(data=True):
        if data.get("node_type") == "organ":
            name = _esc(data["label"])
            lines.append(f'MERGE (:Organ {{name: "{name}", color: "{NODE_COLORS["organ"]}"}});')

    lines.append("")
    lines.append("// ─── 毒性成分节点 ───")
    for node, data in G.nodes(data=True):
        if data.get("node_type") == "toxin":
            name = _esc(data["label"])
            desc = _esc(data.get("desc", ""))
            crosses = str(data.get("crosses_placenta", False)).lower()
            cat  = _esc(data.get("category", ""))
            lines.append(
                f'MERGE (:Toxin {{name: "{name}", desc: "{desc}", '
                f'crosses_placenta: {crosses}, category: "{cat}", '
                f'color: "{NODE_COLORS["toxin"]}"}});'
            )

    lines.append("")
    lines.append("// ─── 药材节点 ───")
    herb_nodes = [(n, d) for n, d in G.nodes(data=True) if d.get("node_type") == "herb"]
    # 优先选择有毒性/有禁忌的，再补充其他
    toxic_herbs  = [(n, d) for n, d in herb_nodes if d.get("toxic")]
    normal_herbs = [(n, d) for n, d in herb_nodes if not d.get("toxic")]
    selected_herbs = (toxic_herbs + normal_herbs)[:max_herbs]

    selected_herb_names = {d["label"] for _, d in selected_herbs}

    for node, data in selected_herbs:
        name    = _esc(data["label"])
        toxic   = str(data.get("toxic", False)).lower()
        preg    = str(data.get("pregnancy_safe", True)).lower()
        cat     = _esc(data.get("category", ""))
        max_d   = data.get("max_dosage", 0)
        tox_lv  = _esc(data.get("toxicity_level", ""))
        lines.append(
            f'MERGE (:Herb {{name: "{name}", toxic: {toxic}, '
            f'pregnancy_safe: {preg}, category: "{cat}", '
            f'max_dosage: {max_d}, toxicity_level: "{tox_lv}", '
            f'color: "{NODE_COLORS["herb"]}"}});'
        )

    lines.append("")
    lines.append("// ─── 关系边 ───")

    edge_type_map = {
        "BELONGS_TO_MERIDIAN": ("Herb", "Meridian", "name", "name"),
        "CONTAINS_TOXIN":      ("Herb", "Toxin",    "name", "name"),
        "TOXIN_DAMAGES":       ("Toxin","Organ",     "name", "name"),
        "CROSSES_PLACENTA":    ("Toxin","Organ",     "name", "name"),
        "FORBIDDEN_WITH":      ("Herb", "Herb",      "name", "name"),
        "TARGETS_ORGAN":       ("Herb", "Organ",     "name", "name"),
    }

    written_edges: set[tuple] = set()

    for u, v, data in G.edges(data=True):
        etype = data.get("edge_type", "")
        if etype not in edge_type_map:
            continue

        u_data = G.nodes[u]
        v_data = G.nodes[v]
        u_name = u_data.get("label", "")
        v_name = v_data.get("label", "")

        # 只导出选中药材相关的边
        if u_data.get("node_type") == "herb" and u_name not in selected_herb_names:
            continue
        if v_data.get("node_type") == "herb" and v_name not in selected_herb_names:
            continue

        # 去重（FORBIDDEN_WITH 是双向的）
        edge_key = (etype, u_name, v_name)
        if edge_key in written_edges:
            continue
        written_edges.add(edge_key)

        src_label, dst_label, _, _ = edge_type_map[etype]
        u_esc = _esc(u_name)
        v_esc = _esc(v_name)
        weight = data.get("weight", 1.0)

        lines.append(
            f'MATCH (a:{src_label} {{name: "{u_esc}"}}), (b:{dst_label} {{name: "{v_esc}"}}) '
            f'MERGE (a)-[:{etype} {{weight: {weight}}}]->(b);'
        )

    cypher = "\n".join(lines)
    Path(output_path).write_text(cypher, encoding="utf-8")
    print(f"✓ Cypher 脚本已生成：{output_path}")
    print(f"  节点：{len(selected_herbs)} 药材 + 本体节点")
    print(f"  边数：{len(written_edges)}")
    print()
    print("导入 Neo4j 方法：")
    print("  docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=none neo4j:latest")
    print("  浏览器打开 http://localhost:7474")
    print("  粘贴 Cypher 脚本执行")
    print()
    print("推荐可视化查询（复制到 Neo4j Browser）：")
    print("  // 十八反关系网络")
    print('  MATCH p=(a:Herb)-[:FORBIDDEN_WITH]->(b:Herb) RETURN p LIMIT 50')
    print("  // 毒性路径")
    print('  MATCH p=(h:Herb)-[:CONTAINS_TOXIN]->(t:Toxin)-[:TOXIN_DAMAGES]->(o:Organ) RETURN p LIMIT 30')
    print("  // 胎盘穿透路径")
    print('  MATCH p=(h:Herb)-[:CONTAINS_TOXIN]->(t:Toxin)-[:CROSSES_PLACENTA]->(o:Organ) RETURN p')
    return cypher


def _esc(s: str) -> str:
    return s.replace('"', '\\"').replace("\\", "\\\\")


# ── 独立运行时直接生成 ──
if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from tcm_prescription_audit.knowledge_graph.knowledge_graph import TCMKnowledgeGraph

    base = Path(__file__).parent.parent / "knowledge"
    kg = TCMKnowledgeGraph().build(
        str(base / "herbs_v2.json"),
        str(base / "rules_v2.json"),
    )
    export_cypher(kg, "tcm_graph.cypher")
