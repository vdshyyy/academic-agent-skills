"""Questionnaire audit, scale scoring, exploratory/confirmatory factors and path contrasts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "stat-test/scripts")]
from factors import alpha, cfa, diagnostics, efa
from workbench_io import columns, data_id, finish, output_dir, table, write_json


def scale_analysis(a):
    config = json.loads(a.spec.read_text(encoding="utf-8-sig"))
    groups = config["scales"]
    if not isinstance(groups, dict) or not groups or any(not isinstance(g, list) or len(g)<3 for g in groups.values()):
        raise ValueError("scales 须为量表名到题项列表的映射，每量表至少三题")
    items = [item for group in groups.values() for item in group]
    reverse = config.get("reverse", [])
    low, high = config["range"]
    if (not isinstance(low, int) or not isinstance(high, int) or low >= high or len(set(items)) != len(items)
            or not isinstance(reverse, list) or len(set(reverse)) != len(reverse) or set(reverse)-set(items)):
        raise ValueError("请检查整数计分范围、重复题项与反向题名称")
    if "row" in groups or "source_row" in items:
        raise ValueError("row 和 source_row 是保留列名")
    if any(config.get(k) in items for k in ("id", "duration")):
        raise ValueError("受试者 ID、作答时长不可用作题项")
    id_col = config.get("id")
    df = table(a.input, str_cols=[id_col] if id_col else None)
    raw = df[items]
    z = raw.apply(pd.to_numeric, errors="coerce")
    bad = raw.notna() & (z.isna() | (z < low) | (z > high) | (z % 1 != 0))
    if bad.any().any():
        raise ValueError(f"有 {int(bad.sum().sum())} 个非法值，涉及 {list(z.columns[bad.any()])}，请核对计分范围")
    flags = pd.DataFrame({"row": df.index, "missing": z.isna().sum(axis=1),
                          "straightline": (z.nunique(axis=1)==1) & z.notna().all(axis=1)})
    if "duration" in config:
        seconds = pd.to_numeric(df[config["duration"]], errors="raise")
        threshold = float(config["min_seconds"])
        if threshold <= 0 or not np.isfinite(threshold) or (seconds < 0).any():
            raise ValueError("检查作答时间和阈值")
        flags["too_fast"] = seconds < threshold
        flags["time_missing"] = seconds.isna()
    if id_col:
        ids = df[id_col].astype("string").str.strip()
        ids = ids.where(ids.notna() & (ids != ""), pd.NA)
        flags["duplicate_id"] = ids.notna() & ids.duplicated(keep=False)
        flags["id_missing"] = ids.isna()
    flags["review"] = flags.drop(columns="row").astype(bool).any(axis=1)
    out = output_dir(a.out)
    flags.to_csv(out/"flags.csv", index=False)
    write_json(out/"spec.json", config)
    z[reverse] = low + high - z[reverse]
    z.insert(0, "source_row", df.index)
    z.to_csv(out/"recoded.csv", index=False)
    z = z.set_index("source_row").dropna()
    warnings = ["直线作答、耗时和重复 ID 仅供核实，不自动删卷。统计量和量表均分采用全部所选题项的完整个案。",
                "等级题按近似连续变量处理，使用 Pearson 相关，未校正复杂抽样或聚类。"]
    payload = dict(command="stat-survey", analysis=a.mode, data_signature=data_id(a.input),
                   n_total=len(df), nobs=len(z), n_review=int(flags.review.sum()), warnings=warnings,
                   items=items, reverse=reverse, scales=list(groups))
    lines = ["# 问卷质量与量表分析", f"原始 {len(df)} 份，需核实 {flags.review.sum()} 份，完整个案 {len(z)} 份。",
             "反向题 " + ("、".join(reverse) if reverse else "无")]
    if a.mode == "screen":
        finish(out, payload, lines + warnings)
        return payload
    r, checks = diagnostics(z.to_numpy(float))
    payload["diagnostics"] = checks
    lines.append(f"KMO = {checks['kmo']:.3f}，Bartlett χ²({checks['df']}) = {checks['bartlett_chi2']:.3f}，p = {checks['p']:.4g}。")
    if len(z) < 5 * len(items):
        warnings.append("每题完整样本不足 5 个，因子解可能不稳定，请结合载荷和样本设计复核。")
    scores = pd.DataFrame({"row": z.index})
    reliability = {}
    rows = []
    for name, names in groups.items():
        x = z[names].to_numpy(float)
        scores[name] = x.mean(axis=1)
        rel = {"alpha": alpha(x), "omega_total": None}
        try:
            model = cfa(np.corrcoef(x, rowvar=False), len(z), [len(names)])
            load = np.asarray(model["standardized_loadings"])
            sd = x.std(axis=0, ddof=1)
            shared = float((load @ sd)**2)
            rel["omega_total"] = shared/(shared + float((1-load**2) @ (sd**2)))
            rel["one_factor_fit"] = model
            if np.min(load)*np.max(load) < 0:
                warnings.append(f"{name} 含异向载荷，请检查反向计分和单维假设。")
        except ValueError as exc:
            warnings.append(f"{name} 的单因子 ω 无法估计。{exc}")
        reliability[name] = rel
        omega = rel["omega_total"]
        lines.append(f"**{name}**　α = {rel['alpha']:.3f}，单因子 ω = " +
                     (f"{omega:.3f}" if omega is not None else "不可估计"))
        for i, item in enumerate(names):
            others = np.delete(x, i, axis=1)
            rows.append(dict(scale=name, item=item, corrected_item_total=np.corrcoef(x[:,i], others.sum(axis=1))[0,1],
                             alpha_if_deleted=alpha(others)))
    payload["reliability"] = reliability
    scores.to_csv(out/"scores.csv", index=False)
    pd.DataFrame(rows).to_csv(out/"item_diagnostics.csv", index=False)
    if a.mode == "efa":
        if not a.factors:
            raise ValueError("请预先指定 --factors，并比较相邻因子解")
        load = efa(r, a.factors)
        pd.DataFrame(load, index=items, columns=[f"F{i+1}" for i in range(a.factors)]).to_csv(out/"loadings.csv")
        payload["efa"] = dict(factors=a.factors, loadings=load.tolist(),
                              communalities=(load**2).sum(axis=1).tolist())
        lines.append(f"主轴法提取 {a.factors} 个因子，正交 Varimax 旋转。载荷见 loadings.csv。")
        warnings.append("探索得到的结构需在独立样本验证。因子符号和顺序不唯一。")
    elif a.mode == "cfa":
        fit = cfa(r, len(z), [len(g) for g in groups.values()])
        payload["cfa"] = fit
        lines.append("预设简单结构，因子可相关、误差不相关，正态极大似然。"
                     + "，".join(f"{key} = {fit[key]:.4g}" for key in ["chi2","df","p","cfi","rmsea","srmr"]
                                if fit[key] is not None))
        if fit["df"] == 0:
            warnings.append("恰好识别，整体拟合无法检验。")
        warnings.append("请说明结构是否在看数据前指定。对同一批探索样本重拟合不能称为独立验证。")
        pd.DataFrame({"item": items, "scale": [k for k, g in groups.items() for _ in g],
                      "loading": fit["standardized_loadings"]}).to_csv(out/"loadings.csv",index=False)
    finish(out, payload, lines + warnings)
    return payload


def paths(a):
    """Continuous observed-variable paths only. No latent or causal identification assumed."""
    controls = columns(a.controls) if a.controls else []
    names = [a.x, a.y, a.via] + controls
    if len(set(names)) != len(names):
        raise ValueError("路径变量与控制变量不得重复")
    raw = table(a.input)
    data = raw[names].apply(pd.to_numeric, errors="raise").dropna().to_numpy(float)
    if len(data) <= len(names)+2 or not np.isfinite(data).all():
        raise ValueError("完整观测不足或含无穷大")
    x, y, m, *c = data.T
    design = np.column_stack((np.ones(len(data)), x, m, *c))
    if a.mode == "moderation":
        design = np.column_stack((design, (x-x.mean())*(m-m.mean())))
    if np.linalg.matrix_rank(design) < design.shape[1] or np.ptp(y) == 0:
        raise ValueError("设计矩阵秩亏或结局恒定")
    reg = sm.OLS(y, design).fit(cov_type="HC3")
    if np.any(reg.get_influence().hat_matrix_diag >= 1-1e-10) or not np.isfinite(reg.bse).all():
        raise ValueError("存在单位杠杆值或不可估计的稳健标准误")
    warning = "连续观测变量线性模型，完整个案，假设各行独立。路径系数无法单独证明因果机制。"
    result = dict(command="stat-survey", analysis=a.mode, data_signature=data_id(a.input),
                  x=a.x, y=a.y, via=a.via, controls=controls, nobs=len(data), n_total=len(raw), warnings=[warning])
    lines = ["# " + ("中介路径" if a.mode == "mediation" else "调节效应"),
             f"{a.x} → {a.y}，第三变量 {a.via}，控制项 {'、'.join(controls) or '无'}。有效样本 {len(y)}/{len(raw)}。"]
    if a.mode == "mediation":
        if a.bootstrap < 200:
            raise ValueError("Bootstrap 次数至少 200，正式报告建议 2000 以上")
        rng = np.random.default_rng(a.seed)
        base = np.delete(design, 2, axis=1)
        coef_a = np.linalg.lstsq(base, m, rcond=None)[0][1]
        indirect = float(coef_a*reg.params[2])
        draws = []
        for _ in range(a.bootstrap):
            idx = rng.integers(0, len(data), size=len(data))
            b, _, rank, _ = np.linalg.lstsq(design[idx], y[idx], rcond=None)
            if rank == design.shape[1]:
                draws.append(float(np.linalg.lstsq(base[idx], m[idx], rcond=None)[0][1]*b[2]))
        if len(draws) < .95*a.bootstrap:
            raise ValueError("过多重抽样出现秩亏，拒绝报告区间")
        ci = np.percentile(draws, [2.5,97.5]).tolist()
        result.update(a=float(coef_a), b=float(reg.params[2]), direct=float(reg.params[1]),
                      indirect=indirect, total=float(reg.params[1]+indirect), ci95=ci,
                      bootstrap=a.bootstrap, valid_draws=len(draws), seed=a.seed)
        lines.append(f"间接关联 a×b = {indirect:.4g}，个案 Bootstrap 百分位 95% CI [{ci[0]:.4g}, {ci[1]:.4g}]，"
                     f"有效 {len(draws)}/{a.bootstrap} 次。直接项 {reg.params[1]:.4g}。")
    else:
        ci = reg.conf_int()[-1].tolist()
        result.update(interaction=float(reg.params[-1]), ci95=ci, p=float(reg.pvalues[-1]))
        lines.append(f"中心化交互项系数 {reg.params[-1]:.4g}，HC3 95% CI [{ci[0]:.4g}, {ci[1]:.4g}]。")
    finish(output_dir(a.out), result, lines+[warning])
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="mode", required=True)
    for mode in ["screen","reliability","efa","cfa","mediation","moderation"]:
        p = sub.add_parser(mode)
        p.add_argument("input", type=Path)
        p.add_argument("--out", type=Path, required=True)
        if mode in ("mediation","moderation"):
            for flag in ("--x","--y","--via"):
                p.add_argument(flag, required=True)
            p.add_argument("--controls")
            if mode=="mediation":
                p.add_argument("--bootstrap",type=int,default=2000)
                p.add_argument("--seed",type=int,default=42)
        else:
            p.add_argument("--spec", type=Path,required=True)
            if mode=="efa":
                p.add_argument("--factors",type=int,required=True)
    args = ap.parse_args()
    try:
        (paths if args.mode in ("mediation","moderation") else scale_analysis)(args)
        print(args.out/"report.md")
    except (KeyError, ValueError, OSError, np.linalg.LinAlgError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
