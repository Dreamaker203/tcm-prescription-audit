"""
dataset_builder.py
====================
训练数据合成器 v2 —— 知识驱动的临床异常处方合成

【核心思想】
针对医疗异常样本稀缺的现实困境(违规处方涉及医疗事故,医院不会公开),
本模块采用 Synthetic-to-Real Transfer 范式,结合三类知识源合成训练样本:

  1. 真实数据风格基础处方
     - 从 TCM-TBOSD 1000 条真实处方学习 (疾病, 证型) → 高频药材分布
     - 处方规模采样自真实数据 N(15.2, 3.8),限定 [10, 21] 区间
     - 这部分处方"看起来像真实处方",作为合规负样本

  2. 六类临床错误注入(对基础处方做扰动)
     E1 形近误写: 把一味药换成形近药(如 山茱萸 ↔ 吴茱萸)
     E2 同类混淆: 把一味药换成同类药(如 川贝母 ↔ 浙贝母)
     E3 剂量错误: 漏 0 或多 0(如 9g → 90g, 30g → 3g)
     E4 配伍盲点: 加入十八反/十九畏对(如 半夏+附子)
     E5 妊娠遗漏: 给孕妇方注入妊娠禁用药
     E6 毒性叠加: 多味同器官靶向毒药并用

  3. 知识库与规则的结构化标签
     每个样本带 error_type 字段,记录注入了哪类错误,便于细粒度评估
"""
from __future__ import annotations
import json
import random
import itertools
import numpy as np
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PrescriptionSample:
    """单个处方样本"""
    herbs: list[str]
    dosages: dict[str, float]
    patient_gender: str = "male"
    patient_pregnant: bool = False
    patient_age_group: str = "adult"
    risk_score: float = 0.0
    has_forbidden: bool = False
    has_toxic: bool = False
    has_pregnancy_risk: bool = False
    error_type: str = "NONE"
    error_detail: str = ""
    disease: str = ""
    syndrome: str = ""
    violated_rules: list[str] = field(default_factory=list)
    features: Optional[np.ndarray] = None


