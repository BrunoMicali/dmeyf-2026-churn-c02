"""Perfil de calidad de datos, un mes por vez (memoria acotada: sirve para PCs de 3-16 GB).

    python scripts/profile_months.py data/parquet quality_out [--psi-threshold 0.25]

Lee `foto_mes=YYYYMM/` del dataset particionado y escribe en quality_out/:
  month_summary.csv     filas, clientes, altas, bajas, tasa BAJA+1 / BAJA+2 por mes
  var_month_stats.parquet  % nulos, % ceros, n_unique, media, desvío, mediana por variable y mes
  null_jumps.csv        variable-mes con un salto de nulos respecto de su mediana
  zero_jumps.csv        variable-mes cuyo % de ceros salta (p. ej. variable "rota" en 0)
  broken_vars.csv       variable-mes con un único valor cuando en el resto varía
  late_start_vars.csv   variables vacías hasta cierto mes (se incorporan después)
  constant_vars.csv     variables constantes en todo el período
  psi_prev.csv          PSI de cada variable contra el mes anterior
  quality_summary.md    resumen para leer
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import psi  # noqa: E402

ID, MONTH, TARGET = "numero_de_cliente", "foto_mes", "clase_ternaria"


def load_month(root: Path, m: int) -> pl.DataFrame:
    df = pl.read_parquet(root / f"{MONTH}={m}" / "*.parquet")
    if MONTH not in df.columns:
        df = df.with_columns(pl.lit(m).cast(pl.Int32).alias(MONTH))
    return df


def stats_month(df: pl.DataFrame, cols: list[str], m: int) -> list[dict]:
    n = df.height
    row = lambda exprs: dict(zip(cols, df.select(exprs).row(0)))   # noqa: E731
    nulls = row([pl.col(c).null_count() for c in cols])
    zeros = row([(pl.col(c) == 0).sum() for c in cols])
    nuniq = row([pl.col(c).n_unique() for c in cols])
    mean = row([pl.col(c).mean() for c in cols])
    std = row([pl.col(c).std() for c in cols])
    med = row([pl.col(c).median() for c in cols])
    return [dict(foto_mes=m, var=c, n=n, null_pct=nulls[c] / n, zero_pct=(zeros[c] or 0) / n,
                 n_unique=nuniq[c], mean=mean[c], std=std[c], median=med[c]) for c in cols]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parquet_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--psi-threshold", type=float, default=0.25)
    ap.add_argument("--null-jump", type=float, default=0.10)
    ap.add_argument("--zero-jump", type=float, default=0.30)
    ap.add_argument("--max-seconds", type=float, default=140, help="pausa y permite reanudar (calls con límite de tiempo)")
    a = ap.parse_args()
    root, out = Path(a.parquet_dir), Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    months = sorted(int(p.name.split("=")[1]) for p in root.glob(f"{MONTH}=*"))
    first = load_month(root, months[0])
    cols = [c for c, t in first.schema.items() if t.is_numeric() and c not in (ID, MONTH)]
    del first
    print(f"{len(months)} meses ({months[0]}–{months[-1]}), {len(cols)} variables", flush=True)

    # Etapa A (por mes, reanudable): estadísticas, resumen y PSI contra el mes anterior.
    cache = out / "cache"
    cache.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    for i, m in enumerate(months):
        f_st, f_sum, f_psi = cache / f"stats_{m}.parquet", cache / f"summ_{m}.json", cache / f"psi_{m}.parquet"
        if f_st.exists() and f_sum.exists() and (i == 0 or f_psi.exists()):
            continue
        if time.perf_counter() - t0 > a.max_seconds:
            print(f"[pausa] tiempo máximo alcanzado en {m}; volvé a correr el mismo comando para continuar", flush=True)
            return
        df = load_month(root, m)
        n = df.height
        pl.DataFrame(stats_month(df, cols, m)).write_parquet(f_st)
        vc = dict(df[TARGET].value_counts().iter_rows()) if TARGET in df.columns else {}
        ids = set(df[ID].to_list())
        prev_ids = set(load_month(root, months[i - 1]).select(ID)[ID].to_list()) if i else None
        f_sum.write_text(json.dumps(dict(
            foto_mes=m, filas=n, clientes=df[ID].n_unique(),
            altas=len(ids - prev_ids) if prev_ids is not None else None,
            bajas1=vc.get("BAJA+1", 0), bajas2=vc.get("BAJA+2", 0), continua=vc.get("CONTINUA", 0),
            sin_clase=vc.get(None, 0), tasa_baja1=vc.get("BAJA+1", 0) / n, tasa_baja2=vc.get("BAJA+2", 0) / n)))
        if i:
            x = df.select(cols).to_numpy().astype(np.float64)
            px = load_month(root, months[i - 1]).select(cols).to_numpy().astype(np.float64)
            pl.DataFrame([(m, c, psi(px[:, j], x[:, j])) for j, c in enumerate(cols)],
                         schema=[MONTH, "var", "psi"], orient="row").write_parquet(f_psi)
            del x, px
        print(f"  {m}: {n:,} filas ({time.perf_counter() - t0:.0f}s)", flush=True)
        del df

    # Etapa B: consolidar y generar los reportes
    st = pl.concat([pl.read_parquet(cache / f"stats_{m}.parquet") for m in months])
    ms = pl.DataFrame([json.loads((cache / f"summ_{m}.json").read_text()) for m in months])
    psi_df = pl.concat([pl.read_parquet(cache / f"psi_{m}.parquet") for m in months[1:]]).sort("psi", descending=True)
    st.write_parquet(out / "var_month_stats.parquet")
    ms.write_csv(out / "month_summary.csv")
    psi_df.write_csv(out / "psi_prev.csv")

    st = st.with_columns(
        null_med=pl.col("null_pct").median().over("var"),
        zero_med=pl.col("zero_pct").median().over("var"),
        nu_med=pl.col("n_unique").median().over("var"))
    null_j = st.filter(pl.col("null_pct") - pl.col("null_med") > a.null_jump) \
               .select(MONTH, "var", "null_pct", "null_med").sort("null_pct", descending=True)
    zero_j = st.filter((pl.col("zero_pct") - pl.col("zero_med") > a.zero_jump) & (pl.col("null_pct") < 0.9)) \
               .select(MONTH, "var", "zero_pct", "zero_med").sort("zero_pct", descending=True)
    broken = st.filter((pl.col("n_unique") <= 1) & (pl.col("nu_med") > 2) & (pl.col("null_pct") < 0.99)) \
               .select(MONTH, "var", "n_unique", "nu_med", "null_pct")
    late = st.filter(pl.col("null_pct") < 0.99).group_by("var").agg(primer_mes=pl.col(MONTH).min()) \
             .filter(pl.col("primer_mes") > months[0]).sort("primer_mes")
    allnull = st.group_by("var").agg(null_min=pl.col("null_pct").min()).filter(pl.col("null_min") >= 0.99)
    const = st.group_by("var").agg(nu_max=pl.col("n_unique").max()).filter(pl.col("nu_max") <= 1)
    for name, d in (("null_jumps", null_j), ("zero_jumps", zero_j), ("broken_vars", broken),
                    ("late_start_vars", late), ("constant_vars", const)):
        d.write_csv(out / f"{name}.csv")

    drift = psi_df.filter(pl.col("psi") > a.psi_threshold)
    drift_by_var = drift.group_by("var").agg(meses=pl.len(), psi_max=pl.col("psi").max()) \
                        .sort("meses", descending=True)
    lines = [f"# Perfil de calidad: {root}", "",
             f"- Meses: {len(months)} ({months[0]}–{months[-1]}) · variables numéricas: {len(cols)} · filas: {ms['filas'].sum():,}", "",
             "## Filas, altas y bajas por mes", "", ms.select("foto_mes", "filas", "altas", "bajas1", "bajas2", "sin_clase",
                                                           pl.col("tasa_baja2").mul(100).round(3).alias("baja2_%")).to_pandas().to_markdown(index=False)
             if _has_tabulate() else str(ms), "",
             f"## Variables vacías en algunos meses y que se incorporan después ({late.height})", "",
             ", ".join(f"{r[0]} ({r[1]})" for r in late.iter_rows()) or "ninguna", "",
             f"## Variables 100 % vacías en todo el período ({allnull.height})", "", ", ".join(allnull['var'].to_list()) or "ninguna", "",
             f"## Variables constantes ({const.height})", "", ", ".join(const['var'].to_list()) or "ninguna", "",
             f"## Variables rotas: un único valor en un mes ({broken.height} variable-mes)", "",
             "\n".join(f"- {r[0]}: {r[1]}" for r in broken.iter_rows()) or "ninguna", "",
             f"## Saltos de ceros (> {a.zero_jump:.0%} sobre su mediana): {zero_j.height}", "",
             "\n".join(f"- {r[0]} {r[1]}: {r[2]:.0%} ceros (típico {r[3]:.0%})" for r in zero_j.head(25).iter_rows()) or "ninguno", "",
             f"## Saltos de nulos (> {a.null_jump:.0%} sobre su mediana): {null_j.height}", "",
             "\n".join(f"- {r[0]} {r[1]}: {r[2]:.0%} nulos (típico {r[3]:.0%})" for r in null_j.head(25).iter_rows()) or "ninguno", "",
             f"## Drift: PSI contra el mes anterior > {a.psi_threshold} ({drift.height} variable-mes, {drift_by_var.height} variables)", "",
             "Variables con más meses de drift:", "",
             "\n".join(f"- {r[0]}: {r[1]} meses (PSI máx {r[2]:.2f})" for r in drift_by_var.head(20).iter_rows()) or "ninguna", "",
             "Meses con más variables en drift:", "",
             "\n".join(f"- {r[0]}: {r[1]} variables" for r in
                       drift.group_by(MONTH).agg(pl.len()).sort("len", descending=True).head(10).iter_rows()) or "ninguno", ""]
    (out / "quality_summary.md").write_text("\n".join(lines))
    print(f"listo → {out}")


def _has_tabulate() -> bool:
    try:
        import pandas, tabulate  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    main()
