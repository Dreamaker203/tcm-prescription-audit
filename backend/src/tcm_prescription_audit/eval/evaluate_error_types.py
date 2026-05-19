"""
evaluate_error_types.py
========================
针对六类临床错误分别构造测试集,评估系统对每一类错误的检测能力。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from tcm_prescription_audit.ml.dataset_builder import DatasetBuilder, PrescriptionSample
from tcm_prescription_audit.services.audit_service import AuditService


ERROR_TYPES = ["E1", "E2", "E3", "E4", "E5", "E6"]
ERROR_NAMES = {
    "E1": "形近误写",
    "E2": "同类混淆",
    "E3": "剂量错误",
    "E4": "配伍盲点",
    "E5": "妊娠遗漏",
    "E6": "毒性叠加",
}


def build_test_set(builder: DatasetBuilder, n_per_type: int) -> dict[str, list[PrescriptionSample]]:
    print(f"为 6 类错误各生成 {n_per_type} 条测试样本...")
    out: dict[str, list[PrescriptionSample]] = {}

    injectors = {
        "E1": builder._inject_E1_lookalike,
        "E2": builder._inject_E2_class_confusion,
        "E3": builder._inject_E3_dosage_error,
        "E4": builder._inject_E4_forbidden_pair,
        "E5": builder._inject_E5_pregnancy_oversight,
        "E6": builder._inject_E6_toxic_synergy,
    }

    for err_type in ERROR_TYPES:
        inj = injectors[err_type]
        success = 0
        attempts = 0
        max_attempts = n_per_type * 5
        bucket: list[PrescriptionSample] = []
        while success < n_per_type and attempts < max_attempts:
            attempts += 1
            base = builder._generate_base_prescription()
            injected = inj(base)
            if injected is not None:
                bucket.append(injected)
                success += 1
        out[err_type] = bucket
        print(f"  {err_type} ({ERROR_NAMES[err_type]}): {success}/{n_per_type}")

    out["NONE"] = [builder._generate_base_prescription() for _ in range(n_per_type)]
    print(f"  NONE (对照合规): {n_per_type}")
    return out


def evaluate_set(samples: list[PrescriptionSample], service: AuditService) -> dict:
    detected_strict = 0
    detected_loose = 0
    rete_hits = 0
    graph_hits = 0
    ml_high = 0
    ml_scores: list[float] = []
    rete_severity_counter: Counter = Counter()
    level_counter: Counter = Counter()

    for s in samples:
        rx = {
            "patient_name": "test",
            "gender":       "female" if s.patient_gender == "female" else "male",
            "is_pregnant":  s.patient_pregnant,
            "age":          {"child": 8, "adult": 40, "elder": 70}.get(s.patient_age_group, 40),
            "herbs": [{"name": h, "dosage": s.dosages.get(h, 9.0)} for h in s.herbs],
        }
        try:
            resp = service.audit(rx)
        except Exception:
            continue

        level = resp.get("final_risk_level", "safe")
        level_counter[level] += 1

        if level in ("high", "critical"):
            detected_strict += 1
        if level in ("low", "medium", "high", "critical"):
            detected_loose += 1

        if resp.get("issues"):
            rete_hits += 1
            for iss in resp["issues"]:
                rete_severity_counter[iss.get("severity", "?")] += 1
        if resp.get("graph_result", {}).get("inferred_issues"):
            graph_hits += 1

        ml_pred = resp.get("ml_prediction")
        if ml_pred:
            ml_score = ml_pred.get("risk_score", 0.0)
            ml_scores.append(ml_score)
            if ml_score >= 0.5:
                ml_high += 1

    n = len(samples)
    return {
        "n":                  n,
        "严格检测率":         round(detected_strict / max(n, 1) * 100, 2),
        "宽松检测率":         round(detected_loose / max(n, 1) * 100, 2),
        "Rete触发率":         round(rete_hits / max(n, 1) * 100, 2),
        "图推理触发率":       round(graph_hits / max(n, 1) * 100, 2),
        "ML高风险率":         round(ml_high / max(len(ml_scores), 1) * 100, 2),
        "ML平均分数":         round(sum(ml_scores) / max(len(ml_scores), 1), 4),
        "风险等级分布":       dict(level_counter),
        "Rete严重度分布":     dict(rete_severity_counter),
        "ml_scores":          ml_scores,
    }


def make_plots(report: dict, out_dir: Path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.font_manager as fm
        for f in ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "SimHei"]:
            try:
                fm.findfont(f, fallback_to_default=False)
                plt.rcParams["font.family"] = f
                break
            except Exception:
                continue
        plt.rcParams["axes.unicode_minus"] = False
    except ImportError:
        print("⚠ matplotlib 未安装,跳过画图")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    import numpy as np

    err_keys = ERROR_TYPES + ["NONE"]
    err_labels = [f"{e}\n{ERROR_NAMES[e]}" if e != "NONE" else "NONE\n对照合规"
                   for e in err_keys]

    # ── 图 1: 检测能力矩阵 ──
    metrics = ["严格检测率", "宽松检测率", "Rete触发率", "图推理触发率", "ML高风险率"]
    metric_labels = ["严格检测率\n(high/critical)", "宽松检测率\n(low+)",
                     "Rete 触发率", "图推理触发率", "ML 高风险率\n(score≥0.5)"]

    matrix = []
    for m in metrics:
        row = [report["per_type"][e].get(m, 0) for e in err_keys]
        matrix.append(row)
    arr = np.array(matrix)

    fig, ax = plt.subplots(figsize=(11, 5))
    im = ax.imshow(arr, cmap="RdYlGn_r", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(len(err_keys)))
    ax.set_xticklabels(err_labels, fontsize=10)
    ax.set_yticks(range(len(metric_labels)))
    ax.set_yticklabels(metric_labels, fontsize=10)
    ax.set_title("错误类型 × 检测能力矩阵 (单位: %)", fontsize=13, pad=10)

    for i in range(len(metrics)):
        for j in range(len(err_keys)):
            v = arr[i, j]
            color = "white" if v > 60 else "black"
            ax.text(j, i, f"{v:.1f}", ha="center", va="center",
                    color=color, fontsize=10, fontweight="bold")
    plt.colorbar(im, ax=ax, label="检出率 (%)")
    plt.tight_layout()
    plt.savefig(out_dir / "error_detection_matrix.png", dpi=130, bbox_inches="tight")
    plt.close()
    print(f"✓ 图 1: error_detection_matrix.png")

    # ── 图 2: ML 分数箱型图 ──
    fig, ax = plt.subplots(figsize=(11, 5))
    data = [report["per_type"][e]["ml_scores"] for e in err_keys]
    box = ax.boxplot(data, labels=err_labels, patch_artist=True,
                     medianprops={"color": "black"}, widths=0.6)
    colors = ["#c97064", "#e8b454", "#9b72cb", "#5b8fb9", "#5c8d89", "#73a9d4", "#7fbf7f"]
    for patch, color in zip(box["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)
    ax.axhline(0.5, color="red", linestyle="--", alpha=0.5, label="ML 阈值 0.5")
    ax.set_title("ML 综合风险分数按错误类型分布", fontsize=13)
    ax.set_ylabel("ML 风险分数")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(out_dir / "ml_score_by_error_type.png", dpi=130, bbox_inches="tight")
    plt.close()
    print(f"✓ 图 2: ml_score_by_error_type.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n_per_type", type=int, default=200)
    ap.add_argument("--out", default="./error_detection_report.json")
    ap.add_argument("--plot-dir", default="./error_detection_plots")
    args = ap.parse_args()

    KDIR = _SRC / "tcm_prescription_audit" / "knowledge"
    builder = DatasetBuilder(
        herbs_path    = str(KDIR / "herbs.json"),
        rules_path    = str(KDIR / "rules.json"),
        inferred_path = str(KDIR / "inferred_rules.json"),
        features_path = str(KDIR / "herb_graph_features.json"),
        disease_syndrome_herbs_path = str(KDIR / "disease_syndrome_herbs.json"),
        confusion_maps_path         = str(KDIR / "error_confusion_maps.json"),
    )

    test_sets = build_test_set(builder, args.n_per_type)

    print(f"\n开始 AuditService 评估 {sum(len(v) for v in test_sets.values())} 条样本...")
    service = AuditService.get_instance()

    per_type = {}
    t0 = time.time()
    for err_key, samples in test_sets.items():
        print(f"\n>>> {err_key} ({ERROR_NAMES.get(err_key, '对照')})")
        result = evaluate_set(samples, service)
        per_type[err_key] = result
        for k, v in result.items():
            if k != "ml_scores":
                print(f"    {k}: {v}")

    elapsed = time.time() - t0
    print(f"\n总耗时: {elapsed:.1f}s")

    report = {
        "n_per_type": args.n_per_type,
        "elapsed_sec": round(elapsed, 1),
        "per_type": per_type,
        "error_names": ERROR_NAMES,
    }
    Path(args.out).write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✓ 报告: {args.out}")

    make_plots(report, Path(args.plot_dir))


if __name__ == "__main__":
    main()