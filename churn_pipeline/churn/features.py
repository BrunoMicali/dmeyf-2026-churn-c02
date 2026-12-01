"""Etapa 2 — Feature engineering con Polars (expresiones vectorizadas, sin loops por fila)."""
from __future__ import annotations

import logging

import polars as pl

from .core import Context, step
from .utils import feature_cols

log = logging.getLogger("churn")
F32 = pl.Float32


def _base_cols(ctx: Context, p: dict) -> list[str]:
    """Columnas sobre las que se generan lags/rolling: las originales (no las derivadas)."""
    base = ctx.artifacts.get("base_cols") or feature_cols(ctx.df, ctx.cfg)
    ctx.artifacts.setdefault("base_cols", base)
    only = p.get("cols")
    return [c for c in base if c in only] if only else base


def _keys(ctx: Context):
    d = ctx.cfg["data"]
    return d["id_col"], d["month_col"]


@step("features", "inflation")
def inflation(ctx: Context, p: dict) -> Context:
    """Neutraliza la inflación en variables monetarias.
    - rank: percentil dentro del mes, separando positivos/negativos y dejando el 0 en 0.
    - ipc : divide por un índice de precios (csv con columnas foto_mes, indice)."""
    _, m = _keys(ctx)
    prefixes = tuple(p.get("prefixes", ["m"]))
    cols = [c for c in feature_cols(ctx.df, ctx.cfg) if c.startswith(prefixes)]
    ctx.artifacts["monetary_cols"] = cols

    if p.get("method", "rank") == "rank":
        exprs = []
        for c in cols:
            x = pl.col(c)
            pos = pl.when(x > 0).then(x).rank("average").over(m) / (x > 0).sum().over(m)
            neg = pl.when(x < 0).then(-x).rank("average").over(m) / (x < 0).sum().over(m)
            exprs.append(pl.when(x > 0).then(pos).when(x < 0).then(-neg)
                           .when(x == 0).then(0.0).otherwise(None).cast(F32).alias(c))
        ctx.df = ctx.df.with_columns(exprs)
    else:
        ipc = pl.read_csv(p["ipc_path"]).select(pl.col("foto_mes").alias(m), pl.col("indice").cast(pl.Float64))
        ref = ipc.filter(pl.col(m) == ipc[m].max())["indice"][0]
        ctx.df = (ctx.df.join(ipc, on=m, how="left")
                        .with_columns([(pl.col(c) * ref / pl.col("indice")).cast(F32).alias(c) for c in cols])
                        .drop("indice"))
    log.info(f"[inflation] {len(cols)} columnas monetarias ({p.get('method', 'rank')})")
    return ctx


@step("features", "ratios")
def ratios(ctx: Context, p: dict) -> Context:
    """Ratios definidos en el config: [[numerador, denominador], ...]."""
    exprs = []
    for num, den in p.get("pairs", []):
        if num in ctx.df.columns and den in ctx.df.columns:
            exprs.append((pl.col(num) / pl.when(pl.col(den) != 0).then(pl.col(den)))
                         .cast(F32).alias(f"ratio_{num}__{den}"))
    if exprs:
        ctx.df = ctx.df.with_columns(exprs)
    return ctx


@step("features", "lags")
def lags(ctx: Context, p: dict) -> Context:
    idc, m = _keys(ctx)
    cols = _base_cols(ctx, p)
    ks = p.get("n", [1, 2, 3])
    ctx.df = ctx.df.with_columns([
        pl.col(c).shift(k).over(idc, order_by=m).cast(F32).alias(f"{c}_lag{k}")
        for c in cols for k in ks])
    ctx.artifacts["lag_n"] = ks
    return ctx


@step("features", "deltas", requires=["features.lags"])
def deltas(ctx: Context, p: dict) -> Context:
    cols = _base_cols(ctx, p)
    ks = [k for k in p.get("n", ctx.artifacts["lag_n"]) if k in ctx.artifacts["lag_n"]]
    ctx.df = ctx.df.with_columns([
        (pl.col(c) - pl.col(f"{c}_lag{k}")).cast(F32).alias(f"{c}_delta{k}")
        for c in cols for k in ks if f"{c}_lag{k}" in ctx.df.columns])
    return ctx


@step("features", "rolling")
def rolling(ctx: Context, p: dict) -> Context:
    """Media / mín / máx móviles por cliente (incluye el mes actual)."""
    idc, m = _keys(ctx)
    cols = _base_cols(ctx, p)
    aggs = p.get("aggs", ["mean", "min", "max"])
    exprs = []
    for c in cols:
        for w in p.get("windows", [3, 6]):
            for a in aggs:
                e = getattr(pl.col(c), f"rolling_{a}")(window_size=w, min_samples=1)
                exprs.append(e.over(idc, order_by=m).cast(F32).alias(f"{c}_roll{a}{w}"))
    ctx.df = ctx.df.with_columns(exprs)
    return ctx


@step("features", "trend")
def trend(ctx: Context, p: dict) -> Context:
    """Pendiente de la regresión lineal de cada variable sobre los últimos `window` meses."""
    idc, m = _keys(ctx)
    w = p.get("window", 6)
    cols = _base_cols(ctx, p)
    t = pl.int_range(pl.len()).over(idc, order_by=m).cast(pl.Float64)

    def rmean(e):
        return e.rolling_mean(window_size=w, min_samples=2).over(idc, order_by=m)

    ctx.df = ctx.df.with_columns(_t=t)
    mt, mt2 = rmean(pl.col("_t")), rmean(pl.col("_t") ** 2)
    var_t = mt2 - mt ** 2
    ctx.df = ctx.df.with_columns([
        ((rmean(pl.col("_t") * pl.col(c)) - mt * rmean(pl.col(c))) / pl.when(var_t > 0).then(var_t))
        .cast(F32).alias(f"{c}_trend{w}") for c in cols]).drop("_t")
    return ctx
