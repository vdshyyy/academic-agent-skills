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
    """Recompute BOTH OOF selection metrics/thresholds/winner AND held-out metrics against saved splits."""
    import numpy as np
    import pandas as pd
    from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score,
                                 mean_absolute_error, mean_squared_error, precision_recall_curve,
                                 r2_score, roc_auc_score)
    errors = []
    oof, test = (pd.read_csv(root / name, float_precision="round_trip") for name in ("oof.csv","test.csv"))
    expected = {(i, row) for i, fold in enumerate(result["folds"]) for row in fold["valid"]}
    if set(zip(oof.fold, oof.row)) != expected or len(oof) != len(expected):
        errors.append("折外预测行号与折次不符。")
    if list(test.row) != result["test_rows"]:
        errors.append("留出预测行号与切分记录不符。")
    if source:
        str_cols = [result["key"]] if (result.get("split") == "group" and result.get("key")) else None
        df = table(source, str_cols=str_cols)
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

    # Recompute OOF metrics, F1 thresholds, and winner consistency for EVERY candidate model
    binary = result["task"] == "binary"
    models = list(result.get("models", []))
    recomp_oof = {}
    recomp_thr = {}
    for m in models:
        if m not in oof.columns:
            errors.append(f"oof.csv 缺少候选模型预测列 {m}。")
            continue
        p_oof = oof[m].to_numpy(dtype=float)
        y_oof = oof.y.to_numpy(dtype=float)
        if binary:
            pr, rc, grid = precision_recall_curve(y_oof, p_oof)
            f1_grid = 2 * pr[:-1] * rc[:-1] / np.maximum(pr[:-1] + rc[:-1], 1e-15)
            thr_m = float(grid[np.argmax(f1_grid)])
            recomp_thr[m] = thr_m
            saved_thr = result.get("thresholds", {}).get(m)
            if saved_thr is None or not np.isclose(thr_m, saved_thr, rtol=1e-9, atol=1e-12):
                errors.append(f"候选模型 {m} 的折外最优 F1 阈值与 oof.csv 重算不一致。")
            m_scores = dict(
                auc=float(roc_auc_score(y_oof, p_oof)),
                ap=float(average_precision_score(y_oof, p_oof)),
                brier=float(brier_score_loss(y_oof, p_oof)),
                f1=float(f1_score(y_oof, p_oof >= thr_m, zero_division=0)),
            )
        else:
            m_scores = dict(
                rmse=float(np.sqrt(mean_squared_error(y_oof, p_oof))),
                mae=float(mean_absolute_error(y_oof, p_oof)),
                r2=float(r2_score(y_oof, p_oof)) if np.ptp(y_oof) else None,
            )
        recomp_oof[m] = m_scores
        saved_oof_m = result.get("oof_metrics", {}).get(m, {})
        for k, v in m_scores.items():
            sv = saved_oof_m.get(k)
            if v is None:
                if sv is not None:
                    errors.append(f"折外指标 {m}.{k} 与 oof.csv 重算不一致。")
            elif sv is None or not np.isclose(v, sv, rtol=1e-9, atol=1e-12):
                errors.append(f"折外指标 {m}.{k} 与 oof.csv 重算不一致（记录={sv}，重算={v:.6g}）。")

    metric = result["metric"]
    selected = result["selected"]
    if recomp_oof and selected in recomp_oof:
        sign = -1 if metric in ("ap", "auc") else 1
        best_val = min(sign * recomp_oof[m][metric] for m in recomp_oof)
        sel_val = sign * recomp_oof[selected][metric]
        if not np.isclose(sel_val, best_val, rtol=1e-9, atol=1e-12) and sel_val > best_val:
            errors.append(f"选中模型 {selected} 并非折外主指标 {metric} 最优模型。")
    elif selected not in recomp_oof:
        errors.append(f"选中模型 {selected} 不在候选模型列表中。")

    # Recompute held-out test metrics
    if selected in test.columns:
        y, pred = test.y, test[selected]
        if binary:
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
    else:
        errors.append(f"test.csv 缺少选中模型列 {selected}。")
    return errors


