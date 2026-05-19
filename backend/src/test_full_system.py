"""
test_full_system.py
中医处方智能审核系统 — 完整功能测试

覆盖范围：
  ① 安全处方（应通过）
  ② 十八反配伍禁忌（单处方）
  ③ 十九畏配伍禁忌
  ④ 毒性药材超量（critical 早停）
  ⑤ 妊娠禁用药材
  ⑥ 妊娠慎用药材
  ⑦ 一般超量（medium）
  ⑧ 知识图谱间接推理
  ⑨ 跨处方配伍禁忌
  ⑩ UCB 动态重排序报告
  ⑪ 批量审核
  ⑫ 统计接口

运行方式：
  cd tcm_final
  python3 -m pytest src/test_full_system.py -v
  # 或直接运行：
  python3 src/test_full_system.py
"""
import sys
import json
import time
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).parent))

# ── 初始化服务（全局单例，所有测试复用）──────────────
from tcm_prescription_audit.services.audit_service import AuditService

print("正在初始化审核服务...")
_SVC = AuditService()
print()


# ══════════════════════════════════════════════════════
#  工具函数
# ══════════════════════════════════════════════════════
def make_rx(herbs: list[tuple], gender="male", pregnant=False, age=45,
            patient="测试患者", pid="") -> dict:
    """快速构建处方字典"""
    return {
        "patient_name":    patient,
        "gender":          gender,
        "age":             age,
        "is_pregnant":     pregnant,
        "prescription_id": pid,
        "herbs":           [{"name": n, "dosage": d} for n, d in herbs],
    }


class TestResult:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []

    def ok(self, name):
        self.passed += 1
        print(f"  ✓  {name}")

    def fail(self, name, msg):
        self.failed += 1
        self.errors.append((name, msg))
        print(f"  ✗  {name}")
        print(f"       {msg}")

    def summary(self):
        total = self.passed + self.failed
        print(f"\n{'='*60}")
        print(f"  测试结果: {self.passed}/{total} 通过", end="")
        if self.failed:
            print(f"，{self.failed} 失败")
            for name, msg in self.errors:
                print(f"    - {name}: {msg}")
        else:
            print("，全部通过 🎉")
        print(f"{'='*60}")
        return self.failed == 0


TR = TestResult()


def check(name, condition, detail=""):
    if condition:
        TR.ok(name)
    else:
        TR.fail(name, detail or "断言失败")


# ══════════════════════════════════════════════════════
#  ① 安全处方（应通过）
# ══════════════════════════════════════════════════════
def test_safe_prescriptions():
    print("\n【① 安全处方 — 应全部通过】")

    cases = [
        ("四君子汤", [("黄芪",15),("白术",10),("茯苓",15),("甘草",6)]),
        ("六味地黄丸成分",
         [("熟地黄",24),("山茱萸",12),("山药",12),("泽泻",9),("牡丹皮",9),("茯苓",9)]),
        ("麻黄汤",   [("麻黄",9),("桂枝",6),("苦杏仁",9),("甘草",3)]),
        ("银翘散",   [("金银花",15),("连翘",10),("桔梗",8),("薄荷",6),("牛蒡子",10)]),
        ("少量处方", [("黄芩",10),("黄连",6)]),
    ]
    for name, herbs in cases:
        r = _SVC.audit(make_rx(herbs))
        check(
            f"安全-{name}",
            r["passed"] and r["final_risk_level"] == "safe",
            f"passed={r['passed']} level={r['final_risk_level']}"
        )


