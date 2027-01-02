"""Check a study plan against saved evidence. Never certify identification or validity."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "stat-test/scripts"))
from workbench_io import check_artifact, data_id, digest, finish, output_dir, table


def audit_predictions(result, root, source):
    """Recompute the held-out metrics and check row membership against the saved split."""
    import numpy as np
    import pandas as pd
    from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score,
                                 mean_absolute_error, mean_squared_error, r2_score, roc_auc_score)
    errors = []
    oof, test = (pd.read_csv(root / name, float_precision="round_trip") for name in ("oof.csv","test.csv"))
    expected = {(i, row) for i, fold in enumerate(result["folds"]) for row in fold["valid"]}
    if set(zip(oof.fold, oof.row)) != expected or len(oof) != len(expected):
        errors.append("折外预测行号与折次不符。")
    if list(test.row) != result["test_rows"]:
        errors.append("留出预测行号与切分记录不符。")
    if source:
        df = table(source)
        for saved in (oof, test):
            if not np.allclose(df[result["y_col"]].iloc[saved.row], saved.y):
                errors.append("预测记录的结局与源数据不符。")
        pairs = [(result["development_rows"], result["test_rows"])]
        pairs.extend((f["train"],f["valid"]) for f in result["folds"])
        if result["split"] in ("group","time"):
            key = df[result["key"]]
            if result["split"] == "group":
                groups = key.astype("string").str.strip()
                if any(set(groups.iloc[a]) & set(groups.iloc[b]) for a,b in pairs):
                    errors.append("跨集合出现相同实体。")
            else:
                t = pd.to_datetime(key, utc=True).rank(method="dense")
                if any(t.iloc[a].max()+result["gap"] >= t.iloc[b].min() for a,b in pairs):
                    errors.append("时间切分出现穿越或间隔不足。")
    selected = result["selected"]
    y, pred = test.y, test[selected]
    if result["task"] == "binary":
        label = pred >= result["thresholds"][selected]
        if not np.array_equal(label.astype(int), test.label):
            errors.append("留出分类与折外阈值不一致。")
        metrics = dict(auc=roc_auc_score(y,pred), ap=average_precision_score(y,pred),
                       brier=brier_score_loss(y,pred), f1=f1_score(y,label,zero_division=0))
    else:
        metrics = dict(mae=mean_absolute_error(y,pred), rmse=np.sqrt(mean_squared_error(y,pred)))
        if y.nunique()>1:
            metrics["r2"] = r2_score(y,pred)
    for key, value in metrics.items():
        if not np.isclose(value, result["test_metrics"][key], rtol=1e-9, atol=1e-12):
            errors.append(f"留出指标 {key} 与逐行预测不一致。")
    return errors


def read(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("计划与证据文件必须为 JSON 对象")
    return obj


def assess(plan, evidence, data=None, prior=None):
    errors, notes, facts = [], [], []
    fields = {"question":"研究问题", "population":"目标总体", "unit":"观测单位", "sampling":"抽样方式",
              "estimand":"目标量", "design":"研究设计", "goal":"研究目的", "sensitivity":"稳健性方案"}
    goal = plan.get("goal")
    if goal not in ("association", "prediction", "causal", "measurement", "description"):
        errors.append("goal 应为 association、prediction、causal、measurement 或 description。")
    if goal == "prediction":
        fields.update(metric="主要评价指标", split="切分设计", target="预测结局", availability="预测时点与特征可得性")
    if goal == "causal":
        fields.update(identification="识别策略", confounders="混杂与调整集", assumptions="识别假设",
                      temporality="处理、混杂和结局的先后顺序")
        notes.append("人工复核识别假设、可比性和未测混杂。仅填写识别策略或拟合回归无法证明因果。")
    if goal == "measurement":
        fields.update(structure="预设维度及计分规则")
    if plan.get("split") in ("group", "time"):
        fields["key"] = "实体或时间键"
    for key, label in fields.items():
        if not isinstance(plan.get(key), str) or not plan[key].strip():
            errors.append(f"缺少{label}（{key}）。")
    if goal != "causal" and re.search(r"导致|使得|因果效应|证明了?因果|causes?\b", str(plan.get("claim","")), re.I):
        notes.append("结论含因果措辞，请核对语境。当前目标没有声明因果识别设计。")
    if not evidence:
        if data or prior:
            errors.append("核查数据或 EFA 来源时须同时传入分析结果。")
        return errors, notes, facts
    r = read(evidence)
    cmd = r.get("command")
    if cmd not in ("stat-ml", "stat-survey", "regress", "logistic", "compare2", "anova", "paired",
                   "corr", "crosstab", "rm-anova", "ts-diag"):
        raise ValueError("不支持的结果类型，请传入原始统计 JSON")
    if not plan.get("claim"):
        notes.append("尚无拟写结论，请补充 claim 后复查解释边界。")
    if r.get("inferable") is False:
        errors.append("上游已拒绝推断，请核查退化原因。")
    sig = r.get("data_signature", {})
    if cmd in ("stat-ml","stat-survey"):
        required = {"report.md"}
        if cmd == "stat-ml":
            required.update(["test.csv", "oof.csv", "fold_metrics.csv"])
        if not required.issubset(r.get("artifacts", {})):
            errors.append("缺少原始分析附件清单。")
        for name in r.get("artifacts", {}):
            check_artifact(evidence.parent, r, name)
        if data:
            if data_id(data) != sig:
                errors.append("原始数据指纹不匹配，禁止混用旧结果。")
            else:
                facts.append("已核对源文件及分析附件的指纹。")
        else:
            notes.append("未提供 --data，仅核验分析附件，未比对原始数据。")
    else:
        notes.append("stat-test 结果沿用分析列指纹，本文未从原始表重算，请结合统计报告和图数核验复查。")
    for message in r.get("warnings", []):
        notes.append(str(message))
    if plan.get("target") and r.get("y_col") and plan["target"] != r["y_col"]:
        errors.append("计划结局与结果不一致。")
    if cmd == "stat-ml":
        if goal != "prediction":
            errors.append("预测实验不能直接支撑其他类型的目标量。")
        for k in ("metric","split","key"):
            if plan.get(k) != r.get(k):
                errors.append(f"计划与实际 {k} 不一致。")
        train, test = set(r["development_rows"]), set(r["test_rows"])
        if train & test or not train or not test or len(test) != r["n_test"]:
            errors.append("开发集与留出集有交叉或数量异常。")
        seen = set()
        for fold in r["folds"]:
            tr, va = set(fold["train"]), set(fold["valid"])
            if not tr or not va or tr & va or va & seen or not (tr|va) <= train:
                errors.append("折内发现样本重叠、重复预测或越界。")
            seen.update(va)
        if len(seen) != r["n_oof"]:
            errors.append("折外预测数量与切分不一致。")
        if not errors:
            errors.extend(audit_predictions(r, evidence.parent, data))
        metric = r["metric"]
        facts.append(f"按 {r['split']} 切分，{r['n_oof']} 行参与折外比较，{r['n_test']} 行留出。"
                     f"选中 {r['selected']}，留出 {metric} = {r['test_metrics'][metric]:.5g}。")
        if r["selected"] == "baseline":
            notes.append("简单基准胜出，请勿宣称复杂模型提高了性能。")
        if "shap" in r:
            facts.append(f"SHAP 解释 {r['shap']['model']}，单位 {r['shap']['scale']}。")
    elif goal == "prediction":
        errors.append("缺少独立留出评估。样本内拟合指标不能支持泛化主张。")
    if cmd == "stat-survey":
        mode = r["analysis"]
        facts.append(f"{mode} 使用 {r['nobs']}/{r['n_total']} 行。")
        if mode in ("efa","cfa","reliability","screen") and goal != "measurement":
            errors.append("量表质量分析无法直接回答当前研究目标。")
        if mode in ("mediation","moderation") and goal not in ("association","causal"):
            errors.append("请核对路径分析和研究目标。")
        if mode == "cfa":
            if prior:
                prev = read(prior)
                if prev.get("analysis") != "efa" or not prev.get("data_signature"):
                    errors.append("请提供探索性分析的原始结果。")
                elif prev["data_signature"] == sig:
                    errors.append("EFA 与 CFA 来自同一文件，不能宣称独立验证。")
                elif prev.get("items") != r["items"] or prev.get("reverse") != r["reverse"]:
                    errors.append("探索与验证的题项或反向计分不一致。")
                else:
                    notes.append("两份源文件不同，仍须按受试者 ID 核实样本是否独立。")
            else:
                notes.append("未提供探索样本记录，请说明预设结构来源。")
        if mode == "mediation":
            facts.append(f"间接关联 {r['indirect']:.4g}，Bootstrap 区间 {r['ci95']}。")
        if mode == "moderation":
            facts.append(f"交互项 {r['interaction']:.4g}，HC3 区间 {r['ci95']}。")
    elif cmd != "stat-ml":
        facts.append(f"证据来自 {cmd}，分析样本量 {r.get('nobs',sig.get('n','请见原报告'))}。")
        if cmd == "logistic":
            notes.append("Logistic 的 AUC 与 Brier 均属于样本内拟合。")
    return errors, notes, facts


def review(a):
    plan = read(a.plan)
    errors, notes, facts = assess(plan, a.evidence, a.data, a.efa)
    state = "BLOCK" if errors else ("REVIEW" if notes else "CHECKED")
    lines = ["# 研究设计与证据核对", plan.get("question") or "研究问题待补充",
             f"核对状态 {state}。仅检查已列项目，研究结论仍需人工判断。"]
    for title, content in [("需要修正",errors), ("人工复核",notes), ("已记录证据", facts)]:
        if content:
            lines.extend(["## "+title, "\n".join("- "+s for s in content)])
    if a.defense:
        cards = [
            ("要估计的量是什么，为什么能回答研究问题？", plan.get("estimand")),
            ("谁进入样本，结论能推广给谁？", f"{plan.get('sampling','待补充')} → {plan.get('population','待补充')}"),
            ("最关键的证据来自哪批观测？", " ".join(facts) or "尚未提交结果"),
            ("结论最容易在哪一步被质疑？", (errors+notes+["检查研究设计及遗漏因素"])[0]),
            ("改变哪个假设或处理方式可以检验稳健性？", plan.get("sensitivity"))]
        lines.append("## 答辩追问与证据线索")
        lines.extend(f"{i}. **{q}**　{hint or '待补充'}" for i,(q,hint) in enumerate(cards,1))
    result = dict(command="stat-research", state=state, errors=errors, warnings=notes, evidence=facts,
                  sources={k:digest(p) for k,p in vars(a).items() if k in ("plan","evidence","data","efa") and p})
    finish(output_dir(a.out), result, lines)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("evidence", nargs="?", type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--efa", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--defense", action="store_true")
    ap.add_argument("--strict", action="store_true", help="Exit 1 after writing a BLOCK report")
    args = ap.parse_args()
    try:
        result = review(args)
        print(result["state"], args.out/"report.md")
        if args.strict and result["errors"]:
            sys.exit(1)
    except (ValueError, KeyError, OSError) as exc:
        ap.error(str(exc))
