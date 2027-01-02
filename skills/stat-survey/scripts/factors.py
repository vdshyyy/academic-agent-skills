"""Scale diagnostics for complete cases, continuous approximation, independent sampling."""
from __future__ import annotations

import numpy as np
from scipy.optimize import minimize
from scipy.stats import chi2


def diagnostics(x):
    n, p = x.shape
    if p < 3 or n <= p + 2 or not np.isfinite(x).all() or np.any(x.std(axis=0) == 0):
        raise ValueError("至少需三题，完整样本数须大于题数加二，题项不得为常量")
    r = np.corrcoef(x, rowvar=False)
    if np.linalg.eigvalsh(r).min() < 1e-8:
        raise ValueError("题项相关矩阵奇异或近奇异，请检查重复题项")
    inv = np.linalg.inv(r)
    d = np.sqrt(inv.diagonal())
    partial = inv / np.outer(d, d)
    a, b = r.copy(), partial.copy()
    np.fill_diagonal(a, 0)
    np.fill_diagonal(b, 0)
    ss, ps = (a*a).sum(axis=0), (b*b).sum(axis=0)
    stat = -(n - 1 - (2*p+5)/6) * np.linalg.slogdet(r)[1]
    df = p*(p-1)//2
    return r, dict(kmo=float(ss.sum()/(ss+ps).sum()),
                   bartlett_chi2=float(stat), df=df, p=float(chi2.sf(stat, df)))


def alpha(x):
    p = x.shape[1]
    total = x.sum(axis=1).var(ddof=1)
    if p < 2 or total <= 0:
        raise ValueError("无法估计内部一致性，请核对量表和反向计分")
    return float(p/(p-1) * (1-x.var(axis=0, ddof=1).sum()/total))


def efa(r, k):
    """Iterated principal axis extraction and orthogonal varimax."""
    p = len(r)
    if k < 1 or (p-k)**2 < p+k:
        raise ValueError("因子数超出探索性模型可识别范围")
    reduced = r.copy()
    h = 1 - 1 / np.diag(np.linalg.inv(r))
    for _ in range(1000):
        np.fill_diagonal(reduced, h)
        vals, vecs = np.linalg.eigh(reduced)
        if vals[-k] <= 0:
            raise ValueError("正特征根不足，无法提取指定数量的因子")
        load = vecs[:, : -k-1 : -1] * np.sqrt(vals[: -k-1 : -1])
        h_new = (load**2).sum(axis=1)
        if np.max(abs(h_new-h)) < 1e-6:
            break
        h = h_new
    else:
        raise ValueError("主轴因子提取未收敛，请复查因子数")
    if np.max(h_new) >= 1:
        raise ValueError("出现 Heywood 解，请检查题项与因子数")
    rotation = np.eye(k)
    prev = 0
    for _ in range(300):
        v = load @ rotation
        u, s, vt = np.linalg.svd(load.T @ (v**3 - v*(v**2).mean(axis=0)))
        rotation = u @ vt
        if s.sum() <= prev * (1 + 1e-8):
            break
        prev = s.sum()
    else:
        raise ValueError("Varimax 旋转未收敛")
    rotated = load @ rotation
    return rotated * np.sign(rotated[np.abs(rotated).argmax(axis=0), np.arange(k)])


def cfa(r, n, sizes):
    """Simple-structure normal ML. Unit factor variances, free correlations, diagonal errors."""
    p, k = len(r), len(sizes)
    if sum(sizes) != p or min(sizes) < 3:
        raise ValueError("每因子须有至少 3 个非交叠题项")
    index = np.repeat(np.arange(k), sizes)
    triangle = np.tril_indices(k, -1)
    df = p*(p+1)//2 - 2*p - len(triangle[0])
    logdet = np.linalg.slogdet(r)[1]

    def unpack(z):
        L = np.zeros((p, k))
        L[np.arange(p), index] = z[:p]
        lower = np.eye(k)
        lower[triangle] = z[2*p:]
        lower /= np.linalg.norm(lower, axis=1, keepdims=True)
        phi = lower @ lower.T
        return L, phi, z[p:2*p]

    def discrepancy(z):
        load, phi, err = unpack(z)
        fitted = load @ phi @ load.T + np.diag(err)
        return np.linalg.slogdet(fitted)[1] + np.trace(np.linalg.solve(fitted, r)) - logdet - p

    start = np.r_[np.full(p, .7), np.full(p, .51), np.zeros(len(triangle[0]))]
    fit = minimize(discrepancy, start, method="L-BFGS-B",
                   bounds=[(-2, 2)]*p + [(1e-6, 2)]*p + [(-10, 10)]*len(triangle[0]),
                   options={"maxiter": 1000, "maxfun": 50000, "ftol": 1e-12})
    if not fit.success or not np.isfinite(fit.fun):
        raise ValueError("CFA 未收敛，不报告拟合指标")
    L, phi, err = unpack(fit.x)
    if err.min() < 1e-5 or np.linalg.eigvalsh(phi).min() < 1e-4:
        raise ValueError("CFA 出现边界解或因子近乎重合，不报告该模型")
    s = L @ phi @ L.T + np.diag(err)
    sd = np.sqrt(np.diag(s))
    loadings = L.sum(axis=1)/sd
    residual = r - s / np.outer(sd,sd)
    stat = max(0., (n-1)*float(fit.fun))
    base = -(n-1)*logdet
    delta = max(stat-df, 0)
    denom = max(delta, base-p*(p-1)/2, 0.)
    return dict(chi2=stat, df=df, p=float(chi2.sf(stat, df)) if df else None,
                cfi=float(1-delta/denom) if df and denom else None,
                rmsea=float(np.sqrt(delta/((n-1)*df))) if df else None,
                srmr=float(np.sqrt(np.mean(residual[np.tril_indices(p)]**2))),
                standardized_loadings=loadings.tolist(), factor_correlations=phi.tolist())
