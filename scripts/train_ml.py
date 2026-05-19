#!/usr/bin/env python3
"""
scripts/train_ml.py
ML 模型训练脚本（独立运行，无需启动后端）

用法：
  cd backend
  python ../scripts/train_ml.py

输出：
  src/tcm_prescription_audit/models/risk_model.pkl
  src/tcm_prescription_audit/models/ml_eval_report.json
"""
import sys
from pathlib import Path

# 加入 backend/src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "backend" / "src"))

from tcm_prescription_audit.ml.dataset_builder import DatasetBuilder
from tcm_prescription_audit.ml.risk_predictor import RiskPredictor
import json

KDIR = Path(__file__).parent.parent / "backend" / "src" / "tcm_prescription_audit" / "knowledge"
MDIR = Path(__file__).parent.parent / "backend" / "src" / "tcm_prescription_audit" / "models"
MDIR.mkdir(exist_ok=True)

print("=" * 56)
print(" 中医处方智能审核系统 — ML 模型训练")
print("=" * 56)

builder = DatasetBuilder(
    herbs_path    = str(KDIR / "herbs.json"),
    rules_path    = str(KDIR / "rules.json"),
    inferred_path = str(KDIR / "inferred_rules.json"),
    features_path = str(KDIR / "herb_graph_features.json"),
)
X, y_dict, feature_names = builder.build(n_samples=4000)

predictor = RiskPredictor()
predictor.train(X, y_dict, feature_names)
predictor.save(str(MDIR / "risk_model.pkl"))

report = {
    "eval_metrics": predictor.eval_report(),
    "feature_importance": predictor.feature_importance_report(top_k=15),
    "dataset_size": len(X),
    "feature_dim": len(feature_names),
}
(MDIR / "ml_eval_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)

print("\n✓ 训练完成，模型已保存")
print(f"  {MDIR / 'risk_model.pkl'}")
