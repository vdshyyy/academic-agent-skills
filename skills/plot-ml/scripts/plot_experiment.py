"""Render predictions and exact linear attributions from a verified experiment."""
from pathlib import Path
from types import SimpleNamespace
import argparse
import json
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "stat-test/scripts"), str(ROOT / "viz-shared"), str(ROOT / "plot-ml/templates")]
from workbench_io import check_artifact, output_dir
import plot_cli
import viz_core as vc
import matplotlib.pyplot as plt
import ml6_shap_beeswarm_bar as bees


def regression(df, name, stem):
    ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh", base_fontsize=9)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), layout="constrained")
    y, pred = df.y, df[name]
    for i, ax in enumerate(axes):
        vc.style_sci_axes(ax, ctx, grid_axis="both")
        vc.add_panel_label(ax, "ab"[i], ctx, x=-0.13, y=1.02)
    lo, hi = min(y.min(), pred.min()), max(y.max(), pred.max())
    axes[0].plot([lo, hi], [lo, hi], "--", color=ctx["tokens"]["ink_muted"])
    axes[0].scatter(y, pred, alpha=.7, color=ctx["colors"][0])
    axes[0].set(xlabel="观测值", ylabel="预测值")
    axes[1].axhline(0, ls="--", color=ctx["tokens"]["ink_muted"])
    axes[1].scatter(pred, y-pred, alpha=.7, color=ctx["colors"][1])
    axes[1].set(xlabel="预测值", ylabel="残差（观测值 − 预测值）")
    fig.suptitle(f"留出集 · {name}    RMSE = {np.sqrt(np.mean((y-pred)**2)):.4g}")
    report = vc.save_pub_fig(fig, stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


def plot(path, out):
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("command") != "stat-ml":
        raise ValueError("请输入 stat-ml 的 result.json")
    files = {k: check_artifact(path.parent, result, k) for k in result["artifacts"]}
    output_dir(out)
    reports = []
    if result["task"] == "binary":
        for key, models, title in [("oof", result["models"], "折外比较 · 用于模型选择"),
                                   ("test", [result["selected"]], "留出集 · 最终模型")]:
            args = SimpleNamespace(csv=files[key+".csv"], sheet=None, y_true="y", score_cols=",".join(models),
                                   out=out/key, formats="png,pdf", dpi=300, palette="contrast_vivid",
                                   skin="white", title=title)
            reports.append(plot_cli.cmd_roc_pr(args))
    else:
        reports.append(regression(pd.read_csv(files["test.csv"]), result["selected"], out/"test"))
    if "shap" in result:
        with np.load(files["linear_shap.npz"], allow_pickle=False) as z:
            if not np.allclose(z["base"] + z["values"].sum(axis=1), z["output"], atol=1e-8):
                raise ValueError("SHAP 加和校验失败")
            unit = "对数几率" if result["task"] == "binary" else "预测值"
            if len(z["names"]) > 15:
                unit += " · Top 15"
            reports.append(bees.build_figure(out/"linear_shap",
                           explanation=(z["X"], z["values"], z["names"]), scale=unit))
    for report in reports:
        print(report["qa"])
        if report["qa"]["status"] == "FAIL":
            raise ValueError("图形检查失败，请复核")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        plot(args.result, args.out)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
