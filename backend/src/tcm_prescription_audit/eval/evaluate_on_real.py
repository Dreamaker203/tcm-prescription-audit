"""
evaluate_on_real.py
====================
真实临床数据(TCM-TBOSD)外部评估脚本。

【核心思路】
真实数据集(1000 条)全部为合规处方,理论上不应触发系统的"高危"告警。
我们用这一假设对系统做"误报率"评估:
  - 系统在真实数据上的"通过率"应该尽可能高(理想 95%+)
  - 系统报出的 critical / high 警告应该尽可能少(否则误报多)
  - 对每一类警告做归因分析(是规则太严?知识库不全?ML 假阳性?)

【输出】
  - 总体通过率/误报率统计
  - 三层(Rete/Graph/ML)各自的风险分布
  - 误报案例的特征分布(给论文做案例分析)
  - 与合成数据测试集的指标对比表
  - 4 张图:风险等级分布 / 风险分数直方图 / ML 概率分布 / 误报归因饼图

【运行方式】
  cd backend/src
  python3 -m tcm_prescription_audit.eval.evaluate_on_real \\
        --train /path/to/TCM-TBOSD-train.json \\
        --test  /path/to/TCM-TBOSD-test-A.json \\
        --out   ./eval_real_report.json

  快速试跑(只跑前 20 条):
  python3 -m tcm_prescription_audit.eval.evaluate_on_real \\
        --train /path/to/TCM-TBOSD-train.json --limit 20

【注意】
  - 真实数据无剂量,使用知识库中位剂量代替
  - 患者性别从字段读,妊娠默认 False(数据里几乎没有妊娠样本)
  - 年龄从字符串解析(如 "67岁" → 67)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Optional

# 路径兼容(支持作为脚本或模块运行)
_SRC = Path(__file__).resolve().parent.parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from tcm_prescription_audit.data.load_real_dataset import (
    RealCase, load_dataset,
)
from tcm_prescription_audit.services.audit_service import AuditService


# ─────────────────────────────────────────────────────────────────────────────
# 1. 默认剂量计算(数据集没有剂量字段,用知识库中位剂量代替)
# ─────────────────────────────────────────────────────────────────────────────

def build_default_dosages(herbs_json_path: Path) -> dict[str, float]:
    """
    从 herbs.json 构建每味药的默认剂量字典。
    用 (max_dosage + min_dosage) / 2 作为常用中位值。
    """
    herbs = json.loads(herbs_json_path.read_text(encoding="utf-8"))
    out: dict[str, float] = {}
    for h in herbs:
        name = h.get("name")
        if not name:
            continue
        max_d = float(h.get("max_dosage", 15))
        min_d = float(h.get("min_dosage", 3))
        out[name] = round((max_d + min_d) / 2.0, 1)
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 2. RealCase → audit_service 期望的 prescription 字典
# ─────────────────────────────────────────────────────────────────────────────

def case_to_prescription(case: RealCase,
                          default_doses: dict[str, float]) -> dict:
    """
    把 RealCase 转成 audit_service.audit() 接受的请求格式。
    药材名使用归一化后的(herbs_norm),剂量用知识库中位值。
    未知药材给 8.0 (一个保守的默认值)。
    """
    return {
        "patient_name": f"REAL_{case.case_id}",
        "gender":       "female" if case.sex == "女" else "male",
        "is_pregnant":  False,   # 数据集中几乎没有妊娠样本
        "age":          case.age or 60,
        "herbs": [
            {"name": h, "dosage": default_doses.get(h, 8.0)}
            for h in case.herbs_norm
            if h
        ],
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. 评估主逻辑
# ─────────────────────────────────────────────────────────────────────────────

class RealDataEvaluator:
    """跑现有 AuditService 在真实数据上的表现统计"""

    def __init__(self):
        # 单例 AuditService
        self.service = AuditService.get_instance()
        knowledge_dir = Path(__file__).resolve().parent.parent / "knowledge"
        self.default_doses = build_default_dosages(knowledge_dir / "herbs.json")
        # 已知知识库药材(用于"未知药材率"统计)
        self.kb_herbs: set[str] = set(self.default_doses.keys())

    def evaluate(self, cases: list[RealCase]) -> dict:
        """对 cases 列表做完整评估"""
        n = len(cases)
        results = []

        # 全局统计计数器
        risk_levels: Counter = Counter()
        passed_count = 0
        rete_issue_count = 0
        graph_issue_count = 0
        ml_high_risk_count = 0           # ML 风险分数 ≥ 0.5
        ml_scores: list[float] = []
        ml_forbidden_probs: list[float] = []
        ml_toxic_probs: list[float] = []
        ml_pregnancy_probs: list[float] = []
        unknown_herb_per_case: list[int] = []

        # 误报案例(系统判 high/critical 的)
        false_positives: list[dict] = []

        # 按 severity 分类的 issue 类型分布
        issue_type_counter: Counter = Counter()
        rete_severity_counter: Counter = Counter()

        t0 = time.time()
        for i, case in enumerate(cases):
            # 跳过空处方
            if not case.herbs_norm:
                continue

            # 统计未知药材
            unknown = sum(1 for h in case.herbs_norm if h not in self.kb_herbs)
            unknown_herb_per_case.append(unknown)

            # 转换为 audit 请求
            rx = case_to_prescription(case, self.default_doses)

            try:
                resp = self.service.audit(rx)
            except Exception as e:
                # 即便单条出错也继续
                print(f"  ⚠ case {case.case_id} 异常: {e}")
                continue

            level = resp.get("final_risk_level", "safe")
            score = resp.get("final_risk_score", 0.0)
            risk_levels[level] += 1
            if resp.get("passed", False):
                passed_count += 1

            issues = resp.get("issues", [])
            rete_issue_count += len(issues)
            for iss in issues:
                issue_type_counter[iss.get("type", "unknown")] += 1
                rete_severity_counter[iss.get("severity", "unknown")] += 1

            graph_issues = resp.get("graph_result", {}).get("inferred_issues", [])
            graph_issue_count += len(graph_issues)

            ml_pred = resp.get("ml_prediction")
            if ml_pred:
                ml_score = ml_pred.get("risk_score", 0.0)
                ml_scores.append(ml_score)
                ml_forbidden_probs.append(ml_pred.get("prob_forbidden", 0.0))
                ml_toxic_probs.append(ml_pred.get("prob_toxic", 0.0))
                ml_pregnancy_probs.append(ml_pred.get("prob_pregnancy", 0.0))
                if ml_score >= 0.5:
                    ml_high_risk_count += 1

            # 收集详细记录
            results.append({
                "case_id":   case.case_id,
                "disease":   case.disease,
                "syndromes": case.syndromes,
                "n_herbs":   len(case.herbs_norm),
                "n_unknown": unknown,
                "risk_level":  level,
                "risk_score":  score,
                "passed":      resp.get("passed", False),
                "n_issues":    len(issues),
                "n_graph":     len(graph_issues),
                "ml_score":    ml_pred.get("risk_score") if ml_pred else None,
            })

            # 收集误报案例
            if level in ("critical", "high"):
                false_positives.append({
                    "case_id":   case.case_id,
                    "disease":   case.disease,
                    "syndromes": case.syndromes,
                    "herbs":     case.herbs_norm,
                    "n_unknown": unknown,
                    "risk_level": level,
                    "risk_score": score,
                    "issues":    [
                        {"type": i.get("type"),
                         "severity": i.get("severity"),
                         "description": i.get("description", "")[:200]}
                        for i in issues
                    ],
                    "ml_pred": ml_pred,
                })

            if (i + 1) % 100 == 0:
                elapsed = time.time() - t0
                print(f"  · {i+1}/{n}  ({elapsed:.1f}s, "
                      f"avg {elapsed*1000/(i+1):.0f}ms/条)")

        elapsed = time.time() - t0
        n_real = len(results)
        print(f"\n✓ 完成 {n_real} 条评估,总耗时 {elapsed:.1f}s "
              f"(avg {elapsed*1000/max(n_real,1):.0f}ms/条)")

        # ── 汇总报告 ──────────────────────────────
        report = {
            "n_evaluated": n_real,
            "elapsed_sec": round(elapsed, 1),
            "avg_ms_per_case": round(elapsed * 1000 / max(n_real, 1), 1),

            "通过率": round(passed_count / n_real * 100, 2) if n_real else 0,
            "通过条数": passed_count,
            "未通过条数": n_real - passed_count,

            "风险等级分布": dict(risk_levels),
            "误报数_critical": risk_levels.get("critical", 0),
            "误报数_high":     risk_levels.get("high", 0),
            "误报率_critical+high": round(
                (risk_levels.get("critical", 0) + risk_levels.get("high", 0)) / n_real * 100, 2
            ),

            "Rete层": {
                "总警告数": rete_issue_count,
                "平均每方警告数": round(rete_issue_count / max(n_real, 1), 2),
                "警告类型分布": dict(issue_type_counter),
                "严重度分布":   dict(rete_severity_counter),
            },

            "图推理层": {
                "总警告数":   graph_issue_count,
                "平均每方警告": round(graph_issue_count / max(n_real, 1), 2),
            },

            "ML层": {
                "已运行条数":   len(ml_scores),
                "平均风险分数": round(sum(ml_scores) / max(len(ml_scores), 1), 4),
                "风险分≥0.5的条数": ml_high_risk_count,
                "ML误报率(score≥0.5)": round(
                    ml_high_risk_count / max(len(ml_scores), 1) * 100, 2
                ),
                "平均prob_forbidden": round(sum(ml_forbidden_probs) / max(len(ml_forbidden_probs), 1), 4),
                "平均prob_toxic":     round(sum(ml_toxic_probs)     / max(len(ml_toxic_probs), 1), 4),
                "平均prob_pregnancy": round(sum(ml_pregnancy_probs) / max(len(ml_pregnancy_probs), 1), 4),
            },

            "知识库覆盖": {
                "平均每方未知药材数": round(
                    sum(unknown_herb_per_case) / max(len(unknown_herb_per_case), 1), 2
                ),
                "完全覆盖处方数(0未知)": sum(1 for u in unknown_herb_per_case if u == 0),
                "≥3未知处方数":         sum(1 for u in unknown_herb_per_case if u >= 3),
            },
        }

        # 完整明细 + 误报案例
        return {
            "summary": report,
            "details": results,
            "false_positives": false_positives,
            "ml_score_distribution": ml_scores,
        }


# ─────────────────────────────────────────────────────────────────────────────
# 4. 输出可视化(给论文用的图)
# ─────────────────────────────────────────────────────────────────────────────

def make_plots(report: dict, out_dir: Path):
    """生成 4 张图:风险等级 / 风险分数 / ML 概率 / 误报归因"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.font_manager as fm
        # 中文字体
        for f in ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "AR PL UMing CN", "SimHei"]:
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

    summary = report["summary"]
    out_dir.mkdir(parents=True, exist_ok=True)

    # ── 图 1: 风险等级分布 ──────────────────────
    levels = ["safe", "low", "medium", "high", "critical"]
    dist = summary["风险等级分布"]
    vals = [dist.get(l, 0) for l in levels]
    colors = ["#7fbf7f", "#bce8a4", "#f4d35e", "#ee964b", "#c1272d"]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(levels, vals, color=colors)
    total = sum(vals)
    for bar, v in zip(bars, vals):
        if v > 0:
            ax.text(bar.get_x() + bar.get_width()/2, v + total*0.01,
                    f"{v}\n({v/total*100:.1f}%)",
                    ha="center", fontsize=10)
    ax.set_title("真实数据上的风险等级分布", fontsize=13)
    ax.set_ylabel("处方数")
    ax.set_ylim(0, max(vals) * 1.18)
    plt.tight_layout()
    plt.savefig(out_dir / "real_risk_levels.png", dpi=130, bbox_inches="tight")
    plt.close()

    # ── 图 2: ML 风险分数分布 ──────────────────
    scores = report["ml_score_distribution"]
    if scores:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.hist(scores, bins=30, color="#5B8FB9", edgecolor="white")
        avg = sum(scores)/len(scores)
        ax.axvline(avg, color="red", linestyle="--", alpha=0.7, label=f"均值 {avg:.3f}")
        ax.axvline(0.5, color="orange", linestyle="--", alpha=0.5, label="阈值 0.5")
        ax.set_title("真实数据上 ML 综合风险分数分布", fontsize=13)
        ax.set_xlabel("ML 综合风险分数")
        ax.set_ylabel("处方数")
        ax.legend()
        plt.tight_layout()
        plt.savefig(out_dir / "real_ml_scores.png", dpi=130, bbox_inches="tight")
        plt.close()

    # ── 图 3: 三层 ML 各任务概率分布 ────────────
    detail = report["details"]
    if detail and any(d.get("ml_score") is not None for d in detail):
        # 这里只能拿到综合分数,prob 在 false_positives 里有,这张图先简化
        pass

    # ── 图 4: 误报归因(警告类型分布)──────────
    types = summary["Rete层"]["警告类型分布"]
    if types:
        fig, ax = plt.subplots(figsize=(8, 5))
        items = sorted(types.items(), key=lambda x: -x[1])
        names, vals = zip(*items)
        y = list(range(len(names)))
        ax.barh(y, vals, color="#c97064")
        ax.set_yticks(y)
        ax.set_yticklabels(names, fontsize=10)
        ax.invert_yaxis()
        ax.set_title("真实数据上 Rete 警告类型分布", fontsize=13)
        ax.set_xlabel("出现次数")
        for i, v in enumerate(vals):
            ax.text(v + max(vals) * 0.01, i, str(v), va="center", fontsize=9)
        plt.tight_layout()
        plt.savefig(out_dir / "real_rete_issue_types.png", dpi=130, bbox_inches="tight")
        plt.close()

    print(f"  ✓ 图已保存到: {out_dir}/")


