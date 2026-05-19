"""
rule_compiler.py —— 规则编译器（原版完全缺失）

把 rules.json 中的声明式规则"编译"成 Alpha→Beta→Terminal 的 Rete 网络。
这是 Rete 引擎的核心价值所在：编译一次，所有后续审核复用同一张网络。
"""
from __future__ import annotations
import json
from pathlib import Path
from .alpha_node import AlphaNode
from .beta_node import BetaNode
from .action_node import ActionNode
from .engine import ReteEngine
from .token import Severity


class RuleCompiler:
    """
    将声明式规则定义编译成 Rete 网络。

    支持的规则类型：
      - forbidden_combination : 配伍禁忌（十八反等）
      - over_dosage           : 超剂量
      - pregnancy_forbidden   : 妊娠禁忌
      - toxic_herb            : 毒性药材
      - missing_antidote      : 缺少佐制药
    """

    def __init__(self, herbs_path: str, rules_path: str):
        with open(herbs_path, "r", encoding="utf-8") as f:
            herbs_list = json.load(f)
        with open(rules_path, "r", encoding="utf-8") as f:
            self.rules = json.load(f)

        # 药材知识库索引：name → herb_dict
        self.herbs: dict[str, dict] = {h["name"]: h for h in herbs_list}

    def compile(self, engine: ReteEngine):
        """将所有规则编译进引擎，构建完整 Rete 网络"""
        for rule_def in self.rules:
            self._compile_rule(engine, rule_def)
        engine.mark_compiled()

    def _compile_rule(self, engine: ReteEngine, rule_def: dict):
        rtype = rule_def.get("type", "")
        meta = {
            "severity":   rule_def.get("severity", "medium"),
            "source":     rule_def.get("source", ""),
            "suggestion": rule_def.get("suggestion", ""),
            "confidence": rule_def.get("confidence", 1.0),
        }

        if rtype == "forbidden_combination":
            self._compile_forbidden(engine, rule_def, meta)
        elif rtype == "over_dosage":
            self._compile_dosage(engine, rule_def, meta)
        elif rtype == "pregnancy_forbidden":
            self._compile_pregnancy(engine, rule_def, meta)
        elif rtype == "toxic_herb":
            self._compile_toxic(engine, rule_def, meta)
        elif rtype == "cross_prescription":
            self._compile_cross(engine, rule_def, meta)

    # ── 配伍禁忌规则 ──────────────────────────────
    def _compile_forbidden(self, engine: ReteEngine, rule_def: dict, meta: dict):
        herb_a = rule_def["herb_a"]
        herb_b = rule_def["herb_b"]
        rule_name = rule_def["name"]

        def condition(fact, a=herb_a, b=herb_b):
            names = {h["name"] for h in fact.get("herb_items", [])}
            return a in names and b in names

        meta["reason_template"] = f"配伍禁忌：{herb_a} 与 {herb_b} 不可同用"

        alpha = AlphaNode(
            condition=condition,
            condition_desc=f"含{herb_a}且含{herb_b}",
        )
        alpha._rule_name = rule_name
        alpha._rule_type = "forbidden_combination"
        alpha._severity  = meta["severity"]
        alpha._priority  = rule_def.get("priority", 50)
        terminal = ActionNode(rule_name=rule_name, priority=rule_def.get("priority", 50))

        # Alpha 直连 Terminal（单条件规则无需 Beta）
        alpha.children.append(terminal)
        engine.add_alpha_node(alpha, herb_keys=[herb_a, herb_b])
        engine.add_terminal_node(terminal)

        # 注入 meta 到 alpha（用于 Terminal 生成 Token 时读取）
        alpha._rule_meta = meta  # 简单挂载

        # 重写 alpha.activate 以生成带 meta 的 Token
        _orig_activate = alpha.activate

        def patched_activate(fact, _meta=meta, _name=rule_name, _alpha=alpha, _terminal=terminal, **kwargs):
            _alpha.activation_count += 1
            key = _alpha._fact_key(fact)
            if _alpha.condition(fact) and key not in _alpha.memory:
                _alpha.memory.add(key)
                from .token import Token, Severity
                token = Token(
                    fact=fact,
                    rule_name=_name,
                    reason=_meta["reason_template"],
                    severity=Severity(_meta["severity"]),
                    confidence=_meta["confidence"],
                    source=_meta["source"],
                    suggestion=_meta["suggestion"],
                )
                _terminal.activate(fact, token=token)

        alpha.activate = patched_activate

    # ── 超剂量规则 ────────────────────────────────
    def _compile_dosage(self, engine: ReteEngine, rule_def: dict, meta: dict):
        rule_name = rule_def["name"]
        herbs = self.herbs

        def condition(fact, _herbs=herbs):
            for item in fact.get("herb_items", []):
                herb = _herbs.get(item["name"])
                if herb and item["dosage"] > herb["max_dosage"]:
                    return True
            return False

        def get_reason(fact, _herbs=herbs):
            msgs = []
            for item in fact.get("herb_items", []):
                herb = _herbs.get(item["name"])
                if herb and item["dosage"] > herb["max_dosage"]:
                    msgs.append(
                        f"{item['name']} 剂量 {item['dosage']}g 超过安全上限 {herb['max_dosage']}g"
                    )
            return "；".join(msgs)

        alpha = AlphaNode(condition=condition, condition_desc="剂量超标检测")
        alpha._rule_name = rule_name
        alpha._rule_type = "over_dosage"
        alpha._severity  = meta["severity"]
        alpha._priority  = rule_def.get("priority", 30)
        terminal = ActionNode(rule_name=rule_name, priority=rule_def.get("priority", 30))

        def patched_activate(fact, _meta=meta, _name=rule_name, _alpha=alpha, _terminal=terminal, _gr=get_reason, **kwargs):
            _alpha.activation_count += 1
            key = _alpha._fact_key(fact)
            if _alpha.condition(fact) and key not in _alpha.memory:
                _alpha.memory.add(key)
                from .token import Token, Severity
                token = Token(
                    fact=fact,
                    rule_name=_name,
                    reason=_gr(fact),
                    severity=Severity(_meta["severity"]),
                    confidence=_meta["confidence"],
                    source=_meta["source"],
                    suggestion=_meta.get("suggestion", "请遵照药典剂量范围"),
                )
                _terminal.activate(fact, token=token)

        alpha.activate = patched_activate
        alpha.children.append(terminal)
        engine.add_alpha_node(alpha, herb_keys=None)  # 全局规则
        engine.add_terminal_node(terminal)

    # ── 妊娠禁忌规则 ──────────────────────────────
    def _compile_pregnancy(self, engine: ReteEngine, rule_def: dict, meta: dict):
        rule_name = rule_def["name"]
        forbidden_herbs = set(rule_def.get("forbidden_herbs", []))

        def condition(fact, _fh=forbidden_herbs):
            if fact.get("gender") != "female" or not fact.get("is_pregnant"):
                return False
            names = {h["name"] for h in fact.get("herb_items", [])}
            return bool(names & _fh)

        def get_reason(fact, _fh=forbidden_herbs):
            names = {h["name"] for h in fact.get("herb_items", [])}
            hits = names & _fh
            return f"妊娠禁忌：处方含 {', '.join(hits)}，孕妇禁用"

        alpha = AlphaNode(condition=condition, condition_desc="妊娠禁忌检测")
        alpha._rule_name = rule_name
        alpha._rule_type = "pregnancy_forbidden"
        alpha._severity  = meta["severity"]
        alpha._priority  = rule_def.get("priority", 80)
        terminal = ActionNode(rule_name=rule_name, priority=rule_def.get("priority", 80))

        def patched_activate(fact, _meta=meta, _name=rule_name, _alpha=alpha, _terminal=terminal, _gr=get_reason, **kwargs):
            _alpha.activation_count += 1
            key = _alpha._fact_key(fact)
            if _alpha.condition(fact) and key not in _alpha.memory:
                _alpha.memory.add(key)
                from .token import Token, Severity
                token = Token(
                    fact=fact,
                    rule_name=_name,
                    reason=_gr(fact),
                    severity=Severity(_meta["severity"]),
                    confidence=_meta["confidence"],
                    source=_meta["source"],
                    suggestion=_meta.get("suggestion", ""),
                )
                _terminal.activate(fact, token=token)

        alpha.activate = patched_activate
        alpha.children.append(terminal)
        engine.add_alpha_node(alpha, herb_keys=list(forbidden_herbs))
        engine.add_terminal_node(terminal)

    # ── 毒性药材规则 ──────────────────────────────
    def _compile_toxic(self, engine: ReteEngine, rule_def: dict, meta: dict):
        rule_name = rule_def["name"]
        toxic_herb = rule_def["herb"]
        max_safe = rule_def.get("max_safe_dosage", 0)

        def condition(fact, _h=toxic_herb, _m=max_safe):
            for item in fact.get("herb_items", []):
                if item["name"] == _h and item["dosage"] > _m:
                    return True
            return False

        def get_reason(fact, _h=toxic_herb, _m=max_safe):
            for item in fact.get("herb_items", []):
                if item["name"] == _h and item["dosage"] > _m:
                    return f"毒性药材 {_h}：用量 {item['dosage']}g 超过安全限 {_m}g，存在中毒风险"
            return ""

        alpha = AlphaNode(condition=condition, condition_desc=f"毒性检测:{toxic_herb}")
        alpha._rule_name = rule_name
        alpha._rule_type = "toxic_herb"
        alpha._severity  = meta["severity"]
        alpha._priority  = rule_def.get("priority", 100)
        terminal = ActionNode(rule_name=rule_name, priority=rule_def.get("priority", 100))

        def patched_activate(fact, _meta=meta, _name=rule_name, _alpha=alpha, _terminal=terminal, _gr=get_reason, **kwargs):
            _alpha.activation_count += 1
            key = _alpha._fact_key(fact)
            if _alpha.condition(fact) and key not in _alpha.memory:
                _alpha.memory.add(key)
                from .token import Token, Severity
                token = Token(
                    fact=fact,
                    rule_name=_name,
                    reason=_gr(fact),
                    severity=Severity(_meta["severity"]),
                    confidence=_meta["confidence"],
                    source=_meta["source"],
                    suggestion=_meta.get("suggestion", ""),
                )
                _terminal.activate(fact, token=token)

        alpha.activate = patched_activate
        alpha.children.append(terminal)
        engine.add_alpha_node(alpha, herb_keys=[toxic_herb])
        engine.add_terminal_node(terminal)

    # ── 跨处方禁忌规则 ─────────────────────────
    def _compile_cross(self, engine: ReteEngine, rule_def: dict, meta: dict):
        """
        跨处方规则编译。
        网络结构：
            AlphaCross（检测两张处方间的药材冲突）
                 ↓
            Terminal（触发跨处方警告）

        combined fact 结构：
          { herb_a: set, herb_b: set, patient: str, fact_a: dict, fact_b: dict }
        """
        herb_a = rule_def["herb_a"]
        herb_b = rule_def["herb_b"]
        rule_name = rule_def["name"]

        # 跨处方条件：herb_a 在处方A，herb_b 在处方B（或反过来）
        def condition(combined, a=herb_a, b=herb_b):
            ha = combined.get("herb_a", set())
            hb = combined.get("herb_b", set())
            return (a in ha and b in hb) or (b in ha and a in hb)

        def get_reason(combined, a=herb_a, b=herb_b):
            ha = combined.get("herb_a", set())
            hb = combined.get("herb_b", set())
            pa = combined["fact_a"].get("patient", "处方A")
            pb = combined["fact_b"].get("patient", "处方B")
            if a in ha and b in hb:
                return f"跨处方配伍禁忌：{pa}的处方含{a}，同时{pb}的处方含{b}，合并用药存在{rule_def.get('conflict_type','配伍禁忌')}"
            return f"跨处方配伍禁忌：处方间含 {a} 与 {b}，合并用药存在{rule_def.get('conflict_type','配伍禁忌')}"

        from .alpha_node import AlphaNode
        from .action_node import ActionNode
        from .token import Token, Severity

        alpha = AlphaNode(condition=condition, condition_desc=f"跨处方:{herb_a}×{herb_b}")
        alpha._rule_name = rule_name
        alpha._rule_type = "cross_prescription"
        alpha._severity  = meta["severity"]
        alpha._priority  = rule_def.get("priority", 80)
        terminal = ActionNode(rule_name=rule_name, priority=rule_def.get("priority", 80))

        def patched_activate(combined, _meta=meta, _name=rule_name,
                              _alpha=alpha, _terminal=terminal, _gr=get_reason, **kwargs):
            _alpha.activation_count += 1
            key = str(sorted(combined.get("herb_a", set()))) + str(sorted(combined.get("herb_b", set())))
            if _alpha.condition(combined) and key not in _alpha.memory:
                _alpha.memory.add(key)
                token = Token(
                    fact=combined,
                    rule_name=_name,
                    reason=_gr(combined),
                    severity=Severity(_meta["severity"]),
                    confidence=_meta["confidence"],
                    source=_meta["source"],
                    suggestion=_meta["suggestion"],
                )
                _terminal.activate(combined, token=token)

        alpha.activate = patched_activate
        alpha.children.append(terminal)

        # 注册到跨处方专用索引（不污染单处方索引）
        engine.add_cross_alpha_node(alpha, herb_keys=[herb_a, herb_b])
        engine.add_cross_terminal_node(terminal)
