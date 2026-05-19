"""
audit_service.py
三层融合审核服务（Rete + 知识图谱 + ML）

调用链：
  处方输入
    → Rete 引擎（确定性规则，带 UCB 动态重排序）
    → 图推理引擎（间接禁忌发现）
    → ML 融合层（风险评分 + 特征解释）
    → 统一结果输出
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional

# Rete 层
from ..rete.engine       import ReteEngine
from ..rete.rule_compiler import RuleCompiler
from ..rete.patient_session import PatientSession
from ..rete.rule_stats    import RuleStatsTracker
from ..rete.ucb_optimizer  import UCBOptimizer

# 知识图谱层
from ..knowledge_graph.knowledge_graph import TCMKnowledgeGraph
from ..knowledge_graph.graph_reasoner  import GraphReasoner

# ML 层
from ..ml.risk_predictor   import RiskPredictor
from ..ml.dataset_builder  import DatasetBuilder
from ..ml.ml_audit_service import MLAuditService


_BASE = Path(__file__).parent.parent


class AuditService:
    """
    统一审核服务。单例模式：编译一次，无限复用。
    """
    _instance: Optional["AuditService"] = None

    def __init__(self):
        kdir  = _BASE / "knowledge"
        mdir  = _BASE / "models"

        # ── Rete 引擎 ──────────────────────────
        self.engine = ReteEngine(early_stop_on_critical=True)
        compiler = RuleCompiler(
            herbs_path=str(kdir / "herbs.json"),
            rules_path=str(kdir / "rules.json"),
        )
        compiler.compile(self.engine)

        # ── UCB 动态重排序 ──────────────────────
        stats_path = str(mdir / "rule_stats.json")
        self.stats_tracker = RuleStatsTracker(persist_path=stats_path)
        self.ucb_optimizer  = UCBOptimizer(self.stats_tracker)
        self.engine.enable_ucb(self.ucb_optimizer, self.stats_tracker)

        # ── 知识图谱 ──────────────────────────
        self.kg = TCMKnowledgeGraph().build(
            herbs_path=str(kdir / "herbs.json"),
            rules_path=str(kdir / "rules.json"),
        )
        self.graph_reasoner = GraphReasoner(self.kg)

        # ── ML 层 ─────────────────────────────
        self.ml_service = MLAuditService(knowledge_dir=str(kdir))

        print("[AuditService] 初始化完成 ✓")
        print(f"  Rete 节点: {len(self.engine._alpha_nodes)} alpha")
        print(f"  图谱: {self.kg.stats()['total_nodes']} 节点 {self.kg.stats()['total_edges']} 边")
        print(f"  ML: {'就绪' if self.ml_service.ml_ready else '未就绪（请运行 train_model.py）'}")

    @classmethod
    def get_instance(cls) -> "AuditService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ══════════════════════════════════════════
    #  单处方审核
    # ══════════════════════════════════════════
    def audit(self, prescription: dict) -> dict:
        """
        单处方审核（标准模式）。
        prescription 格式见 API 文档。
        """
        fact = self._build_fact(prescription)
        herb_names = [h["name"] for h in fact.get("herb_items", [])]
        dosages    = {h["name"]: h.get("dosage", 0) for h in fact.get("herb_items", [])}
        gender     = fact.get("gender", "male")
        pregnant   = fact.get("is_pregnant", False)

        # 1. ML 预测（先跑，给 Rete 提供 UCB 信号）
        ml_pred = None
        if self.ml_service.ml_ready:
            try:
                X = self.ml_service._builder.extract_for_prescription(
                    herb_names, dosages, gender, pregnant
                )
                ml_result = self.ml_service._predictor.predict(X)
                ml_pred = ml_result.to_dict()
            except Exception:
                pass

        # 2. Rete 审核（UCB 利用 ml_pred 优化排序）
        rete_result = self.engine.run(fact, ml_prediction=ml_pred)

        # 3. 图推理
        graph_result = self.graph_reasoner.reason_for_prescription(herb_names)

        # 4. ML 融合
        fusion = self.ml_service.predict(
            herb_names=herb_names,
            dosages=dosages,
            rete_issues=rete_result.get("issues", []),
            graph_issues=graph_result.get("inferred_issues", []),
            gender=gender,
            pregnant=pregnant,
        )

        return self._build_response(rete_result, graph_result, fusion, prescription)

    def audit_batch(self, prescriptions: list[dict]) -> list[dict]:
        return [self.audit(p) for p in prescriptions]

    # ══════════════════════════════════════════
    #  跨处方审核
    # ══════════════════════════════════════════
    def audit_session(self, patient: str, prescriptions: list[dict]) -> dict:
        import uuid
        session = PatientSession(patient=patient, session_id=str(uuid.uuid4()))
        individual_results = []

        for rx in prescriptions:
            fact = self._build_fact(rx)
            session.add_fact(fact)
            rete_r = self.engine.run(fact)
            individual_results.append({
                "prescription_id": rx.get("prescription_id", ""),
                "rete_result": rete_r,
            })

        cross_result = self.engine.cross_audit(session)

        return {
            "patient":            patient,
            "individual_results": individual_results,
            "cross_audit":        cross_result,
            "summary": (
                f"共审核 {len(prescriptions)} 张处方，"
                f"跨处方发现 {cross_result['total_issues']} 个问题"
            ),
        }

    # ══════════════════════════════════════════
    #  统计与 UCB 报告
    # ══════════════════════════════════════════
    def get_stats(self) -> dict:
        base = self.engine.stats()
        base["kg_stats"] = self.kg.stats()
        base["ml_ready"] = self.ml_service.ml_ready
        return base

    def get_ucb_report(self, herb_names: list[str],
                       ml_prediction: Optional[dict] = None) -> Optional[dict]:
        return self.engine.ucb_report(herb_names, ml_prediction)

    # ══════════════════════════════════════════
    #  内部工具
    # ══════════════════════════════════════════
    def _build_fact(self, rx: dict) -> dict:
        """将 API 请求格式转为 Rete 事实格式"""
        return {
            "patient":      rx.get("patient_name", ""),
            "gender":       rx.get("gender", "male"),
            "is_pregnant":  rx.get("is_pregnant", False),
            "age":          rx.get("age", 0),
            "herb_items": [
                {"name": h["name"], "dosage": float(h.get("dosage", 0))}
                for h in rx.get("herbs", [])
            ],
        }

    def _build_response(self, rete: dict, graph: dict,
                        fusion, prescription: dict) -> dict:
        issues = list(rete.get("issues", []))

        # 附加图推理高危问题
        for gi in graph.get("inferred_issues", []):
            if gi.get("severity") in ("critical", "high"):
                gi["source_layer"] = "graph_reasoning"
                issues.append(gi)

        passed = (
            rete.get("passed", True) and
            len(graph.get("inferred_issues", [])) == 0 and
            fusion.overall_passed
        )

        return {
            "passed":           passed,
            "final_risk_level": fusion.final_risk_level,
            "final_risk_score": fusion.final_risk_score,
            "summary":          fusion.summary,
            "issues":           issues,
            "rete_result":      rete,
            "graph_result": {
                "inferred_issues":   graph.get("inferred_issues", []),
                "pregnancy_risks":   graph.get("pregnancy_risks", []),
                "total_inferred":    graph.get("total_inferred", 0),
            },
            "ml_prediction": fusion.ml_prediction,
            "prescription":  prescription,
        }
