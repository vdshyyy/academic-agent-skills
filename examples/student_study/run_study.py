"""Reproducible synthetic student study. No survey responses or real identities."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"


def sample(seed, n=360, id_offset=0):
    rng = np.random.default_rng(seed)
    x, noise, sleep = rng.normal(size=(3, n))
    m = .52*x + .85*noise
    z = .28*x + .49*m + .25*sleep + rng.normal(size=n)
    df = pd.DataFrame({"id": [f"S{id_offset + i:04d}" for i in range(n)], "campus": np.arange(n)%24, "sleep": sleep,
                       "duration": rng.integers(40, 360, n), "group": rng.choice(["A","B","C"], size=n),
                       "score": z, "event": (z > .65).astype(int)})
    for prefix, latent in (("X", x), ("M", m)):
        for j in range(1,5):
            df[f"{prefix}{j}"] = np.clip(np.rint(3 + .82*latent + rng.normal(0,.68,n)), 1, 5)
    df["X4"] = 6-df["X4"]
    df.loc[:2, "sleep"] = np.nan
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    d = a.out.resolve()
    d.mkdir(parents=True, exist_ok=False)
    train = sample(a.seed, id_offset=0)
    train.to_csv(d/"study.csv", index=False)
    sample(a.seed+1, id_offset=1000).to_csv(d/"independent.csv", index=False)
    spec = {"range":[1,5], "scales":{"support":["X1","X2","X3","X4"],"engagement":["M1","M2","M3","M4"]},
            "reverse":["X4"],"id":"id","duration":"duration","min_seconds":60}
    (d/"scale.json").write_text(json.dumps(spec),encoding="utf-8")

    def run(script, *args):
        subprocess.run([sys.executable, str(SKILLS/script), *args], cwd=d, check=True)

    survey = "stat-survey/scripts/survey.py"
    run(survey,"efa","study.csv","--spec","scale.json","--factors","2","--out","explore")
    run(survey,"cfa","independent.csv","--spec","scale.json","--out","confirm")
    scored = pd.read_csv(d/"explore/scores.csv").set_index("row").join(train[["score","sleep","group","campus","event"]])
    scored.to_csv(d/"analysis.csv",index=False)
    for mode in ("mediation","moderation"):
        run(survey,mode,"analysis.csv","--x","support","--via","engagement","--y","score","--controls","sleep","--out",mode)
    for task, target in (("binary","event"), ("regression","score")):
        run("stat-ml/scripts/experiment.py","analysis.csv","--task",task,"--y",target,
            "--x","support,engagement,sleep,group","--split","group","--key","campus",
            "--shap","--seed",str(a.seed),"--out",task)
        run("plot-ml/scripts/plot_experiment.py",task+"/result.json","--out",task+"_plots")
    plan = {"question":"在未参与建模的校区，能否识别模拟数据中的高分学生？",
            "population":"模拟校区的学生", "unit":"学生", "sampling":"24 个模拟校区",
            "estimand":"新校区的平均精确率 AP", "design":"observational", "goal":"prediction",
            "claim":"仅描述模拟数据的校区外预测表现", "split":"group", "key":"campus",
            "metric":"ap","target":"event","availability":"预测前测量问卷与睡眠",
            "sensitivity":"替换校区划分种子并比较折间波动"}
    (d/"plan.json").write_text(json.dumps(plan,ensure_ascii=False), encoding="utf-8")
    run("stat-research/scripts/review.py","plan.json","binary/result.json",
        "--data","analysis.csv","--defense","--out","review","--strict")
    print("PASS",d)


if __name__ == "__main__":
    main()
