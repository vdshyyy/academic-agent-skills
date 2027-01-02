"""Independent numerical checks, leakage traps and cross-skill contracts."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd
from scipy import stats

from tests._test_helpers import load_module

ml = load_module("experiment_v4", "skills/stat-ml/scripts/experiment.py")
survey = load_module("survey_v4", "skills/stat-survey/scripts/survey.py")
review = load_module("review_v4", "skills/stat-research/scripts/review.py")
study = load_module("study_v4", "examples/student_study/run_study.py")


class TestStudent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)
        self.df = study.sample(2026, 240)
        self.source = self.d/"in.csv"
        self.df.to_csv(self.source, index=False)
        self.spec = self.d/"spec.json"
        self.spec.write_text(json.dumps({"range":[1,5], "scales":{"X":["X1","X2","X3","X4"],
                                  "M":["M1","M2","M3","M4"]}, "reverse":["X4"], "id":"id"}))
        self.a = SimpleNamespace(input=self.source, out=self.d/"out", spec=self.spec, mode="efa", factors=2,
                                 task="binary", x="X1,M1,sleep,group", y="event", split="group", key="campus",
                                 folds=3, test_size=.25, gap=0, seed=17, categorical=None, metric=None, shap=True)
        self.plan = dict(question="Q",population="P",unit="student",sampling="group",estimand="AP",
                         design="observational",goal="prediction",target="event",availability="t0",split="group",
                         metric="ap",key="campus",claim="out-of-sample",sensitivity="change seed")

    def test_group_disjoint_oof_and_test_isolation(self):
        first = ml.run(self.a)
        train, test = first["development_rows"], first["test_rows"]
        groups = self.df.campus
        self.assertFalse(set(groups.iloc[train]) & set(groups.iloc[test]))
        for fold in first["folds"]:
            self.assertFalse(set(groups.iloc[fold["train"]]) & set(groups.iloc[fold["valid"]]))
        self.assertCountEqual(pd.read_csv(self.a.out/"oof.csv").row, train)
        self.df.loc[test, "sleep"] = 1e6
        self.df.loc[test, "group"] = "unseen"
        self.df.loc[test, "event"] = 1-self.df.loc[test, "event"]
        self.df.to_csv(self.source,index=False)
        self.a.out = self.d/"second"
        second = ml.run(self.a)
        for k in ("thresholds","oof_metrics","selected"):
            self.assertEqual(first[k],second[k])
        with np.load(self.a.out/"linear_shap.npz") as z:
            self.assertNotIn("group_unseen", z["names"])
            np.testing.assert_allclose(z["base"]+z["values"].sum(axis=1), z["output"], atol=1e-8)

    def test_time_ties_and_embargo(self):
        dates = pd.Series(pd.date_range("2024-01-01",periods=60).repeat(2)).sample(frac=1,random_state=4)
        dev, test, folds = ml.partitions(np.arange(120), "time", dates, 4,.2,1,2)
        for a,b in [(dev,test)]+folds:
            self.assertGreaterEqual((dates.iloc[b].min()-dates.iloc[a].max()).days,3)
        self.assertNotIn(dates.argmin(), np.concatenate([v for _,v in folds]))

    def test_invalid_target_key_and_nonempty_dir(self):
        for x in ("event,X1", "campus", "X1,X1"):
            self.a.x = x
            with self.assertRaises(ValueError):
                ml.run(self.a)
        with self.assertRaises(ValueError):
            ml.output_dir(self.d)

    def test_regression_constant_holdout_and_residuals(self):
        self.a.task, self.a.y, self.a.key, self.a.split = "regression","score",None,"random"
        reg = ml.run(self.a)
        frame = pd.read_csv(self.a.out/"test.csv")
        self.assertAlmostEqual(reg["test_metrics"]["rmse"], np.mean((frame.y-frame[reg["selected"]])**2)**.5)
        self.assertFalse(reg["thresholds"])
        self.assertEqual(reg["shap"]["scale"], "prediction")

    def test_factors_known_population(self):
        from factors import cfa, efa
        load = np.array([.9,.8,.7,.65,.62,.75,.81,.85])
        mat = np.zeros((8,2))
        mat[:4,0],mat[4:,1] = load[:4],load[4:]
        r = mat @ np.array([[1,.3],[.3,1]]) @ mat.T + np.diag(1-load**2)
        fit = cfa(r, 400, [4,4])
        self.assertEqual(fit["df"],19)
        np.testing.assert_allclose(fit["standardized_loadings"],load,atol=.0002)
        self.assertAlmostEqual(fit["factor_correlations"][0][1],.3,places=4)
        self.assertLess(fit["srmr"],.0002)
        self.assertIsNone(cfa(r[:3,:3],100,[3])["cfi"])
        fac = efa(r,2)
        self.assertGreater(abs(np.mean(fac[:4],axis=0)-np.mean(fac[4:],axis=0)).min(),.4)

    def test_reliability_and_bartlett(self):
        import pingouin as pg
        from factors import alpha, diagnostics
        q = self.df[["M1","M2","M3","M4"]]
        x = q.to_numpy()
        self.assertAlmostEqual(alpha(x),pg.cronbach_alpha(q)[0])
        r, result = diagnostics(x)
        stat = -(len(q)-1-13/6)*np.log(np.linalg.det(r))
        self.assertAlmostEqual(result["bartlett_chi2"], stat)
        self.assertAlmostEqual(result["p"],stats.chi2.sf(stat,6))
        with self.assertRaises(ValueError):
            diagnostics(np.column_stack([x,x[:,0]]))

    def test_screener_preserves_flagged_people(self):
        self.df.loc[1, "id"] = self.df.loc[0,"id"]
        self.df.loc[2, "X4"] = np.nan
        self.df.to_csv(self.source,index=False)
        self.a.mode = "screen"
        result = survey.scale_analysis(self.a)
        self.assertEqual(result["nobs"],239)
        self.assertEqual(pd.read_csv(self.a.out/"flags.csv").duplicate_id.sum(),2)
        recoded = pd.read_csv(self.a.out/"recoded.csv")
        np.testing.assert_allclose(recoded.X4,6-self.df.X4)
        self.df.loc[0,"M1"] = 999
        self.df.to_csv(self.source,index=False)
        with self.assertRaisesRegex(ValueError,"非法值"):
            survey.scale_analysis(self.a)

    def test_cfa_same_sample_not_independent(self):
        survey.scale_analysis(self.a)
        prior = self.a.out/"result.json"
        self.a.mode, self.a.out = "cfa", self.d/"confirm"
        survey.scale_analysis(self.a)
        self.plan.update(goal="measurement",structure="two")
        errors,_,_ = review.assess(self.plan,self.a.out/"result.json",self.source,prior)
        self.assertTrue(any("不能宣称独立验证" in m for m in errors))

    def test_paths_identities_and_interaction(self):
        self.a.x, self.a.y, self.a.via, self.a.controls = "X1","score","M1",None
        self.a.mode, self.a.bootstrap = "mediation",300
        m = survey.paths(self.a)
        self.assertAlmostEqual(m["total"],stats.linregress(self.df.X1,self.df.score).slope)
        self.assertAlmostEqual(m["a"]*m["b"],m["indirect"])
        self.a.mode, self.a.out = "moderation", self.d/"mod"
        mod = survey.paths(self.a)
        x = np.column_stack([np.ones(len(self.df)),self.df.X1,self.df.M1,self.df.X1*self.df.M1])
        self.assertAlmostEqual(mod["interaction"],np.linalg.lstsq(x,self.df.score,rcond=None)[0][-1])

    def test_prediction_audit_blocks_tampering(self):
        r = ml.run(self.a)
        file = self.a.out/"result.json"
        self.assertFalse(review.assess(self.plan,file,self.source)[0])
        r["test_metrics"]["ap"] = .9999
        file.write_text(json.dumps(r))
        self.assertTrue(review.assess(self.plan,file,self.source)[0])
        (self.a.out/"test.csv").write_text("changed")
        with self.assertRaisesRegex(ValueError,"指纹"):
            review.assess(self.plan,file,self.source)

    def test_design_and_in_sample_claim(self):
        evidence = self.d/"logistic.json"
        evidence.write_text(json.dumps({"command":"logistic","metrics_scope":"in_sample"}))
        errors,_,_ = review.assess(self.plan,evidence)
        self.assertTrue(any("样本内" in x for x in errors))
        self.plan.update(goal="causal")
        errors,notes,_ = review.assess(self.plan,None)
        self.assertTrue(any("识别策略" in x for x in errors))
        self.assertTrue(notes)
