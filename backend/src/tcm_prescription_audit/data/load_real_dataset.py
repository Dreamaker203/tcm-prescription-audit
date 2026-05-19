"""
load_real_dataset.py
====================
TCM-TBOSD 真实临床数据集加载与归一化模块。

功能:
  1. 加载训练集/测试集 JSON
  2. 字段类型清洗(年龄字符串 → int,处方字符串 → list,证型 split)
  3. 药材名归一化(炮制变体 → 原型名)
  4. 输出标准化的 RealCase 对象,供后续:
        - 喂给规则引擎做触发率统计
        - 喂给 ML 模型做外部测试
        - 喂给评估脚本做误报率统计

放置位置建议:
  backend/src/tcm_prescription_audit/data/load_real_dataset.py
  或者:
  scripts/load_real_dataset.py

运行示例:
  python load_real_dataset.py \\
      --train /path/to/TCM-TBOSD-train.json \\
      --test  /path/to/TCM-TBOSD-test-A.json \\
      --out   ./real_cases.json
"""

from __future__ import annotations

import argparse
import ast
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


# ─────────────────────────────────────────────────────────────────────────────
# 1. 药材归一化:剥离加工前缀/后缀,得到原型名
# ─────────────────────────────────────────────────────────────────────────────

# 顺序敏感:长前缀必须排前面,否则 "麸炒" 会被 "麸" 截断
_PROCESS_PREFIXES = (
    "麸炒", "盐炒", "土炒",
    "麸", "酒", "醋", "蜜", "盐", "煅", "焦", "炒", "生", "制", "炙",
)

_NOISE_SUFFIXES = ("片", "粉", "丝")


def normalize_herb(name: str) -> str:
    """
    把炮制变体名归一化为原型名。
    示例:
        "麸炒白术"  → "白术"
        "炙甘草"    → "甘草"
        "三七粉"    → "三七"
        "附片 "     → "附"  ← 注意!这个会出问题,见下面的 SPECIAL_CASES
    """
    n = name.strip()
    if not n:
        return n

    # 特殊处理:某些药名"看起来"像加工形式,实际就是单字药名
    # 这里必须人工指定,避免误剥
    if n in _SPECIAL_KEEP:
        return n

    # 先剥前缀(只剥一层,防止 "酒大黄" → 大 → 误)
    for p in _PROCESS_PREFIXES:
        if n.startswith(p) and len(n) > len(p) + 1:
            n = n[len(p):]
            break

    # 再剥后缀(三七粉 → 三七, 人参片 → 人参)
    for s in _NOISE_SUFFIXES:
        if n.endswith(s) and len(n) > len(s) + 1:
            n = n[: -len(s)]
            break

    return n


# 不应被剥前缀/后缀的药名白名单(防误伤)
_SPECIAL_KEEP = {
    "生地黄",   # "生地黄" 是常用名,不剥成 "地黄"(虽然临床上是同一味,但保留更稳)
    "炙黄芪",   # 保留(炙黄芪 vs 黄芪 算不算同一味,不同药典口径不同,先保留)
    "附片",     # 附片 = 附子加工后切片,其实就是附子,但"附"单字不是药名
    "甘草片",   # 同上,"甘"不是药名
    "黄连片",
}


# ─────────────────────────────────────────────────────────────────────────────
# 2. 字段清洗工具
# ─────────────────────────────────────────────────────────────────────────────

def parse_age(raw: Any) -> int | None:
    """从 '67岁' / '67' / 67 中提取年龄整数"""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    m = re.search(r"(\d+)", str(raw))
    return int(m.group(1)) if m else None


def parse_prescription(raw: str) -> list[str]:
    """
    把字符串形式的处方解析成 list:
        "['茯苓', '川芎', ...]" → ['茯苓', '川芎', ...]
    """
    if isinstance(raw, list):
        return [h.strip() for h in raw]
    try:
        herbs = ast.literal_eval(raw)
        return [str(h).strip() for h in herbs if str(h).strip()]
    except Exception:
        return []


def parse_syndromes(raw: str) -> list[str]:
    """复合证型拆分: '气虚血瘀证|阴虚阳亢证' → ['气虚血瘀证', '阴虚阳亢证']"""
    if not raw:
        return []
    return [s.strip() for s in str(raw).split("|") if s.strip()]


