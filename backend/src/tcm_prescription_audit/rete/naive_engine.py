"""
naive_engine.py —— 朴素规则引擎（对照组）

线性扫描所有规则，不做任何索引和网络优化。
用于与 Rete 引擎做性能对比实验。
"""
from __future__ import annotations
import json
from pathlib import Path
from dataclasses import dataclass
from typing import Any


@dataclass
class NaiveResult:
    rule_name: str
    reason: str
    severity: str
    source: str
    suggestion: str


class NaiveEngine:
    """
    朴素引擎：每次审核对所有规则做全量线性扫描。
    时间复杂度 O(R × H)，R=规则数，H=处方药材数。
    没有任何缓存、索引、网络结构。
    """

    def __init__(self, herbs_path: str, rules_path: str):
        with open(herbs_path, encoding="utf-8") as f:
            herbs_list = json.load(f)
        with open(rules_path, encoding="utf-8") as f:
            self.rules = json.load(f)
        self.herbs: dict[str, dict] = {h["name"]: h for h in herbs_list}

    def run(self, fact: dict) -> dict:
        """对每条规则逐一线性检查，无任何优化"""
        issues = []
        herb_names = {h["name"] for h in fact.get("herb_items", [])}

        for rule in self.rules:   # ← 全量扫描，O(R)
            result = self._check_rule(rule, fact, herb_names)
            if result:
                issues.append(result.__dict__)

        passed = len(issues) == 0
        return {
            "passed": passed,
            "status": "ok" if passed else "warning",
            "total_issues": len(issues),
            "issues": issues,
        }

    def _check_rule(self, rule: dict, fact: dict, herb_names: set) -> NaiveResult | None:
        rtype = rule.get("type", "")

        if rtype == "forbidden_combination":
            a, b = rule["herb_a"], rule["herb_b"]
            if a in herb_names and b in herb_names:
                return NaiveResult(
                    rule_name=rule["name"],
                    reason=f"配伍禁忌：{a} 与 {b} 不可同用",
                    severity=rule.get("severity", "high"),
                    source=rule.get("source", ""),
                    suggestion=rule.get("suggestion", ""),
                )

        elif rtype == "over_dosage":
            msgs = []
            for item in fact.get("herb_items", []):
                herb = self.herbs.get(item["name"])
                if herb and item["dosage"] > herb["max_dosage"]:
                    msgs.append(f"{item['name']} {item['dosage']}g 超限 {herb['max_dosage']}g")
            if msgs:
                return NaiveResult(
                    rule_name=rule["name"],
                    reason="；".join(msgs),
                    severity=rule.get("severity", "medium"),
                    source=rule.get("source", ""),
                    suggestion=rule.get("suggestion", ""),
                )

        elif rtype == "pregnancy_forbidden":
            if fact.get("is_pregnant") and fact.get("gender") == "female":
                forbidden = set(rule.get("forbidden_herbs", []))
                hits = herb_names & forbidden
                if hits:
                    return NaiveResult(
                        rule_name=rule["name"],
                        reason=f"妊娠禁忌：处方含 {', '.join(hits)}，孕妇禁用",
                        severity=rule.get("severity", "high"),
                        source=rule.get("source", ""),
                        suggestion=rule.get("suggestion", ""),
                    )

        elif rtype == "toxic_herb":
            herb_name = rule["herb"]
            max_safe = rule.get("max_safe_dosage", 0)
            for item in fact.get("herb_items", []):
                if item["name"] == herb_name and item["dosage"] > max_safe:
                    return NaiveResult(
                        rule_name=rule["name"],
                        reason=f"毒性药材 {herb_name}：{item['dosage']}g 超限 {max_safe}g",
                        severity=rule.get("severity", "critical"),
                        source=rule.get("source", ""),
                        suggestion=rule.get("suggestion", ""),
                    )
        return None