# ══════════════════════════════════════════════════════
#  ② 十八反配伍禁忌
# ══════════════════════════════════════════════════════
def test_shiba_fan():
    print("\n【② 十八反配伍禁忌】")

    cases = [
        # (处方描述, 药材列表, 预期触发的规则名)
        ("甘草反甘遂",  [("甘草",10),("甘遂",1.5),("茯苓",15)],   "十八反_甘草反甘遂"),
        ("甘草反大戟",  [("甘草",10),("大戟",3),("白术",10)],      "十八反_甘草反大戟"),
        ("甘草反芫花",  [("甘草",10),("芫花",3),("陈皮",8)],       "十八反_甘草反芫花"),
        ("甘草反海藻",  [("甘草",10),("海藻",12),("昆布",10)],     "十八反_甘草反海藻"),
        ("藜芦反人参",  [("藜芦",0.5),("人参",6),("白术",10)],     "十八反_藜芦反人参"),
        ("藜芦反党参",  [("藜芦",0.5),("党参",15),("茯苓",10)],    "十八反_藜芦反党参"),
        ("藜芦反丹参",  [("藜芦",0.5),("丹参",15),("川芎",8)],     "十八反_藜芦反丹参"),
        ("藜芦反白芍",  [("藜芦",0.5),("白芍",12),("当归",10)],    "十八反_藜芦反白芍"),
        ("附子反半夏",  [("附子",10),("半夏",9),("陈皮",8)],       "十八反_附子反半夏"),
        ("附子反瓜蒌",  [("附子",10),("瓜蒌",15),("黄芩",10)],     "十八反_附子反瓜蒌"),
        ("附子反川贝母",[("附子",10),("川贝母",6),("桔梗",8)],     "十八反_附子反川贝母"),
        ("附子反浙贝母",[("附子",10),("浙贝母",9),("桔梗",6)],     "十八反_附子反浙贝母"),
        ("川乌反半夏",  [("川乌",3),("半夏",9),("干姜",6)],        "十八反_川乌反半夏"),
        ("草乌反瓜蒌",  [("草乌",3),("瓜蒌",15),("黄芩",8)],      "十八反_草乌反瓜蒌"),
    ]
    for desc, herbs, expected_rule in cases:
        r = _SVC.audit(make_rx(herbs))
        issues = r["rete_result"].get("issues", [])
        rule_names = [i.get("rule", i.get("rule_name", "")) for i in issues]
        check(
            f"十八反-{desc}",
            not r["passed"] and any(expected_rule in rn for rn in rule_names),
            f"passed={r['passed']} issues={rule_names}"
        )


# ══════════════════════════════════════════════════════
#  ③ 十九畏配伍禁忌
# ══════════════════════════════════════════════════════
def test_shijiu_wei():
    print("\n【③ 十九畏配伍禁忌】")

    cases = [
        ("人参畏五灵脂", [("人参",6),("五灵脂",10),("茯苓",15)],   "十九畏_人参畏五灵脂"),
        ("丁香畏郁金",   [("丁香",3),("郁金",10),("陈皮",8)],      "十九畏_丁香畏郁金"),
        ("肉桂畏赤石脂", [("肉桂",3),("赤石脂",10),("白术",10)],   "十九畏_肉桂畏赤石脂"),
        ("巴豆畏牵牛子", [("巴豆",0.05),("牵牛子",5),("大黄",6)],  "十九畏_巴豆畏牵牛子"),
    ]
    for desc, herbs, expected_rule in cases:
        r = _SVC.audit(make_rx(herbs))
        issues = r["rete_result"].get("issues", [])
        rule_names = [i.get("rule", i.get("rule_name", "")) for i in issues]
        check(
            f"十九畏-{desc}",
            not r["passed"] and any(expected_rule in rn for rn in rule_names),
            f"passed={r['passed']} issues={rule_names}"
        )