# ─────────────────────────────────────────────────────────────────────────────
# 3. 标准化的病例对象
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class RealCase:
    """标准化后的真实病例,与系统其他模块对接的统一数据结构"""

    case_id: str
    sex: str                           # '男' / '女'
    age: int | None                    # 数值年龄
    occupation: str                    # 职业(原文)
    marital: str                       # 婚姻
    jieqi: str                         # 发病节气
    chief_complaint: str               # 主诉
    symptoms: str                      # 症状
    tcm_inspection: str                # 中医望闻切诊
    medical_history: str               # 病史
    physical_exam: str                 # 体格检查
    aux_exam: str                      # 辅助检查(可能为空)
    disease: str                       # 西医/中医病名
    syndromes: list[str]               # 原子证型列表
    herbs_raw: list[str]               # 处方原文(含炮制名)
    herbs_norm: list[str]              # 处方归一化(原型药材名)

    # 规则引擎/ML 预跑结果(可选,在评估阶段填充)
    rule_triggers: list[str] = field(default_factory=list)
    ml_scores: dict[str, float] = field(default_factory=dict)
    is_safe: bool | None = None
    notes: list[str] = field(default_factory=list)


def to_real_case(raw: dict) -> RealCase:
    """单条原始记录 → RealCase"""
    herbs_raw = parse_prescription(raw.get("处方", ""))
    herbs_norm = [normalize_herb(h) for h in herbs_raw]

    return RealCase(
        case_id        = str(raw.get("ID", "")),
        sex            = str(raw.get("性别", "")).strip(),
        age            = parse_age(raw.get("年龄")),
        occupation     = str(raw.get("职业", "")).strip(),
        marital        = str(raw.get("婚姻", "")).strip(),
        jieqi          = str(raw.get("发病节气", "")).strip(),
        chief_complaint= str(raw.get("主诉", "")).strip(),
        symptoms       = str(raw.get("症状", "")).strip(),
        tcm_inspection = str(raw.get("中医望闻切诊", "")).strip(),
        medical_history= str(raw.get("病史", "")).strip(),
        physical_exam  = str(raw.get("体格检查", "")).strip(),
        aux_exam       = str(raw.get("辅助检查", "") or "").strip(),
        disease        = str(raw.get("疾病", "")).strip(),
        syndromes      = parse_syndromes(raw.get("证型", "")),
        herbs_raw      = herbs_raw,
        herbs_norm     = herbs_norm,
    )


# ─────────────────────────────────────────────────────────────────────────────
# 4. 加载入口
# ─────────────────────────────────────────────────────────────────────────────

def load_dataset(path: str | Path) -> list[RealCase]:
    """加载单个 JSON 文件并返回 RealCase 列表"""
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        raw_list = json.load(f)

    if not isinstance(raw_list, list):
        raise ValueError(f"{path} 不是 JSON 数组")

    cases = [to_real_case(r) for r in raw_list]
    return cases


def load_all(train_path: str | Path,
             test_path: str | Path | None = None) -> tuple[list[RealCase], list[RealCase]]:
    """加载训练集 + 测试集"""
    train = load_dataset(train_path)
    test = load_dataset(test_path) if test_path else []
    return train, test


# ─────────────────────────────────────────────────────────────────────────────
# 5. 知识库覆盖率分析(用现有 herbs_v2.json 做精确比对)
# ─────────────────────────────────────────────────────────────────────────────