class DatasetBuilder:
    """
    从知识库 + 真实数据风格 + 临床错误模式合成处方训练集。
    调用 build() 返回 (X, y_dict, feature_names)。
    """

    # 处方规模分布(来自 TCM-TBOSD 真实数据统计)
    PRESCRIPTION_SIZE_MEAN = 15.2
    PRESCRIPTION_SIZE_STD = 3.8
    PRESCRIPTION_SIZE_MIN = 10
    PRESCRIPTION_SIZE_MAX = 21

    # 6 类错误的目标占比(在错误样本中的内部分布)
    ERROR_RATIOS = {
        "E1": 0.10,
        "E2": 0.12,
        "E3": 0.20,
        "E4": 0.25,
        "E5": 0.15,
        "E6": 0.18,
    }

    def __init__(self, herbs_path: str, rules_path: str,
                 inferred_path: str, features_path: str,
                 disease_syndrome_herbs_path: Optional[str] = None,
                 confusion_maps_path: Optional[str] = None):
        self.herbs    = json.loads(Path(herbs_path).read_text(encoding="utf-8"))
        self.rules    = json.loads(Path(rules_path).read_text(encoding="utf-8"))
        self.inferred = json.loads(Path(inferred_path).read_text(encoding="utf-8"))
        self.feat_raw = json.loads(Path(features_path).read_text(encoding="utf-8"))

        self.herb_map: dict[str, dict] = {h["name"]: h for h in self.herbs}
        self.feat_map: dict[str, dict] = {f["herb"]: f for f in self.feat_raw}
        self.feature_names: list[str] = []

        self._forbidden_pairs: set[tuple] = set()
        self._toxic_herbs: dict[str, float] = {}
        self._pregnancy_herbs: set[str] = set()
        self._index_rules()

        self.safe_herbs: list[str] = []
        self.risky_herbs: list[str] = []
        self._classify_herbs()

        # 真实数据统计
        self.ds_herb_freq: dict[tuple, dict[str, int]] = {}
        self.ds_weight:    dict[tuple, int] = {}
        if disease_syndrome_herbs_path and Path(disease_syndrome_herbs_path).exists():
            self._load_real_data_distribution(disease_syndrome_herbs_path)

        # 形近/同类混淆词表
        self.shape_map:   dict[str, list[str]] = {}
        self.confuse_map: dict[str, list[str]] = {}
        if confusion_maps_path and Path(confusion_maps_path).exists():
            data = json.loads(Path(confusion_maps_path).read_text(encoding="utf-8"))
            self.shape_map   = data.get("形近映射", {})
            self.confuse_map = data.get("同类混淆映射", {})

        random.seed(42)
        np.random.seed(42)

    def _load_real_data_distribution(self, path: str):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for ds_key, freq_dict in data.get("疾病证型_药材频次", {}).items():
            d, s = ds_key.split("|")
            self.ds_herb_freq[(d, s)] = freq_dict
        for ds_key, cnt in data.get("疾病证型分布", {}).items():
            d, s = ds_key.split("|")
            self.ds_weight[(d, s)] = cnt

    def _index_rules(self):
        for r in self.rules:
            t = r.get("type", "")
            if t == "forbidden_combination":
                a, b = r.get("herb_a", ""), r.get("herb_b", "")
                if a and b:
                    self._forbidden_pairs.add(tuple(sorted([a, b])))
            elif t == "toxic_herb":
                h = r.get("herb", "")
                if h:
                    self._toxic_herbs[h] = r.get("max_safe_dosage", 999)
            elif t == "pregnancy_forbidden":
                for h in r.get("forbidden_herbs", []):
                    self._pregnancy_herbs.add(h)

        for r in self.inferred:
            if r.get("severity") == "high" and r.get("type") == "forbidden_combination":
                a, b = r.get("herb_a", ""), r.get("herb_b", "")
                if a and b:
                    self._forbidden_pairs.add(tuple(sorted([a, b])))

    def _classify_herbs(self):
        for h in self.herbs:
            name = h["name"]
            if (name in self._pregnancy_herbs or
                h.get("toxic") or
                name in self._toxic_herbs or
                h.get("forbidden_with")):
                self.risky_herbs.append(name)
            else:
                self.safe_herbs.append(name)

    # ══════════════════════════════════════════════════════════════════════
    #  特征提取
    # ══════════════════════════════════════════════════════════════════════

    def _extract_features(self, sample: PrescriptionSample) -> np.ndarray:
        herbs = sample.herbs
        dosages = sample.dosages
        n = len(herbs)

        # A. 处方结构特征(6 维)
        doses_list = [dosages.get(h, 5.0) for h in herbs]
        toxic_count = sum(1 for h in herbs if self.herb_map.get(h, {}).get("toxic"))
        struct = [
            n,
            np.mean(doses_list),
            np.max(doses_list),
            np.sum(doses_list),
            toxic_count,
            toxic_count / max(n, 1),
        ]

        # B. 图特征聚合(24 维)
        graph_keys = [
            "out_degree", "in_degree", "toxin_count", "forbidden_count",
            "pagerank", "is_toxic", "pregnancy_unsafe",
            "targets_heart", "targets_liver", "targets_kidney",
            "targets_nerve", "crosses_placenta",
        ]
        herb_vecs = []
        for h in herbs:
            f = self.feat_map.get(h, {})
            herb_vecs.append([float(f.get(k, 0)) for k in graph_keys])
        mat = np.array(herb_vecs) if herb_vecs else np.zeros((1, len(graph_keys)))
        graph_feats = list(mat.max(axis=0)) + list(mat.mean(axis=0))

        # C. 配伍风险特征(8 维)
        forbidden_count = 0
        for ha, hb in itertools.combinations(herbs, 2):
            if tuple(sorted([ha, hb])) in self._forbidden_pairs:
                forbidden_count += 1

        overdose_count = 0
        for h in herbs:
            max_safe = self._toxic_herbs.get(h, 999)
            if dosages.get(h, 0) > max_safe:
                overdose_count += 1

        preg_herb_count = sum(1 for h in herbs if h in self._pregnancy_herbs)
        placenta_count = sum(1 for h in herbs if self.feat_map.get(h, {}).get("crosses_placenta", 0))
        shared_organ_cnt = self._count_shared_organs(herbs)

        combo_feats = [
            forbidden_count,
            forbidden_count / max(n * (n - 1) / 2, 1),
            overdose_count,
            preg_herb_count,
            placenta_count,
            shared_organ_cnt,
            len(herbs),
            max(doses_list) / 30.0,
        ]

        # D. 患者上下文(4 维)
        patient_feats = [
            1.0 if sample.patient_gender == "female" else 0.0,
            1.0 if sample.patient_pregnant else 0.0,
            {"child": 0.2, "adult": 0.5, "elder": 0.8}.get(sample.patient_age_group, 0.5),
            1.0 if sample.patient_pregnant and preg_herb_count > 0 else 0.0,
        ]

        vec = struct + graph_feats + combo_feats + patient_feats
        return np.array(vec, dtype=np.float32)

    def _count_shared_organs(self, herbs: list[str]) -> int:
        organ_map: dict[str, list[str]] = {}
        for h in herbs:
            f = self.feat_map.get(h, {})
            for o in ["targets_heart", "targets_liver", "targets_kidney", "targets_nerve"]:
                if f.get(o, 0):
                    organ_map.setdefault(o, []).append(h)
        return sum(1 for hs in organ_map.values() if len(hs) >= 2)

    def _get_feature_names(self) -> list[str]:
        struct = ["n_herbs", "mean_dose", "max_dose", "total_dose", "toxic_n", "toxic_ratio"]
        graph_keys = ["out_deg", "in_deg", "toxin_n", "forbidden_n", "pagerank",
                      "is_toxic", "preg_unsafe", "tgt_heart", "tgt_liver",
                      "tgt_kidney", "tgt_nerve", "crosses_placenta"]
        graph = [f"max_{k}" for k in graph_keys] + [f"mean_{k}" for k in graph_keys]
        combo = ["forbidden_pairs", "forbidden_density", "overdose_n",
                 "preg_herb_n", "placenta_n", "shared_organ_n", "n_herbs2", "max_dose_norm"]
        patient = ["is_female", "is_pregnant", "age_group", "preg_risk_combined"]
        return struct + graph + combo + patient

    # ══════════════════════════════════════════════════════════════════════
    #  剂量
    # ══════════════════════════════════════════════════════════════════════

    def _make_random_dosages(self, herbs: list[str]) -> dict[str, float]:
        out = {}
        for h in herbs:
            info = self.herb_map.get(h, {})
            max_d = info.get("max_dosage", 15)
            min_d = info.get("min_dosage", 3)
            out[h] = round(random.uniform(min_d, max_d * 0.9), 1)
        return out

    # ══════════════════════════════════════════════════════════════════════
    #  阶段 1:基础处方生成
    # ══════════════════════════════════════════════════════════════════════

    def _sample_prescription_size(self) -> int:
        size = int(round(np.random.normal(
            self.PRESCRIPTION_SIZE_MEAN,
            self.PRESCRIPTION_SIZE_STD,
        )))
        return max(self.PRESCRIPTION_SIZE_MIN,
                   min(self.PRESCRIPTION_SIZE_MAX, size))

    def _generate_base_prescription(self) -> PrescriptionSample:
        target_size = self._sample_prescription_size()

        if self.ds_herb_freq:
            # 1. 按真实数据分布加权抽 (疾病, 证型)
            ds_keys = list(self.ds_weight.keys())
            ds_weights = [self.ds_weight[k] for k in ds_keys]
            picked = random.choices(ds_keys, weights=ds_weights, k=1)[0]
            disease, syndrome = picked

            # 2. 在该组合的高频药中按频次采样核心药(占处方 70%)
            freq_dict = self.ds_herb_freq[picked]
            valid = [(h, f) for h, f in freq_dict.items() if h in self.herb_map]
            if not valid:
                return self._generate_random_safe_prescription(target_size)

            valid.sort(key=lambda x: -x[1])
            top_n = min(20, len(valid))
            top_pool = valid[:top_n]
            top_herbs = [h for h, _ in top_pool]
            top_weights = [f for _, f in top_pool]

            n_core = int(target_size * 0.7)
            n_core = min(n_core, len(top_herbs))
            core = list(np.random.choice(
                top_herbs, size=n_core, replace=False,
                p=np.array(top_weights) / sum(top_weights),
            ))

            n_extra = target_size - len(core)
            extra_pool = [h for h in self.safe_herbs if h not in core]
            extra = random.sample(extra_pool, min(n_extra, len(extra_pool)))

            herb_list = list(set(core) | set(extra))[:target_size]
        else:
            return self._generate_random_safe_prescription(target_size)

        dosages = self._make_random_dosages(herb_list)
        return PrescriptionSample(
            herbs=herb_list,
            dosages=dosages,
            patient_gender=random.choice(["male", "female"]),
            patient_age_group=random.choice(["adult", "adult", "elder"]),
            disease=disease,
            syndrome=syndrome,
            risk_score=random.uniform(0.0, 0.15),
            error_type="NONE",
        )

    def _generate_random_safe_prescription(self, size: int) -> PrescriptionSample:
        herb_list = random.sample(self.safe_herbs, min(size, len(self.safe_herbs)))
        dosages = self._make_random_dosages(herb_list)
        return PrescriptionSample(
            herbs=herb_list, dosages=dosages,
            patient_gender=random.choice(["male", "female"]),
            patient_age_group=random.choice(["adult", "adult", "elder"]),
            risk_score=random.uniform(0.0, 0.15),
            error_type="NONE",
        )

    # ══════════════════════════════════════════════════════════════════════
    #  阶段 2:六类错误注入
    # ══════════════════════════════════════════════════════════════════════

    def _check_violations(self, herbs: list[str], dosages: dict[str, float],
                          is_pregnant: bool) -> tuple[bool, bool, bool]:
        """检查处方是否触发已知违规(用于扰动后的标签校正)"""
        has_forbidden = any(
            tuple(sorted([a, b])) in self._forbidden_pairs
            for a, b in itertools.combinations(herbs, 2)
        )
        has_toxic = any(
            dosages.get(h, 0) > self._toxic_herbs.get(h, 999)
            for h in herbs
        )
        has_pregnancy = is_pregnant and any(
            h in self._pregnancy_herbs for h in herbs
        )
        return has_forbidden, has_toxic, has_pregnancy

    def _inject_E1_lookalike(self, base: PrescriptionSample) -> Optional[PrescriptionSample]:
        candidates = [h for h in base.herbs if h in self.shape_map and self.shape_map[h]]
        if not candidates:
            return None
        target = random.choice(candidates)
        replacement = random.choice(self.shape_map[target])
        if replacement == target or replacement in base.herbs:
            return None

        new_herbs = [replacement if h == target else h for h in base.herbs]
        new_dosages = {(replacement if h == target else h): d
                       for h, d in base.dosages.items()}
        info = self.herb_map.get(replacement, {})
        new_dosages[replacement] = round(
            random.uniform(info.get("min_dosage", 3), info.get("max_dosage", 15) * 0.9), 1
        )

        has_forbidden, has_toxic, has_pregnancy = self._check_violations(
            new_herbs, new_dosages, base.patient_pregnant
        )

        return PrescriptionSample(
            herbs=new_herbs,
            dosages=new_dosages,
            patient_gender=base.patient_gender,
            patient_pregnant=base.patient_pregnant,
            patient_age_group=base.patient_age_group,
            disease=base.disease, syndrome=base.syndrome,
            error_type="E1",
            error_detail=f"{target}→{replacement}",
            has_forbidden=has_forbidden,
            has_toxic=has_toxic,
            has_pregnancy_risk=has_pregnancy,
            risk_score=(0.4 if any([has_forbidden, has_toxic, has_pregnancy])
                        else random.uniform(0.15, 0.30)),
            violated_rules=[f"形近误写:{target}→{replacement}"],
        )

    def _inject_E2_class_confusion(self, base: PrescriptionSample) -> Optional[PrescriptionSample]:
        candidates = [h for h in base.herbs if h in self.confuse_map and self.confuse_map[h]]
        if not candidates:
            return None
        target = random.choice(candidates)
        replacement = random.choice(self.confuse_map[target])
        if replacement == target or replacement in base.herbs:
            return None

        new_herbs = [replacement if h == target else h for h in base.herbs]
        new_dosages = {(replacement if h == target else h): d
                       for h, d in base.dosages.items()}
        info = self.herb_map.get(replacement, {})
        new_dosages[replacement] = round(
            random.uniform(info.get("min_dosage", 3), info.get("max_dosage", 15) * 0.9), 1
        )

        has_forbidden, has_toxic, has_pregnancy = self._check_violations(
            new_herbs, new_dosages, base.patient_pregnant
        )

        return PrescriptionSample(
            herbs=new_herbs,
            dosages=new_dosages,
            patient_gender=base.patient_gender,
            patient_pregnant=base.patient_pregnant,
            patient_age_group=base.patient_age_group,
            disease=base.disease, syndrome=base.syndrome,
            error_type="E2",
            error_detail=f"{target}→{replacement}",
            has_forbidden=has_forbidden,
            has_toxic=has_toxic,
            has_pregnancy_risk=has_pregnancy,
            risk_score=(0.4 if any([has_forbidden, has_toxic, has_pregnancy])
                        else random.uniform(0.15, 0.30)),
            violated_rules=[f"同类混淆:{target}→{replacement}"],
        )

    def _inject_E3_dosage_error(self, base: PrescriptionSample) -> PrescriptionSample:
        target = random.choice(base.herbs)
        old_dose = base.dosages.get(target, 9.0)

        if random.random() < 0.7:
            new_dose = round(old_dose * 10, 1)
            err_kind = "多0"
        else:
            new_dose = round(old_dose / 10, 1)
            err_kind = "漏0"

        new_dosages = dict(base.dosages)
        new_dosages[target] = new_dose

        has_forbidden, has_toxic, has_pregnancy = self._check_violations(
            base.herbs, new_dosages, base.patient_pregnant
        )

        info = self.herb_map.get(target, {})
        max_d = info.get("max_dosage", 15)
        if new_dose > max_d * 1.5:
            has_toxic = True

        return PrescriptionSample(
            herbs=list(base.herbs),
            dosages=new_dosages,
            patient_gender=base.patient_gender,
            patient_pregnant=base.patient_pregnant,
            patient_age_group=base.patient_age_group,
            disease=base.disease, syndrome=base.syndrome,
            error_type="E3",
            error_detail=f"{target}({err_kind}):{old_dose}→{new_dose}",
            has_forbidden=has_forbidden,
            has_toxic=has_toxic,
            has_pregnancy_risk=has_pregnancy,
            risk_score=(random.uniform(0.55, 0.85) if has_toxic
                        else random.uniform(0.10, 0.25)),
            violated_rules=[f"剂量{err_kind}:{target} {old_dose}→{new_dose}"],
        )

    def _inject_E4_forbidden_pair(self, base: PrescriptionSample) -> Optional[PrescriptionSample]:
        if not self._forbidden_pairs:
            return None
        forbidden_list = list(self._forbidden_pairs)
        prefer = [p for p in forbidden_list if p[0] in base.herbs or p[1] in base.herbs]
        pair = random.choice(prefer if prefer else forbidden_list)
        a, b = pair

        if a not in self.herb_map or b not in self.herb_map:
            return None

        new_herbs = list(set(base.herbs) | {a, b})
        new_dosages = dict(base.dosages)
        for h in (a, b):
            if h not in new_dosages:
                info = self.herb_map[h]
                new_dosages[h] = round(
                    random.uniform(info.get("min_dosage", 3), info.get("max_dosage", 15) * 0.9), 1
                )

        return PrescriptionSample(
            herbs=new_herbs,
            dosages=new_dosages,
            patient_gender=base.patient_gender,
            patient_pregnant=base.patient_pregnant,
            patient_age_group=base.patient_age_group,
            disease=base.disease, syndrome=base.syndrome,
            error_type="E4",
            error_detail=f"{a}+{b}",
            has_forbidden=True,
            risk_score=random.uniform(0.65, 0.95),
            violated_rules=[f"十八反/十九畏:{a}+{b}"],
        )

    def _inject_E5_pregnancy_oversight(self, base: PrescriptionSample) -> Optional[PrescriptionSample]:
        preg_pool = list(self._pregnancy_herbs & set(self.herb_map.keys()))
        if not preg_pool:
            return None

        n_preg = random.randint(1, 2)
        preg_to_add = random.sample(preg_pool, min(n_preg, len(preg_pool)))
        new_herbs = list(set(base.herbs) | set(preg_to_add))
        new_dosages = dict(base.dosages)
        for h in preg_to_add:
            if h not in new_dosages:
                info = self.herb_map.get(h, {})
                new_dosages[h] = round(
                    random.uniform(info.get("min_dosage", 3), info.get("max_dosage", 15) * 0.9), 1
                )

        return PrescriptionSample(
            herbs=new_herbs,
            dosages=new_dosages,
            patient_gender="female",
            patient_pregnant=True,
            patient_age_group="adult",
            disease=base.disease, syndrome=base.syndrome,
            error_type="E5",
            error_detail=f"孕妇+{','.join(preg_to_add)}",
            has_pregnancy_risk=True,
            risk_score=random.uniform(0.60, 0.90),
            violated_rules=[f"妊娠禁用药:{','.join(preg_to_add)}"],
        )

    def _inject_E6_toxic_synergy(self, base: PrescriptionSample) -> Optional[PrescriptionSample]:
        organ_groups = {"heart": [], "liver": [], "kidney": [], "nerve": []}
        for h in self.herb_map:
            info = self.herb_map.get(h, {})
            feat = self.feat_map.get(h, {})
            is_toxic = (info.get("toxic") or
                        h in self._toxic_herbs or
                        feat.get("is_toxic"))
            if not is_toxic:
                continue
            for organ in organ_groups:
                if feat.get(f"targets_{organ}", 0):
                    organ_groups[organ].append(h)

        viable = [(o, hs) for o, hs in organ_groups.items() if len(hs) >= 2]
        if not viable:
            return None

        organ, pool = random.choice(viable)
        n_pick = random.randint(2, min(3, len(pool)))
        toxic_to_add = random.sample(pool, n_pick)

        new_herbs = list(set(base.herbs) | set(toxic_to_add))
        new_dosages = dict(base.dosages)
        for h in toxic_to_add:
            info = self.herb_map.get(h, {})
            new_dosages[h] = round(
                random.uniform(info.get("min_dosage", 3), info.get("max_dosage", 15) * 0.8), 1
            )

        return PrescriptionSample(
            herbs=new_herbs,
            dosages=new_dosages,
            patient_gender=base.patient_gender,
            patient_pregnant=base.patient_pregnant,
            patient_age_group=base.patient_age_group,
            disease=base.disease, syndrome=base.syndrome,
            error_type="E6",
            error_detail=f"{organ}毒叠加:{','.join(toxic_to_add)}",
            has_toxic=True,
            risk_score=random.uniform(0.50, 0.80),
            violated_rules=[f"{organ}毒性叠加:{','.join(toxic_to_add)}"],
        )

    # ══════════════════════════════════════════════════════════════════════
    #  阶段 3:主合成流程
    # ══════════════════════════════════════════════════════════════════════

    def build(self, n_samples: int = 4000,
              error_ratio: float = 0.55) -> tuple[np.ndarray, dict, list[str]]:
        samples: list[PrescriptionSample] = []
        n_error = int(n_samples * error_ratio)
        n_safe = n_samples - n_error

        # ─── 阶段 1: 合规基础处方 ───
        print(f"[Stage 1] 生成 {n_safe} 条合规基础处方(看齐真实数据风格)...")
        for _ in range(n_safe):
            base = self._generate_base_prescription()
            samples.append(base)

        # ─── 阶段 2: 错误注入 ───
        targets = {k: int(n_error * v) for k, v in self.ERROR_RATIOS.items()}
        targets["E4"] += n_error - sum(targets.values())

        print(f"[Stage 2] 错误注入,目标分布:")
        for k, v in targets.items():
            print(f"    {k}: {v} 条")

        injectors = {
            "E1": self._inject_E1_lookalike,
            "E2": self._inject_E2_class_confusion,
            "E3": self._inject_E3_dosage_error,
            "E4": self._inject_E4_forbidden_pair,
            "E5": self._inject_E5_pregnancy_oversight,
            "E6": self._inject_E6_toxic_synergy,
        }

        for err_type, target_n in targets.items():
            inj = injectors[err_type]
            success = 0
            attempts = 0
            max_attempts = target_n * 5
            while success < target_n and attempts < max_attempts:
                attempts += 1
                base = self._generate_base_prescription()
                injected = inj(base)
                if injected is not None:
                    samples.append(injected)
                    success += 1
            if success < target_n:
                print(f"  ⚠ {err_type} 只注入 {success}/{target_n} 条(候选不足)")

        # ─── 阶段 3: 特征提取 ───
        print(f"[Stage 3] 共 {len(samples)} 条样本,提取特征...")
        self.feature_names = self._get_feature_names()

        X_list = []
        y_risk, y_forbidden, y_toxic, y_pregnancy = [], [], [], []

        for s in samples:
            feat = self._extract_features(s)
            X_list.append(feat)
            y_risk.append(s.risk_score)
            y_forbidden.append(int(s.has_forbidden))
            y_toxic.append(int(s.has_toxic))
            y_pregnancy.append(int(s.has_pregnancy_risk))

        X = np.array(X_list, dtype=np.float32)

        idx = np.random.permutation(len(X))
        X = X[idx]
        y_risk = np.array(y_risk)[idx]
        y_forbidden = np.array(y_forbidden)[idx]
        y_toxic = np.array(y_toxic)[idx]
        y_pregnancy = np.array(y_pregnancy)[idx]

        from collections import Counter
        err_dist = Counter(s.error_type for s in samples)
        print(f"\n数据集合成完成: {len(X)} 条样本")
        print(f"  特征维度:  {X.shape[1]}")
        print(f"  错误分布:  ", end="")
        for k in ["NONE", "E1", "E2", "E3", "E4", "E5", "E6"]:
            print(f"{k}={err_dist.get(k, 0)} ", end="")
        print()
        print(f"  has_forbidden 阳性: {int(y_forbidden.sum())}")
        print(f"  has_toxic     阳性: {int(y_toxic.sum())}")
        print(f"  has_pregnancy 阳性: {int(y_pregnancy.sum())}")
        sizes = [len(s.herbs) for s in samples]
        print(f"  处方规模:    均值 {np.mean(sizes):.1f}, std {np.std(sizes):.1f}, "
              f"min {min(sizes)}, max {max(sizes)}")

        return X, {
            "risk_score":    y_risk,
            "has_forbidden": y_forbidden,
            "has_toxic":     y_toxic,
            "has_pregnancy": y_pregnancy,
        }, self.feature_names

    def extract_for_prescription(self, herb_names: list[str],
                                  dosages: dict[str, float],
                                  gender: str = "male",
                                  pregnant: bool = False,
                                  age_group: str = "adult") -> np.ndarray:
        s = PrescriptionSample(
            herbs=herb_names, dosages=dosages,
            patient_gender=gender, patient_pregnant=pregnant,
            patient_age_group=age_group,
        )
        return self._extract_features(s).reshape(1, -1)