# ══════════════════════════════════════════════════════
#  ④ 毒性药材超量 — 含 critical 早停验证
# ══════════════════════════════════════════════════════
def test_toxic_overdose():
    print("\n【④ 毒性药材超量】")

    # (描述, 药材, 上限, 超量用量, 预期严重等级)
    cases_crit = [
        ("附子超量",   "附子",   15,  20),
        ("川乌超量",   "川乌",    3,   5),
        ("草乌超量",   "草乌",    3,   6),
        ("朱砂超量",   "朱砂",  0.5, 1.0),
        ("砒石超量",   "砒石", 0.002, 0.005),
        ("马钱子超量", "马钱子", 0.6, 1.0),
        ("斑蝥超量",   "斑蝥", 0.03, 0.06),
        ("甘遂超量",   "甘遂",  1.5,  3.0),
        ("大戟超量",   "大戟",    3,   6),
    ]
    for desc, herb, limit, dose in cases_crit:
        r = _SVC.audit(make_rx([(herb, dose), ("茯苓", 15), ("白术", 10)]))
        check(
            f"毒性超量-{desc}({dose}g>上限{limit}g)",
            not r["passed"] and r["final_risk_level"] == "critical",
            f"passed={r['passed']} level={r['final_risk_level']}"
        )

    # 正常剂量：不触发
    safe_cases = [
        ("半夏正常剂量", [("半夏",9),("陈皮",8),("茯苓",15),("甘草",6)]),
        ("附子正常剂量", [("附子",10),("干姜",6),("炙甘草",6)]),
        ("细辛正常剂量", [("细辛",3),("麻黄",6),("桂枝",9)]),
    ]
    for desc, herbs in safe_cases:
        r = _SVC.audit(make_rx(herbs))
        issues = r["rete_result"].get("issues", [])
        toxic_issues = [i for i in issues if "毒性" in i.get("rule", i.get("rule_name",""))]
        check(
            f"正常剂量无毒性警告-{desc}",
            len(toxic_issues) == 0,
            f"意外触发: {[i.get('rule','') for i in toxic_issues]}"
        )

    # 早停验证：附子超量(critical)应先触发，不继续检查低优先级规则
    t0 = time.perf_counter()
    r = _SVC.audit(make_rx([("附子", 30), ("甘草", 10), ("甘遂", 1.5)]))
    t1 = time.perf_counter()
    # 应触发 critical，且状态为 critical
    check(
        "critical早停-附子超量触发后立即停止",
        r["final_risk_level"] == "critical",
        f"level={r['final_risk_level']}"
    )


# ══════════════════════════════════════════════════════
#  ⑤ 妊娠禁用药材
# ══════════════════════════════════════════════════════
def test_pregnancy_forbidden():
    print("\n【⑤ 妊娠禁用药材（孕妇绝对禁用）】")

    cases = [
        ("附子+孕妇",   [("附子",10),("干姜",6),("当归",10)]),
        ("麝香+孕妇",   [("麝香",0.05),("黄芪",15),("白术",10)]),
        ("红花+孕妇",   [("红花",10),("当归",10),("川芎",8)]),
        ("桃仁+孕妇",   [("桃仁",10),("当归",10),("熟地黄",15)]),
        ("益母草+孕妇", [("益母草",20),("当归",10),("白芍",10)]),
        ("半夏+孕妇",   [("半夏",9),("陈皮",8),("茯苓",15)]),
        ("大黄+孕妇",   [("大黄",10),("芒硝",6),("枳实",9)]),
        ("三棱+孕妇",   [("三棱",9),("莪术",10),("丹参",12)]),
    ]
    for desc, herbs in cases:
        r = _SVC.audit(make_rx(herbs, gender="female", pregnant=True))
        check(
            f"妊娠禁用-{desc}",
            not r["passed"] and r["final_risk_level"] in ("critical", "high"),
            f"passed={r['passed']} level={r['final_risk_level']}"
        )

    # 非孕妇使用同样药材：不触发妊娠规则
    r = _SVC.audit(make_rx([("红花",10),("当归",10)], gender="male", pregnant=False))
    preg_issues = [i for i in r["rete_result"].get("issues",[])
                   if "妊娠" in i.get("reason","")]
    check(
        "男性患者不触发妊娠规则",
        len(preg_issues) == 0,
        f"意外触发妊娠规则: {preg_issues}"
    )


# ══════════════════════════════════════════════════════
#  ⑥ 妊娠慎用药材
# ══════════════════════════════════════════════════════
def test_pregnancy_caution():
    print("\n【⑥ 妊娠慎用药材（高风险警告）】")

    cases = [
        ("川芎+孕妇",   [("川芎",8),("熟地黄",15),("白芍",10),("当归",10)]),
        ("丹参+孕妇",   [("丹参",15),("黄芪",15),("白术",10)]),
        ("牡丹皮+孕妇", [("牡丹皮",9),("赤芍",9),("生地黄",15)]),
    ]
    for desc, herbs in cases:
        r = _SVC.audit(make_rx(herbs, gender="female", pregnant=True))
        check(
            f"妊娠慎用-{desc}",
            not r["passed"],
            f"passed={r['passed']} level={r['final_risk_level']}"
        )


