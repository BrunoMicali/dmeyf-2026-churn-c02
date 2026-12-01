"""Helpers compartidos: columnas, ganancia, PSI."""
from __future__ import annotations

import numpy as np
import polars as pl


def feature_cols(df: pl.DataFrame, cfg: dict) -> list[str]:
    d = cfg["data"]
    skip = {d["id_col"], d["month_col"], d["target_col"], "target", "target_eval", "weight"}
    return [c for c, t in df.schema.items() if c not in skip and t.is_numeric()]


def ganancia_curve(y_eval: np.ndarray, score: np.ndarray, gain: float, cost: float) -> np.ndarray:
    """Ganancia acumulada al enviar los top-k clientes ordenados por score (k = 1..n)."""
    order = np.argsort(-score, kind="stable")
    return np.cumsum(np.where(y_eval[order] == 1, gain, -cost))


def best_k(y_eval: np.ndarray, score: np.ndarray, gain: float, cost: float,
           smooth: int = 0, k_range: list[int] | None = None) -> tuple[int, float]:
    """k óptimo de envíos. `smooth` > 0 promedia la curva en una ventana (meseta) para no
    elegir un pico ruidoso. `k_range` = [k_min, k_max] restringe la búsqueda (reglamento)."""
    curve = ganancia_curve(y_eval, score, gain, cost)
    n = len(curve)
    lo, hi = 1, n
    if k_range:
        lo = max(1, min(int(k_range[0]), n))
        hi = max(lo, min(int(k_range[1]), n))
    vals = np.convolve(curve, np.ones(smooth) / smooth, mode="same") if smooth and n > smooth else curve
    k = lo + int(np.argmax(vals[lo - 1:hi]))
    return k, float(vals[k - 1])


def clip_k(k: int, k_range: list[int] | None) -> int:
    return int(min(max(k, k_range[0]), k_range[1])) if k_range else int(k)


def add_months(yyyymm: int, k: int) -> int:
    y, m = divmod(yyyymm, 100)
    t = y * 12 + (m - 1) + k
    return (t // 12) * 100 + t % 12 + 1


def psi(ref: np.ndarray, cur: np.ndarray, bins: int = 10) -> float:
    ref, cur = ref[~np.isnan(ref)], cur[~np.isnan(cur)]
    if len(ref) == 0 or len(cur) == 0:
        return float("nan")
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    r = np.histogram(ref, edges)[0] / len(ref)
    c = np.histogram(cur, edges)[0] / len(cur)
    r, c = np.clip(r, 1e-6, None), np.clip(c, 1e-6, None)
    return float(np.sum((c - r) * np.log(c / r)))


def auc(y: np.ndarray, score: np.ndarray) -> float:
    """ROC AUC vía ranking (sin sklearn)."""
    y = y.astype(bool)
    n_pos, n_neg = y.sum(), (~y).sum()
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    ranks = pl.Series(score).rank("average").to_numpy()
    return float((ranks[y].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


MESETA_DEFAULT = [0.025, 0.045]


def meseta_bounds(n: int, spec=None) -> tuple[int, int]:
    """Rango de K (1-indexado, inclusivo) de la meseta. `spec` = [lo, hi]: fracciones de la cartera (< 1, p. ej.
    [0.025, 0.045] = 2,5-4,5 % de los clientes del mes) o cantidades absolutas de envíos (>= 1, criterio anterior)."""
    lo, hi = spec or MESETA_DEFAULT
    if hi < 1:
        lo, hi = max(1, round(lo * n)), round(hi * n)
    return int(lo), int(min(hi, n))


def meseta_value(cv: np.ndarray, spec=None) -> float:
    """Ganancia media (millones) con K en la meseta, a partir de la curva acumulada de ganancia `cv`."""
    lo, hi = meseta_bounds(len(cv), spec)
    return float(cv[lo - 1:hi].mean() / 1e6)
