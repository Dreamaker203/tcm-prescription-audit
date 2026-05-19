"""
train_model.py
一键训练脚本

运行：python3 -m tcm_prescription_audit.ml.train_model
或：   cd src && python3 -m tcm_prescription_audit.ml.train_model

输出：
  models/risk_model.pkl        训练好的模型
  ml_eval_report.json          评估指标（论文用）
  feature_importance.json      特征重要性（论文图）
"""
import json
import sys
import numpy as np
from pathlib import Path

# 路径兼容
_base = Path(__file__).parent.parent
sys.path.insert(0, str(_base.parent))

from tcm_prescription_audit.ml.dataset_builder import DatasetBuilder
from tcm_prescription_audit.ml.risk_predictor import RiskPredictor

KNOWLEDGE_DIR = _base / "knowledge"
MODEL_DIR     = _base / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)


def train():
    print("=" * 56)
    print(" 中医处方智能审核 — ML 风险预测器训练")
    print("=" * 56)

    # ── Step 1: 合成训练集 ─────────────────────────
    print("\n[1/4] 合成训练数据集...")
    builder = DatasetBuilder(
        herbs_path    = str(KNOWLEDGE_DIR / "herbs.json"),
        rules_path    = str(KNOWLEDGE_DIR / "rules.json"),
        inferred_path = str(KNOWLEDGE_DIR / "inferred_rules.json"),
        features_path = str(KNOWLEDGE_DIR / "herb_graph_features.json"),
        # v2 新增:真实数据风格 + 错误混淆词表
        disease_syndrome_herbs_path = str(KNOWLEDGE_DIR / "disease_syndrome_herbs.json"),
        confusion_maps_path         = str(KNOWLEDGE_DIR / "error_confusion_maps.json"),
    )
    X, y_dict, feature_names = builder.build(n_samples=4000)

    # ── Step 2: 训练 ───────────────────────────────
    print("\n[2/4] 训练多任务 GBDT 模型...")
    predictor = RiskPredictor()
    predictor.train(X, y_dict, feature_names)

    # ── Step 3: 保存模型 ───────────────────────────
    print("\n[3/4] 保存模型...")
    predictor.save(str(MODEL_DIR / "risk_model.pkl"))

    # ── Step 4: 生成评估报告 ───────────────────────
    print("\n[4/4] 生成评估报告...")

    eval_report = predictor.eval_report()
    feat_report = predictor.feature_importance_report(top_k=20)

    # 打印评估表格
    print("\n┌──────────────────────────────────────────────────────┐")
    print("│               模型评估报告（验证集）                    │")
    print("├──────────────┬───────┬───────┬───────┬───────────────┤")
    print("│ 任务         │  AUC  │  F1   │  精确 │  召回         │")
    print("├──────────────┼───────┼───────┼───────┼───────────────┤")
    for task, metrics in eval_report.items():
        if "auc" in metrics:
            print(f"│ {task:<12} │ {metrics['auc']:.3f} │ {metrics['f1']:.3f} │ "
                  f"{metrics['precision']:.3f} │ {metrics['recall']:.3f}         │")
        elif "r2" in metrics:
            print(f"│ {'risk_score':<12} │  R²={metrics['r2']:.3f}  │  MSE={metrics['mse']:.4f}       │")
    print("└──────────────────────────────────────────────────────┘")

    # 特征重要性
    print("\n Top-15 特征重要性（基于置换重要性 Permutation Importance）：")
    print(f"  {'排名':<4} {'特征名':<28} {'中文说明':<22} {'重要性':>8}")
    print("  " + "-" * 66)
    for f in feat_report[:15]:
        print(f"  {f['rank']:<4} {f['feature']:<28} {f['description']:<22} {f['importance']:>8.4f}")

    # 保存 JSON 报告
    report = {
        "eval_metrics":       eval_report,
        "feature_importance": feat_report,
        "dataset_size":       len(X),
        "feature_dim":        len(feature_names),
        "model_arch":         "HistGradientBoosting (MultiTask GBDT)",
        "tasks": ["has_forbidden", "has_toxic", "has_pregnancy", "risk_score"],
    }
    report_path = MODEL_DIR / "ml_eval_report.json"
    feat_path   = MODEL_DIR / "feature_importance.json"

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    feat_path.write_text(json.dumps(feat_report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n  报告已保存: {report_path}")
    print(f"  特征重要性: {feat_path}")

    # ── 推理测试 ────────────────────────────────────
    print("\n=== 推理测试 ===")
    test_cases = [
        {
            "desc": "十八反（甘草+甘遂）",
            "herbs": ["甘草", "甘遂", "茯苓", "白术"],
            "dosages": {"甘草": 10, "甘遂": 1.5, "茯苓": 15, "白术": 10},
            "gender": "male", "pregnant": False,
        },
        {
            "desc": "附子超剂量+妊娠",
            "herbs": ["附子", "干姜", "当归", "白芍"],
            "dosages": {"附子": 25, "干姜": 6, "当归": 10, "白芍": 12},
            "gender": "female", "pregnant": True,
        },
        {
            "desc": "安全处方",
            "herbs": ["黄芪", "白术", "茯苓", "甘草", "大枣"],
            "dosages": {"黄芪": 15, "白术": 10, "茯苓": 15, "甘草": 6, "大枣": 10},
            "gender": "male", "pregnant": False,
        },
        {
            "desc": "藜芦+人参（十八反）",
            "herbs": ["藜芦", "人参", "白术", "茯苓"],
            "dosages": {"藜芦": 0.5, "人参": 6, "白术": 10, "茯苓": 15},
            "gender": "female", "pregnant": False,
        },
    ]

    for tc in test_cases:
        X_test = builder.extract_for_prescription(
            herb_names=tc["herbs"],
            dosages=tc["dosages"],
            gender=tc["gender"],
            pregnant=tc["pregnant"],
        )
        pred = predictor.predict(X_test)
        print(f"\n  [{tc['desc']}]")
        print(f"    风险分数: {pred.risk_score:.3f}  等级: {pred.risk_level.upper()}")
        print(f"    配伍禁忌: {'⚠' if pred.has_forbidden else '✓'}({pred.prob_forbidden:.2f})  "
              f"毒性: {'⚠' if pred.has_toxic else '✓'}({pred.prob_toxic:.2f})  "
              f"妊娠: {'⚠' if pred.has_pregnancy_risk else '✓'}({pred.prob_pregnancy:.2f})")
        if pred.top_features:
            top3 = pred.top_features[:3]
            print(f"    主要风险因子: " +
                  " | ".join(f"{f['description']}={f['value']}" for f in top3))

    print("\n" + "=" * 56)
    print(" 训练完成！模型已就绪。")
    print("=" * 56)

    return predictor, builder


if __name__ == "__main__":
    train()