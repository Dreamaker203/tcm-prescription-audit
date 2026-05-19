"""
ml_audit_service.py
Rete + 知识图谱 + ML 三层融合审核服务

调用链：
  处方输入
    → Rete 引擎（确定性规则）→ 规则命中列表
    → 图推理（间接禁忌）     → 推理发现列表
    → ML 预测（风险评分）    → 风险分数 + 特征贡献
    → FusionResult（统一输出）
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from .dataset_builder import DatasetBuilder
from .risk_predictor  import RiskPredictor, RiskPrediction


@dataclass
class FusionAuditResult:
    """三层融合审核结果"""
    # Rete 确定性结果
    rete_issues: list[dict] = field(default_factory=list)
    rete_passed: bool = True

    # 图推理结果
    graph_issues: list[dict] = field(default_factory=list)

    # ML 概率预测
    ml_prediction: Optional[dict] = None

    # 融合最终结论
    final_risk_level: str = "safe"    # critical/high/medium/low/safe
    final_risk_score: float = 0.0
    overall_passed: bool = True
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "final_risk_level":  self.final_risk_level,
            "final_risk_score":  round(self.final_risk_score, 4),
            "overall_passed":    self.overall_passed,
            "summary":           self.summary,
            "rete_issues":       self.rete_issues,
            "graph_issues":      self.graph_issues,
            "ml_prediction":     self.ml_prediction,
            "layers": {
                "rete":  len(self.rete_issues) > 0,
                "graph": len(self.graph_issues) > 0,
                "ml":    self.ml_prediction is not None,
            }
        }


class MLAuditService:
    """
    三层融合审核服务，在现有 AuditService 基础上叠加 ML 层。
    设计为可选增强：ML 不可用时退化为纯 Rete 模式。
    """

    def __init__(self, knowledge_dir: str):
        self._kdir = Path(knowledge_dir)
        self._predictor: Optional[RiskPredictor] = None
        self._builder:   Optional[DatasetBuilder] = None
        self._ml_ready = False
        self._load_ml()

    def _load_ml(self):
        model_path = self._kdir.parent / "models" / "risk_model.pkl"
        if not model_path.exists():
            print(f"[MLAuditService] 模型文件不存在: {model_path}")
            print("[MLAuditService] 运行 python3 -m tcm_prescription_audit.ml.train_model 先训练")
            return

        try:
            self._predictor = RiskPredictor.load(str(model_path))
            self._builder   = DatasetBuilder(
                herbs_path    = str(self._kdir / "herbs.json"),
                rules_path    = str(self._kdir / "rules.json"),
                inferred_path = str(self._kdir / "inferred_rules.json"),
                features_path = str(self._kdir / "herb_graph_features.json"),
            )
            self._ml_ready = True
            print("[MLAuditService] ML 模型加载成功 ✓")
        except Exception as e:
            print(f"[MLAuditService] ML 加载失败: {e}")

    def predict(
        self,
        herb_names: list[str],
        dosages: dict[str, float],
        rete_issues: list[dict],
        graph_issues: list[dict],
        gender: str = "male",
        pregnant: bool = False,
        age_group: str = "adult",
    ) -> FusionAuditResult:
        """
        融合三层结果，返回最终审核结论。
        rete_issues:  Rete 引擎已发现的问题列表
        graph_issues: 图推理发现的问题列表
        """
        result = FusionAuditResult(
            rete_issues  = rete_issues,
            graph_issues = graph_issues,
            rete_passed  = len(rete_issues) == 0,
        )

        # ── ML 预测 ────────────────────────────────
        if self._ml_ready and herb_names:
            try:
                X = self._builder.extract_for_prescription(
                    herb_names=herb_names,
                    dosages=dosages,
                    gender=gender,
                    pregnant=pregnant,
                    age_group=age_group,
                )
                pred: RiskPrediction = self._predictor.predict(X)
                result.ml_prediction = pred.to_dict()
            except Exception as e:
                print(f"[MLAuditService] ML 预测异常: {e}")
                result.ml_prediction = None

        # ── 融合决策 ──────────────────────────────
        result.final_risk_level, result.final_risk_score = \
            self._fuse(result.rete_issues, result.graph_issues, result.ml_prediction)

        result.overall_passed = result.final_risk_level in ("safe", "low")
        result.summary = self._build_summary(result)

        return result

    def _fuse(
        self,
        rete_issues: list[dict],
        graph_issues: list[dict],
        ml_pred: Optional[dict],
    ) -> tuple[str, float]:
        """
        融合策略：
          - Rete critical → 直接 critical（规则优先）
          - Rete high 或 ML≥0.75 → high
          - 图推理 high 且 ML≥0.55 → high（双重确认）
          - 仅 ML 中等风险 → medium（单独ML不直接high）
          - 全部无问题 → safe
        """
        # Rete 层
        sev_map = {"critical": 4, "high": 3, "medium": 2, "low": 1, "safe": 0}
        rete_max_sev = 0
        for issue in rete_issues:
            s = issue.get("severity", "low")
            rete_max_sev = max(rete_max_sev, sev_map.get(s, 0))

        if rete_max_sev >= 4:
            return "critical", 0.98

        # ML 层
        ml_score = ml_pred.get("risk_score", 0.0) if ml_pred else 0.0
        ml_level = ml_pred.get("risk_level", "safe") if ml_pred else "safe"

        # 图推理层
        graph_max_sev = 0
        for issue in graph_issues:
            s = issue.get("severity", "low")
            graph_max_sev = max(graph_max_sev, sev_map.get(s, 0))

        # 融合分数（加权）
        rete_score  = [0.0, 0.2, 0.45, 0.7, 0.95][min(rete_max_sev, 4)]
        graph_score = [0.0, 0.1, 0.30, 0.5, 0.80][min(graph_max_sev, 4)]

        combined = (
            0.50 * rete_score  +
            0.30 * ml_score    +
            0.20 * graph_score
        )

        # 等级判断
        if rete_max_sev >= 3 or (ml_score >= 0.75 and rete_max_sev >= 2):
            level = "high"
        elif combined >= 0.55 or (graph_max_sev >= 3 and ml_score >= 0.55):
            level = "high"
        elif combined >= 0.35:
            level = "medium"
        elif combined >= 0.15:
            level = "low"
        else:
            level = "safe"

        return level, round(combined, 4)

    def _build_summary(self, result: FusionAuditResult) -> str:
        parts = []
        if result.rete_issues:
            crit = [i for i in result.rete_issues if i.get("severity") == "critical"]
            high = [i for i in result.rete_issues if i.get("severity") == "high"]
            if crit:  parts.append(f"规则引擎发现 {len(crit)} 个危急问题")
            if high:  parts.append(f"{len(high)} 个严重问题")
        if result.graph_issues:
            parts.append(f"知识图谱推理发现 {len(result.graph_issues)} 个潜在风险")
        if result.ml_prediction:
            score = result.ml_prediction.get("risk_score", 0)
            parts.append(f"ML 综合风险评分 {score:.2f}")
        if not parts:
            parts.append("未发现明确风险")
        return "；".join(parts) + f"，综合风险等级：{result.final_risk_level.upper()}"

    @property
    def ml_ready(self) -> bool:
        return self._ml_ready