def coverage_report(cases: list[RealCase],
                    knowledge_herb_names: set[str]) -> dict:
    """
    生成知识库覆盖率报告。

    Args:
        cases:                  加载好的真实病例
        knowledge_herb_names:   现有知识库中所有药材名(从 herbs_v2.json 读取)

    Returns:
        包含覆盖率、缺失清单、按频次排序的扩充建议
    """
    # 数据集中的药材频次(原型名层面)
    proto_freq: Counter = Counter()
    for case in cases:
        for h in case.herbs_norm:
            proto_freq[h] += 1

    # 缺失药材(数据集里有,但知识库没有)
    missing = {
        h: c for h, c in proto_freq.items()
        if h and h not in knowledge_herb_names
    }

    # 按频次降序的扩充清单
    expand_list = sorted(missing.items(), key=lambda x: -x[1])

    # 按频次门槛分档
    p0_must  = [(h, c) for h, c in expand_list if c >= 20]   # 必须补
    p1_should= [(h, c) for h, c in expand_list if 10 <= c < 20]  # 应当补
    p2_optional=[(h, c) for h, c in expand_list if 5  <= c < 10]   # 可选补

    # 处方覆盖率(每条处方的药材有多少在知识库里)
    full_cover = 0
    partial_cover_rates: list[float] = []
    unknown_per_pres: list[int] = []
    for case in cases:
        if not case.herbs_norm:
            continue
        unknown = [h for h in case.herbs_norm if h not in knowledge_herb_names]
        unknown_per_pres.append(len(unknown))
        cover_rate = 1 - len(unknown) / len(case.herbs_norm)
        partial_cover_rates.append(cover_rate)
        if not unknown:
            full_cover += 1

    n = len(cases)
    avg_cover = sum(partial_cover_rates) / n if n else 0

    return {
        "总样本数": n,
        "数据集药材种类(原型)": len(proto_freq),
        "知识库药材数": len(knowledge_herb_names),
        "缺失药材数": len(missing),
        "完全覆盖处方数": full_cover,
        "完全覆盖处方比例": f"{full_cover/n*100:.1f}%" if n else "—",
        "平均处方覆盖率": f"{avg_cover*100:.1f}%",
        "扩充建议": {
            "P0_必须补充(频次≥20)": [(h, c) for h, c in p0_must],
            "P1_应当补充(频次≥10)": [(h, c) for h, c in p1_should],
            "P2_可选补充(频次≥5)":  [(h, c) for h, c in p2_optional],
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# 6. 命令行入口
# ─────────────────────────────────────────────────────────────────────────────

def _cli():
    ap = argparse.ArgumentParser(description="TCM-TBOSD 真实数据集加载与分析")
    ap.add_argument("--train", required=True, help="训练集 JSON 路径")
    ap.add_argument("--test",  default=None,   help="测试集 JSON 路径(可选)")
    ap.add_argument("--herbs", default=None,
                    help="现有 herbs_v2.json 路径(用于覆盖率分析)")
    ap.add_argument("--out",   default="real_cases.json",
                    help="标准化输出路径")
    ap.add_argument("--report",default="coverage_report.json",
                    help="覆盖率报告输出路径")
    args = ap.parse_args()

    print(f"加载训练集: {args.train}")
    train = load_dataset(args.train)
    print(f"  ✓ {len(train)} 条")

    test: list[RealCase] = []
    if args.test:
        print(f"加载测试集: {args.test}")
        test = load_dataset(args.test)
        print(f"  ✓ {len(test)} 条")

    all_cases = train + test
    print(f"总计: {len(all_cases)} 条标准化病例")

    # 简单统计
    n_disease = len({c.disease for c in all_cases})
    n_syn = len({s for c in all_cases for s in c.syndromes})
    n_herb_raw = len({h for c in all_cases for h in c.herbs_raw})
    n_herb_norm = len({h for c in all_cases for h in c.herbs_norm})
    print(f"  · 疾病种类: {n_disease}")
    print(f"  · 原子证型: {n_syn}")
    print(f"  · 药材数(原文): {n_herb_raw}")
    print(f"  · 药材数(归一化): {n_herb_norm}")

    # 输出标准化数据
    out_path = Path(args.out)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(
            {"train": [asdict(c) for c in train],
             "test":  [asdict(c) for c in test]},
            f, ensure_ascii=False, indent=2,
        )
    print(f"\n✓ 标准化数据已写入: {out_path}")

    # 覆盖率分析(若提供了知识库)
    if args.herbs:
        herbs_path = Path(args.herbs)
        with herbs_path.open("r", encoding="utf-8") as f:
            kb = json.load(f)
        # 兼容两种知识库结构
        if isinstance(kb, list):
            kb_names = {h["name"] if isinstance(h, dict) else str(h) for h in kb}
        elif isinstance(kb, dict) and "herbs" in kb:
            kb_names = {h["name"] if isinstance(h, dict) else str(h) for h in kb["herbs"]}
        elif isinstance(kb, dict):
            kb_names = set(kb.keys())
        else:
            raise ValueError(f"无法识别的知识库结构: {herbs_path}")

        print(f"\n知识库药材数: {len(kb_names)}")
        report = coverage_report(all_cases, kb_names)

        print("─" * 60)
        for k, v in report.items():
            if k == "扩充建议":
                print(f"\n{k}:")
                for tier, items in v.items():
                    print(f"  {tier}: {len(items)} 种")
                    for h, c in items[:10]:
                        print(f"    · {h:<10} 频次 {c}")
                    if len(items) > 10:
                        print(f"    ... 还有 {len(items)-10} 种")
            else:
                print(f"  {k}: {v}")

        report_path = Path(args.report)
        with report_path.open("w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\n✓ 覆盖率报告已写入: {report_path}")
    else:
        print("\n⚠ 未提供 --herbs,跳过覆盖率分析")


if __name__ == "__main__":
    _cli()