# ─────────────────────────────────────────────────────────────────────────────
# 5. 命令行入口
# ─────────────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True, help="训练集 JSON 路径")
    ap.add_argument("--test",  default=None,    help="测试集 JSON 路径(可选)")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 条(0 = 全部)")
    ap.add_argument("--out",   default="eval_real_report.json", help="结果 JSON 输出")
    ap.add_argument("--plot-dir", default="eval_plots", help="图输出目录")
    args = ap.parse_args()

    # 加载真实数据
    print(f"加载真实数据: {args.train}")
    cases = load_dataset(args.train)
    print(f"  ✓ {len(cases)} 条")
    if args.test:
        cases.extend(load_dataset(args.test))
        print(f"+ {args.test}: 合计 {len(cases)} 条")

    if args.limit > 0:
        cases = cases[:args.limit]
        print(f"  → 限制为前 {args.limit} 条")

    # 评估
    evaluator = RealDataEvaluator()
    report = evaluator.evaluate(cases)

    # 输出 JSON
    out_path = Path(args.out)
    out_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✓ 详细报告已写入: {out_path}")

    # 打印 summary
    summary = report["summary"]
    print()
    print("─" * 60)
    print("【真实数据外部评估结果】")
    print("─" * 60)
    print(f"  评估处方数:         {summary['n_evaluated']}")
    print(f"  通过率:             {summary['通过率']}%  ({summary['通过条数']} 条通过)")
    print(f"  误报率(critical+high): {summary['误报率_critical+high']}%")
    print(f"  风险等级分布:       {summary['风险等级分布']}")
    print(f"  Rete 平均警告数/方: {summary['Rete层']['平均每方警告数']}")
    print(f"  ML 平均风险分数:    {summary['ML层']['平均风险分数']}")
    print(f"  ML 误报率(≥0.5):    {summary['ML层']['ML误报率(score≥0.5)']}%")
    print(f"  平均未知药材数/方:  {summary['知识库覆盖']['平均每方未知药材数']}")
    print(f"  完全覆盖处方数:     {summary['知识库覆盖']['完全覆盖处方数(0未知)']}")

    # 画图
    make_plots(report, Path(args.plot_dir))


if __name__ == "__main__":
    main()