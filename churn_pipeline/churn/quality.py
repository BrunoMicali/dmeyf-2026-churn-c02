"""Etapa 1 — Calidad de datos. Cada función es un paso con switch en el config."""
from __future__ import annotations

import logging

import numpy as np
import polars as pl

from .core import Context, step
from .utils import feature_cols, psi

log = logging.getLogger("churn")


@step("quality", "schema_check")
def schema_check(ctx: Context, p: dict) -> Context:
    d, df = ctx.cfg["data"], ctx.df
    missing = [c for c in (d["id_col"], d["month_col"], d["target_col"]) if c not in df.columns]
    if missing:
        raise ValueError(f"Faltan columnas obligatorias: {missing}")

    dups = df.height - df.select(d["id_col"], d["month_col"]).unique().height
    if dups and p.get("fail_on_duplicates", True):
        raise ValueError(f"{dups} claves (cliente, mes) duplicadas")

    by_month = (df.group_by(d["month_col"])
                  .agg(pl.len().alias("n"),
                       *[(pl.col(d["target_col"]) == c).sum().alias(c)
                         for c in ("CONTINUA", "BAJA+1", "BAJA+2")],
                       pl.col(d["target_col"]).is_null().sum().alias("sin_clase"))
                  .sort(d["month_col"]))
    by_month.write_csv(ctx.run_dir / "quality_rows_by_month.csv")
    ctx.metrics.update({"rows": df.height, "cols": df.width, "months": by_month.height,
                        "duplicated_keys": dups})
    ctx.artifacts["rows_by_month"] = by_month
    return ctx


@step("quality", "nulls_report")
def nulls_report(ctx: Context, p: dict) -> Context:
    """% de nulos por variable y mes; marca saltos respecto de la mediana de la variable."""
    m = ctx.cfg["data"]["month_col"]
    cols = feature_cols(ctx.df, ctx.cfg)
    nulls = (ctx.df.group_by(m).agg([pl.col(c).is_null().mean() for c in cols])
                   .unpivot(index=m, variable_name="var", value_name="null_pct"))
    nulls = nulls.with_columns(
        (pl.col("null_pct") - pl.col("null_pct").median().over("var")).alias("jump"))
    flagged = nulls.filter(pl.col("jump") > p.get("jump_threshold", 0.10)).sort("jump", descending=True)
    nulls.write_parquet(ctx.run_dir / "quality_nulls.parquet")
    flagged.write_csv(ctx.run_dir / "quality_null_jumps.csv")
    ctx.metrics["null_jumps"] = flagged.height
    return ctx


@step("quality", "broken_vars")
def broken_vars(ctx: Context, p: dict) -> Context:
    """Variable 'rota' en un mes = un único valor (todo 0 / todo NA) cuando en el resto
    de los meses varía. Acción: `na` (anula ese mes) o `report` (sólo informa)."""
    m = ctx.cfg["data"]["month_col"]
    cols = feature_cols(ctx.df, ctx.cfg)
    nu = (ctx.df.group_by(m).agg([pl.col(c).n_unique() for c in cols])
                .unpivot(index=m, variable_name="var", value_name="n_unique"))
    nu = nu.with_columns(pl.col("n_unique").median().over("var").alias("med"))
    broken = nu.filter((pl.col("n_unique") <= 1) & (pl.col("med") > 2)).select(m, "var").sort(m, "var")
    broken.write_csv(ctx.run_dir / "quality_broken_vars.csv")
    ctx.artifacts["broken_vars"] = broken.rows()
    ctx.metrics["broken_var_months"] = broken.height

    if p.get("action", "na") == "na" and broken.height:
        by_var: dict[str, list] = {}
        for month, var in broken.rows():
            by_var.setdefault(var, []).append(month)
        ctx.df = ctx.df.with_columns([
            pl.when(pl.col(m).is_in(months)).then(None).otherwise(pl.col(v)).alias(v)
            for v, months in by_var.items()])
    return ctx


@step("quality", "constant_cols")
def constant_cols(ctx: Context, p: dict) -> Context:
    cols = feature_cols(ctx.df, ctx.cfg)
    nu = ctx.df.select([pl.col(c).n_unique() for c in cols]).row(0, named=True)
    const = [c for c, n in nu.items() if n <= 1]
    ctx.artifacts["constant_cols"] = const
    ctx.metrics["constant_cols"] = len(const)
    if p.get("drop", True) and const:
        ctx.df = ctx.df.drop(const)
    return ctx


@step("quality", "drift_psi")
def drift_psi(ctx: Context, p: dict) -> Context:
    """PSI de cada variable: meses de referencia vs. cada mes a monitorear."""
    m = ctx.cfg["data"]["month_col"]
    months = sorted(ctx.df[m].unique().to_list())
    n_cur = p.get("current_months", 1)
    ref_m, cur_ms = months[:-n_cur], months[-n_cur:]
    cols = feature_cols(ctx.df, ctx.cfg)
    n = p.get("sample", 200_000)

    ref = ctx.df.filter(pl.col(m).is_in(ref_m)).select(cols)
    ref = ref.sample(min(n, ref.height), seed=0).to_numpy().astype(np.float64)
    rows = []
    for cm in cur_ms:
        cur = ctx.df.filter(pl.col(m) == cm).select(cols)
        cur = cur.sample(min(n, cur.height), seed=0).to_numpy().astype(np.float64)
        for j, c in enumerate(cols):
            rows.append((cm, c, psi(ref[:, j], cur[:, j], p.get("bins", 10))))
    rep = pl.DataFrame(rows, schema=[m, "var", "psi"], orient="row").sort("psi", descending=True)
    rep.write_csv(ctx.run_dir / "quality_psi.csv")

    thr = p.get("threshold", 0.25)
    drifted = rep.filter(pl.col("psi") > thr)["var"].unique().to_list()
    ctx.artifacts["drifted_vars"] = drifted
    ctx.metrics["drifted_vars"] = len(drifted)
    if drifted:
        log.warning(f"[ALERTA drift] {len(drifted)} variables con PSI > {thr}")
    if p.get("drop_drifted", False) and drifted:
        ctx.df = ctx.df.drop(drifted)
    return ctx