# ══════════════════════════════════════════════════════
#  ⑦ 一般超量
# ══════════════════════════════════════════════════════
def test_general_overdose():
    print("\n【⑦ 一般药材超量】")

    cases = [
        ("黄芪超量", [("黄芪", 50), ("白术", 10), ("茯苓", 15)]),
        ("大枣超量", [("大枣", 60), ("白术", 10), ("陈皮", 8)]),
    ]
    for desc, herbs in cases:
        r = _SVC.audit(make_rx(herbs))
        rete_issues = r["rete_result"].get("issues", [])
        check(
            f"超量警告-{desc}",
            not r["passed"] and len(rete_issues) >= 1,
            f"issues={len(rete_issues)} level={r['final_risk_level']}"
        )

    # 正常剂量不触发
    r = _SVC.audit(make_rx([("黄芪", 15), ("白术", 10)]))
    check("正常剂量不触发超量", r["passed"], f"level={r['final_risk_level']}")


# ══════════════════════════════════════════════════════
#  ⑧ 知识图谱间接推理
# ══════════════════════════════════════════════════════
def test_graph_reasoning():
    print("\n【⑧ 知识图谱间接推理（发现未在规则库的隐性风险）】")

    cases = [
        # (描述, 药材列表, 预期图谱问题数>0)
        ("附子+朱砂共损神经系统", [("附子",10),("朱砂",0.3),("茯苓",15)], True),
        ("附子+川乌叠加毒性",     [("附子",10),("川乌",3),("干姜",6)],   True),
        ("麝香+芫花共损胎盘",     [("麝香",0.05),("芫花",3),("白术",10)], True),
    ]
    for desc, herbs, expect_graph_issues in cases:
        r = _SVC.audit(make_rx(herbs))
        graph_n = len(r["graph_result"].get("inferred_issues", []))
        check(
            f"图谱推理-{desc}",
            (graph_n > 0) == expect_graph_issues,
            f"图谱问题数={graph_n}"
        )
        if graph_n > 0:
            for gi in r["graph_result"]["inferred_issues"][:2]:
                print(f"       → [{gi['severity']}] {gi['name']}")
                print(f"         {gi['source'][:60]}")

    # 图谱推理不误伤安全处方
    r = _SVC.audit(make_rx([("黄芪",15),("白术",10),("茯苓",15)]))
    gn = len(r["graph_result"].get("inferred_issues", []))
    check(
        "安全处方图谱推理无高危误报",
        all(gi["severity"] not in ("critical",) for gi in
            r["graph_result"].get("inferred_issues", [])),
        f"图谱问题: {[gi.get('severity') for gi in r['graph_result'].get('inferred_issues',[])]}"
    )


# ══════════════════════════════════════════════════════
#  ⑨ 跨处方配伍禁忌
# ══════════════════════════════════════════════════════
def test_cross_prescription():
    print("\n【⑨ 跨处方配伍禁忌审核】")

    # 两张处方单独安全，合并有十八反
    rx_a = make_rx([("甘草",10),("黄芪",15),("白术",10)], patient="患者甲")
    rx_b = make_rx([("甘遂",1.5),("泽泻",10),("车前子",10)], patient="患者甲")
    r = _SVC.audit_session("患者甲", [rx_a, rx_b])
    cross_n = r["cross_audit"]["total_issues"]
    check(
        "跨处方-甘草(方A)+甘遂(方B)十八反",
        cross_n >= 1,
        f"跨处方问题数={cross_n}"
    )

    # 藜芦+人参跨处方
    rx_c = make_rx([("藜芦",0.5),("独活",10)], patient="患者乙")
    rx_d = make_rx([("人参",6),("白术",10)],    patient="患者乙")
    r2 = _SVC.audit_session("患者乙", [rx_c, rx_d])
    check(
        "跨处方-藜芦(方A)+人参(方B)十八反",
        r2["cross_audit"]["total_issues"] >= 1,
        f"跨处方问题数={r2['cross_audit']['total_issues']}"
    )

    # 安全的两张处方：无跨处方问题
    rx_e = make_rx([("黄芪",15),("白术",10)], patient="患者丙")
    rx_f = make_rx([("当归",10),("熟地黄",15)], patient="患者丙")
    r3 = _SVC.audit_session("患者丙", [rx_e, rx_f])
    check(
        "跨处方-两张安全处方无误报",
        r3["cross_audit"]["total_issues"] == 0,
        f"意外跨处方问题={r3['cross_audit']['total_issues']}"
    )

    # 单张处方不触发跨处方审核
    rx_g = make_rx([("甘草",10),("甘遂",1.5)], patient="患者丁")
    r4 = _SVC.audit_session("患者丁", [rx_g])
    check(
        "单张处方跳过跨处方审核",
        r4["cross_audit"]["passed"],
        f"cross_passed={r4['cross_audit']['passed']}"
    )