def _verify_stat_test_data_signature(r, data_path):
    """Verify stat-test column-level SHA-256 signature against --data when present."""
    import hashlib
    import numpy as np
    import pandas as pd

    sig = r.get("data_signature")
    if not isinstance(sig, dict) or not sig.get("sha256"):
        return None
    cmd = r.get("command")
    df_raw = table(data_path)
    if cmd in ("regress", "logistic"):
        from regression_design import prepare_regression_design
        sig_cols = sig.get("columns") or ([r.get("y_col")] + list(r.get("x_cols", [])))
        if not all(c in df_raw.columns for c in sig_cols):
            return f"原始数据缺少 {cmd} 所需列 {sig_cols}。"
        cat_cols = list((r.get("categorical_reference_levels") or {}).keys())
        df_clean, _, _, _, _ = prepare_regression_design(df_raw, r["y_col"], list(r["x_cols"]), cat_explicit=cat_cols)
        cols_use = sig_cols
    elif cmd in ("compare2", "anova"):
        cols_use = [r.get("group_col"), r.get("value_col")]
        if not all(c in df_raw.columns for c in cols_use):
            return f"原始数据缺少 {cmd} 所需列 {cols_use}。"
        df_clean = df_raw[cols_use].dropna().copy()
        df_clean[cols_use[1]] = pd.to_numeric(df_clean[cols_use[1]], errors="coerce").replace([np.inf, -np.inf], np.nan)
        df_clean = df_clean.dropna()
        rows_chk = sorted(f"{str(g)}\t{float(v):.12g}" for g, v in zip(df_clean[cols_use[0]], df_clean[cols_use[1]]))
        h = hashlib.sha256()
        h.update(f"{len(rows_chk)}\n".encode("utf-8"))
        for ln in rows_chk:
            h.update((ln + "\n").encode("utf-8"))
        return None if h.hexdigest() == sig["sha256"] else f"{cmd} 结果指纹与原始数据不匹配。"
    elif sig.get("columns"):
        cols_use = list(sig["columns"])
        if not all(c in df_raw.columns for c in cols_use):
            return f"原始数据缺少 {cmd} 所需列 {cols_use}。"
        df_clean = df_raw[cols_use].dropna().copy()
        for c in cols_use:
            num_try = pd.to_numeric(df_clean[c], errors="coerce")
            if num_try.notna().all():
                df_clean[c] = num_try.replace([np.inf, -np.inf], np.nan)
        df_clean = df_clean.dropna()
    else:
        return None

    def _fmt(v):
        if isinstance(v, (int, float, np.number)) and not isinstance(v, (bool, np.bool_)):
            return f"{float(v):.12g}"
        return str(v)

    rows_chk = sorted("\t".join(_fmt(v) for v in rec) for rec in df_clean[cols_use].itertuples(index=False, name=None))
    h = hashlib.sha256()
    h.update(("\0".join(str(c) for c in cols_use) + f"\0{len(rows_chk)}\n").encode("utf-8"))
    for ln in rows_chk:
        h.update((ln + "\n").encode("utf-8"))
    return None if h.hexdigest() == sig["sha256"] else f"{cmd} 结果列指纹与原始数据不匹配。"


def read(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("计划与证据文件必须为 JSON 对象")
    return obj


def assess(plan, evidence, data=None, prior=None, efa_data=None):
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
    else:
        # Also inspect nested sub-test inferable flags in stat-test results (compare2/anova/paired/regress)
        nested_failed = []
        for sub_k in ("welch", "welch_anova", "paired_t", "ols_anova"):
            sub_v = r.get(sub_k)
            if isinstance(sub_v, dict) and sub_v.get("inferable") is False:
                nested_failed.append(sub_k)
        if nested_failed:
            errors.append(f"上游主检验已拒绝推断（{', '.join(nested_failed)} inferable=False），禁止据此得出显著结论。")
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
        if data:
            sig_err = _verify_stat_test_data_signature(r, data)
            if sig_err:
                errors.append(sig_err)
            else:
                facts.append(f"已按分析列指纹核验 {cmd} 结果与原始数据一致。")
        else:
            notes.append("未提供 --data，未比对 stat-test 原始数据列指纹。")
    for message in r.get("warnings", []):
        notes.append(str(message))
    actual_target = r.get("y_col") or r.get("y")
    if plan.get("target") and actual_target and plan["target"] != actual_target:
        errors.append(f"计划结局（{plan['target']}）与实际分析结局（{actual_target}）不一致。")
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
                    # Cross-file participant ID overlap check when --data and --efa-data are both provided
                    id_checked = False
                    if data and efa_data:
                        spec_p = evidence.parent / "spec.json"
                        if spec_p.is_file():
                            spec_cfg = read(spec_p)
                            id_col = spec_cfg.get("id")
                            if id_col:
                                if data_id(efa_data) != prev["data_signature"]:
                                    errors.append("--efa-data 文件指纹与 EFA 结果不一致。")
                                else:
                                    df_c = table(data, str_cols=[id_col])
                                    df_e = table(efa_data, str_cols=[id_col])
                                    if id_col in df_c.columns and id_col in df_e.columns:
                                        ids_c = set(df_c[id_col].astype("string").str.strip().dropna()) - {""}
                                        ids_e = set(df_e[id_col].astype("string").str.strip().dropna()) - {""}
                                        overlap = ids_c & ids_e
                                        id_checked = True
                                        if overlap:
                                            errors.append(f"EFA 与 CFA 样本存在 {len(overlap)} 个重复受试者 ID，不能宣称独立样本验证。")
                                        else:
                                            facts.append(f"已跨文件核对受试者 ID（{id_col}），EFA 与 CFA 无重叠。")
                    if not id_checked:
                        notes.append("两份源文件不同，仍须按受试者 ID 核实样本是否独立（可传 --data 与 --efa-data 自动核验）。")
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
    errors, notes, facts = assess(plan, a.evidence, a.data, a.efa, getattr(a, "efa_data", None))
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
    ap.add_argument("--efa-data", type=Path, help="可选：EFA 原始数据文件，配合 --data 与 spec.json 中 id 列核查跨文件受试者重叠")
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
