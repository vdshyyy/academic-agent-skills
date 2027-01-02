"""Compare tabular predictors on common folds. Reserve final test data before selection."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score,
                             mean_absolute_error, mean_squared_error, precision_recall_curve,
                             r2_score, roc_auc_score)
from sklearn.model_selection import (GroupKFold, GroupShuffleSplit, KFold, StratifiedKFold,
                                     TimeSeriesSplit, train_test_split)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "stat-test/scripts"))
from workbench_io import columns, data_id, finish, output_dir, table


def partitions(y, split, key, k, fraction, seed, gap=0):
    """Indices refer to original rows. Equal timestamps always stay together."""
    idx = np.arange(len(y))
    if k < 2 or not 0 < fraction < 1 or gap < 0 or (gap and split != "time"):
        raise ValueError("检查折数、测试比例和时间间隔 gap")
    if split == "time":
        t = pd.to_datetime(key, errors="raise", utc=True)
        if t.isna().any() or pd.api.types.is_numeric_dtype(key):
            raise ValueError("时间列应为完整日期或日期时间，数值时间请先转换")
        codes, dates = pd.factorize(t, sort=True)
        cut = int(len(dates) * (1 - fraction))
        dev, test = idx[codes < cut - gap], idx[codes >= cut]
        folds = [(idx[np.isin(codes, a)], idx[np.isin(codes, b)])
                 for a, b in TimeSeriesSplit(n_splits=k, gap=gap).split(np.arange(cut - gap))]
    elif split == "group":
        groups = key.astype("string").str.strip()
        if groups.isna().any() or (groups == "").any():
            raise ValueError("分组 ID 不得缺失")
        dev, test = next(GroupShuffleSplit(n_splits=1, test_size=fraction, random_state=seed)
                         .split(idx, groups=groups))
        folds = [(dev[a], dev[b]) for a, b in GroupKFold(k).split(dev, groups=groups.iloc[dev])]
    else:
        stratify = y if split == "stratified" else None
        dev, test = train_test_split(idx, test_size=fraction, random_state=seed, stratify=stratify)
        cv = (StratifiedKFold if split == "stratified" else KFold)(k, shuffle=True, random_state=seed)
        folds = [(dev[a], dev[b]) for a, b in cv.split(dev, y[dev])]
    return dev, test, folds


def preprocessing(num, cat):
    return ColumnTransformer([
        ("numeric", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), num),
        ("category", make_pipeline(SimpleImputer(strategy="most_frequent"),
                                   OneHotEncoder(handle_unknown="ignore")), cat)
    ], verbose_feature_names_out=False)


def scores(y, pred, binary, threshold=None):
    if binary:
        result = dict(auc=float(roc_auc_score(y, pred)), ap=float(average_precision_score(y, pred)),
                      brier=float(brier_score_loss(y, pred)))
        if threshold is not None:
            result["f1"] = float(f1_score(y, pred >= threshold, zero_division=0))
        return result
    return dict(rmse=float(np.sqrt(mean_squared_error(y, pred))), mae=float(mean_absolute_error(y, pred)),
                r2=float(r2_score(y, pred)) if np.ptp(y) else None)


def predict(model, x, binary):
    return model.predict_proba(x)[:, 1] if binary else model.predict(x)


def linear_shap(model, train, test, binary, out):
    """Exact interventional SHAP for the additive predictor in transformed space."""
    prep, estimator = model.steps[0][1], model.steps[1][1]
    mean = np.asarray(prep.transform(train).mean(axis=0)).ravel()
    x = prep.transform(test)
    if x.shape[0] * x.shape[1] > 5_000_000:
        raise ValueError("SHAP 矩阵过大，请合并高基数类别或关闭 --shap")
    x = x.toarray() if hasattr(x, "toarray") else x
    w = estimator.coef_.ravel()
    base = float(np.asarray(estimator.intercept_).item() + mean @ w)
    phi = (x - mean) * w
    target = estimator.decision_function(x) if binary else estimator.predict(x)
    if not np.allclose(base + phi.sum(axis=1), target, atol=1e-8):
        raise ValueError("线性 SHAP 加和校验失败")
    names = np.asarray(prep.get_feature_names_out(), dtype=str)
    np.savez_compressed(out / "linear_shap.npz", X=x, values=phi, names=names,
                        base=base, output=target, row=test.index.to_numpy())
    return dict(model="linear", scale="log_odds" if binary else "prediction",
                background="development", evaluation="test", base=base)


def run(a):
    str_cols = [a.key] if (a.split == "group" and a.key) else None
    df = table(a.input, str_cols=str_cols)
    features = columns(a.x)
    binary = a.task == "binary"
    split = a.split or ("stratified" if binary else "random")
    if not binary and split == "stratified":
        raise ValueError("连续结局请用 random、group 或 time")
    if (split in ("group", "time")) != bool(a.key):
        raise ValueError("仅 group / time 需要 --key")
    if a.y in features or a.key in features or a.key == a.y:
        raise ValueError("结局、切分键和预测变量必须分开")
    y = pd.to_numeric(df[a.y], errors="raise").to_numpy(dtype=float)
    if not np.isfinite(y).all() or np.ptp(y) == 0 or (binary and set(y) != {0, 1}):
        raise ValueError("结局须完整、有变异，二分类仅接受 0/1")
    dev, test, folds = partitions(y, split, df[a.key] if a.key else None,
                                  a.folds, a.test_size, a.seed, a.gap)
    for rows in [dev, test] + [r for pair in folds for r in pair]:
        if len(rows) < 2 or (binary and len(np.unique(y[rows])) != 2):
            raise ValueError("切分后样本不足或分类只有单一类别，请检查事件数、折数和切分设计")
    x = df[features].copy()
    explicit = columns(a.categorical) if a.categorical else []
    if set(explicit) - set(features):
        raise ValueError("--categorical 只能指定 --x 中的列")
    # Infer column types STRICTLY on development rows so held-out test cells never leak into feature typing
    cat, num = [], []
    for c in features:
        if c in explicit:
            cat.append(c)
            continue
        dev_s = x.iloc[dev][c]
        dev_nn = dev_s.dropna()
        if pd.api.types.is_bool_dtype(dev_s):
            cat.append(c)
        elif pd.api.types.is_numeric_dtype(dev_s):
            num.append(c)
        elif len(dev_nn) > 0 and pd.to_numeric(dev_nn, errors="coerce").notna().all():
            num.append(c)
        else:
            cat.append(c)
    for c in cat:
        x[c] = x[c].map(lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else np.nan).astype(object)
    for c in num:
        x[c] = pd.to_numeric(x[c], errors="coerce").astype(float)
    if num and np.isinf(x.iloc[dev][num].to_numpy(dtype=float)).any():
        raise ValueError("开发集数值特征含无穷大")
    if num and np.isinf(x.iloc[test][num].to_numpy(dtype=float)).any():
        raise ValueError("留出集数值特征含无穷大")
    for train, _ in folds:
        if x.iloc[train].isna().all().any():
            raise ValueError("某一训练折有整列缺失的特征")
    forest = RandomForestClassifier if binary else RandomForestRegressor
    candidates = {
        "baseline": DummyClassifier(strategy="prior") if binary else DummyRegressor(),
        "linear": LogisticRegression(max_iter=2000, random_state=a.seed) if binary else Ridge(solver="lsqr"),
        "forest": forest(n_estimators=120, min_samples_leaf=2, random_state=a.seed, n_jobs=1),
    }
    selection = a.metric or ("ap" if binary else "rmse")
    if selection not in (("ap", "auc", "brier") if binary else ("rmse", "mae")):
        raise ValueError("主指标与任务不匹配")
    oof = pd.DataFrame({"row": np.arange(len(df)), "y": y, "fold": -1})
    fold_scores, split_rows = [], []
    for i, (tr, va) in enumerate(folds):
        oof.loc[va, "fold"] = i
        split_rows.append(dict(train=tr.tolist(), valid=va.tolist()))
        for name, estimator in candidates.items():
            pipe = make_pipeline(preprocessing(num, cat), estimator)
            pipe.fit(x.iloc[tr], y[tr])
            pred = predict(pipe, x.iloc[va], binary)
            oof.loc[va, name] = pred
            fold_scores.append(dict(model=name, fold=i, n=len(va), **scores(y[va], pred, binary)))
    oof = oof[oof.fold >= 0].copy()
    if oof.isna().any().any() or set(oof.row) & set(test):
        raise ValueError("折外预测与留出集发生冲突")
    comparison = {}
    thresholds = {}
    for name in candidates:
        if binary:
            p, r, grid = precision_recall_curve(oof.y, oof[name])
            f1 = 2 * p[:-1] * r[:-1] / np.maximum(p[:-1] + r[:-1], 1e-15)
            thresholds[name] = float(grid[np.argmax(f1)])
        comparison[name] = scores(oof.y, oof[name], binary, thresholds.get(name))
    sign = -1 if selection in ("ap", "auc") else 1
    winner = min(comparison, key=lambda m: sign * comparison[m][selection])
    out = output_dir(a.out)
    # Refit on development only. The test set never participates in model or threshold selection.
    final = make_pipeline(preprocessing(num, cat), candidates[winner]).fit(x.iloc[dev], y[dev])
    pred = predict(final, x.iloc[test], binary)
    metrics = scores(y[test], pred, binary, thresholds.get(winner))
    holdout = pd.DataFrame({"row": test, "y": y[test], winner: pred})
    if binary:
        holdout["label"] = (pred >= thresholds[winner]).astype(int)
    holdout.to_csv(out / "test.csv", index=False)
    oof.to_csv(out / "oof.csv", index=False)
    pd.DataFrame(fold_scores).to_csv(out / "fold_metrics.csv", index=False)
    summary = dict(command="stat-ml", task=a.task, data_signature=data_id(a.input), y_col=a.y,
                   x_cols=features, categorical=cat, split=split, key=a.key, gap=a.gap, seed=a.seed,
                   test_size=a.test_size, n_folds=a.folds,
                   nobs=len(y), n_oof=len(oof), n_test=len(test), folds=split_rows,
                   development_rows=dev.tolist(), test_rows=test.tolist(),
                   metric=selection, selected=winner, oof_metrics=comparison, thresholds=thresholds,
                   test_metrics=metrics, metrics_scope="held_out", models=list(candidates))
    lines = ["# 预测建模比较", f"结局 {a.y}，切分 {split}，开发集 {len(dev)} 行，折外 {len(oof)} 行，独立留出 {len(test)} 行。",
             f"所有模型共用 {a.folds} 折，插补、标准化和类别编码仅拟合训练折。按折外 {selection} 选择 {winner}。",
             "| 模型 | 折外主指标 | 各折标准差 |\n|---|---:|---:|\n" + "\n".join(
                 f"| {m} | {comparison[m][selection]:.4f} | "
                 f"{np.std([v[selection] for v in fold_scores if v['model']==m], ddof=1):.4f} |"
                 for m in candidates),
             "折间标准差描述波动，不是置信区间。折外结果参与选择，请用留出集报告最终表现。",
             f"## 留出集 · {winner}", "，".join(f"{k} = {v:.4f}" for k,v in metrics.items() if v is not None)]
    if split == "time":
        lines.append(f"按唯一时点滚动验证，留出前及每折间隔 {a.gap} 个时点。初始训练窗口无折外预测。")
    if binary:
        lines.append(f"折外 F1 最大化阈值 {thresholds[winner]:.6g}，留出集沿用该阈值。")
    if a.shap:
        linear = make_pipeline(preprocessing(num, cat), candidates["linear"]).fit(x.iloc[dev], y[dev])
        summary["shap"] = linear_shap(linear, x.iloc[dev], x.iloc[test], binary, out)
        lines.append("归因仅解释线性对照模型，使用开发集背景均值和编码后特征，"
                     + ("单位为对数几率。" if binary else "单位为预测值。") + "不能据此解释其他模型或推断因果。")
    finish(out, summary, lines)
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--task", choices=["binary", "regression"], required=True)
    ap.add_argument("--y", required=True)
    ap.add_argument("--x", required=True)
    ap.add_argument("--categorical")
    ap.add_argument("--split", choices=["stratified", "random", "group", "time"])
    ap.add_argument("--key")
    ap.add_argument("--metric", choices=["ap", "auc", "brier", "rmse", "mae"])
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--test-size", type=float, default=0.2)
    ap.add_argument("--gap", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--shap", action="store_true")
    a = ap.parse_args()
    try:
        result = run(a)
        print(result["selected"], result["test_metrics"], a.out / "report.md")
    except (ValueError, KeyError, OSError) as e:
        ap.error(str(e))


if __name__ == "__main__":
    main()