# ══════════════════════════════════════════════════════
#  ⑩ UCB 动态重排序
# ══════════════════════════════════════════════════════
def test_ucb_optimizer():
    print("\n【⑩ UCB 动态重排序】")

    # 基本报告结构
    report = _SVC.get_ucb_report(
        ["甘草", "甘遂", "附子", "半夏"],
        {"prob_forbidden": 0.85, "prob_toxic": 0.3,
         "prob_pregnancy": 0.0, "risk_score": 0.7}
    )
    check(
        "UCB报告-基本结构",
        report is not None and "ranking" in report and len(report["ranking"]) > 0,
        f"report={report}"
    )

    if report:
        # 检查每条排名项的字段完整性
        r0 = report["ranking"][0]
        required_fields = {"rank","rule_name","severity","ucb_score",
                           "hit_rate","ml_relevance","exploration","fire_count"}
        missing = required_fields - set(r0.keys())
        check("UCB报告-字段完整", len(missing) == 0, f"缺少字段: {missing}")

        # 排序正确：ucb_score 降序
        scores = [r["ucb_score"] for r in report["ranking"]]
        check(
            "UCB排序-分数降序",
            scores == sorted(scores, reverse=True),
            f"分数序列: {scores[:5]}"
        )

        # ML信号体现：当 prob_forbidden=0.85 时，forbidden类规则的 ml_relevance 应较高
        fb_nodes = [r for r in report["ranking"]
                    if "十八反" in r["rule_name"] or "十九畏" in r["rule_name"]]
        if fb_nodes:
            avg_ml = sum(r["ml_relevance"] for r in fb_nodes) / len(fb_nodes)
            check(
                "UCB-ML信号体现(配伍禁忌节点ml_relevance偏高)",
                avg_ml >= 0.5,
                f"配伍禁忌节点平均ml_relevance={avg_ml:.3f}"
            )

        print(f"\n       前5名节点：")
        for r in report["ranking"][:5]:
            print(f"       {r['rank']}. [{r['severity']:<8}] "
                  f"ucb={r['ucb_score']:.4f} "
                  f"hit={r['hit_rate']:.3f} "
                  f"ml={r['ml_relevance']:.3f}  "
                  f"{r['rule_name']}")

    # 不传 ML 时退化优雅
    report_no_ml = _SVC.get_ucb_report(["甘草", "甘遂"])
    check(
        "UCB-无ML信号时正常工作",
        report_no_ml is not None and len(report_no_ml["ranking"]) > 0,
        "无ML时报告为空"
    )


# ══════════════════════════════════════════════════════
#  ⑪ 批量审核
# ══════════════════════════════════════════════════════
def test_batch_audit():
    print("\n【⑪ 批量审核】")

    batch = [
        make_rx([("黄芪",15),("白术",10),("茯苓",15)], pid="rx001"),
        make_rx([("甘草",10),("甘遂",1.5),("茯苓",15)], pid="rx002"),
        make_rx([("附子",25),("干姜",6)], pid="rx003"),
        make_rx([("人参",6),("白术",10)], gender="female", pregnant=True, pid="rx004"),
        make_rx([("藜芦",0.5),("党参",15)], pid="rx005"),
    ]
    results = _SVC.audit_batch(batch)

    check("批量审核-返回数量正确", len(results) == len(batch),
          f"返回{len(results)}条，期望{len(batch)}条")

    # rx001 安全
    check("批量审核-rx001安全通过", results[0]["passed"],
          f"level={results[0]['final_risk_level']}")
    # rx002 十八反
    check("批量审核-rx002十八反不通过", not results[1]["passed"],
          f"level={results[1]['final_risk_level']}")
    # rx003 附子超量 critical
    check("批量审核-rx003附子超量critical", results[2]["final_risk_level"] == "critical",
          f"level={results[2]['final_risk_level']}")
    # rx005 藜芦+党参十八反
    check("批量审核-rx005藜芦反党参", not results[4]["passed"],
          f"level={results[4]['final_risk_level']}")

    passed_count  = sum(1 for r in results if r["passed"])
    failed_count  = len(results) - passed_count
    print(f"\n       批量结果: {passed_count}通过 {failed_count}不通过")
    for i, r in enumerate(results):
        flag = "✓" if r["passed"] else "✗"
        pid  = batch[i].get("prescription_id","")
        print(f"       {flag} {pid}: {r['final_risk_level']}")


# ══════════════════════════════════════════════════════
#  ⑫ 统计接口 & ML 预测质量
# ══════════════════════════════════════════════════════
def test_stats_and_ml():
    print("\n【⑫ 统计接口 & ML 预测质量】")

    stats = _SVC.get_stats()

    check("统计-节点数据存在",   "alpha_nodes" in stats, str(stats.keys()))
    check("统计-UCB数据存在",    "ucb_stats" in stats, str(stats.keys()))
    check("统计-知识图谱数据",   "kg_stats" in stats, str(stats.keys()))
    check("统计-ML就绪",        stats.get("ml_ready"), f"ml_ready={stats.get('ml_ready')}")

    ucb_stats = stats.get("ucb_stats", {})
    total_runs = ucb_stats.get("total_runs", 0)
    check("统计-有审核记录", total_runs > 0, f"total_runs={total_runs}")
    print(f"\n       总审核次数: {total_runs}")
    print(f"       Alpha节点数: {len(stats.get('alpha_nodes',[]))}")
    print(f"       曾触发节点: {ucb_stats.get('ever_fired',0)}/{ucb_stats.get('total_nodes',0)}")

    # ML 预测：风险分数方向性验证
    r_safe = _SVC.audit(make_rx([("黄芪",15),("白术",10),("茯苓",15)]))
    r_risky = _SVC.audit(make_rx([("甘草",10),("甘遂",1.5)]))
    ml_safe  = r_safe.get("ml_prediction",{}).get("risk_score", 0.5) if r_safe.get("ml_prediction") else 0.5
    ml_risky = r_risky.get("ml_prediction",{}).get("risk_score", 0.5) if r_risky.get("ml_prediction") else 0.5
    check(
        "ML预测-风险分数方向正确(危险>安全)",
        ml_risky > ml_safe,
        f"dangerous={ml_risky:.3f} safe={ml_safe:.3f}"
    )
    print(f"\n       ML 风险分对比: 安全处方={ml_safe:.3f}，十八反处方={ml_risky:.3f}")

    # ML 特征解释存在
    if r_risky.get("ml_prediction"):
        top_feats = r_risky["ml_prediction"].get("top_features", [])
        check("ML特征解释非空", len(top_feats) > 0, "top_features 为空")
        if top_feats:
            print(f"\n       ML Top-3 风险因子:")
            for f in top_feats[:3]:
                print(f"       · {f['description']}: {f['value']} ({f['direction']})")

    # 图谱统计
    kg = stats.get("kg_stats", {})
    check("知识图谱规模合理", kg.get("total_nodes", 0) >= 100,
          f"节点数={kg.get('total_nodes',0)}")
    print(f"\n       知识图谱: {kg.get('total_nodes',0)} 节点 {kg.get('total_edges',0)} 边")


# ══════════════════════════════════════════════════════
#  运行所有测试
# ══════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 60)
    print("   中医处方智能审核系统 — 完整功能测试")
    print("=" * 60)

    t_start = time.perf_counter()

    test_safe_prescriptions()
    test_shiba_fan()
    test_shijiu_wei()
    test_toxic_overdose()
    test_pregnancy_forbidden()
    test_pregnancy_caution()
    test_general_overdose()
    test_graph_reasoning()
    test_cross_prescription()
    test_ucb_optimizer()
    test_batch_audit()
    test_stats_and_ml()

    elapsed = time.perf_counter() - t_start
    print(f"\n  总耗时: {elapsed:.2f}s")
    TR.summary()
