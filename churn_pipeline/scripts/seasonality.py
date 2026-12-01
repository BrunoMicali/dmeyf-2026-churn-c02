"""Ciclos estacionales de 2, 3, 4 y 6 meses en la base (memoria acotada).

    python scripts/seasonality.py data/parquet quality_out seasonality_out

Usa lo que dejó scripts/profile_months.py (month_summary.csv, var_month_stats.parquet,
broken_vars.csv) y lee del Parquet sólo (mes, antigüedad, clase). Tres análisis:
  A. Series agregadas por MES DE SALIDA: tasa de salidas (clientes que estaban en m-1 y no en m),
     tasa de altas y tasa de BAJA+2 por mes de la etiqueta.
  B. Variables: % de ceros y media de cada variable por mes.
  C. Ciclos por antigüedad: tasa de BAJA+2 según (antigüedad en meses mod p).
Método de A y B: se quita la tendencia con una mediana móvil de 7 meses; para cada período p se
agrupan los meses del calendario por fase ((mes-1) mod p) y se hace un ANOVA de un factor (R² y p-valor
de F). Es exploratorio: con 2-3 años de datos y autocorrelación los p-valores son optimistas. En B se
corrige por múltiples pruebas (Benjamini-Hochberg). Los meses con variables rotas se excluyen.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import polars as pl
from scipy import stats

PERIODS = (2, 3, 4, 6)
WINDOWS = {
    "todo": lambda m: True,
    "sin_pandemia": lambda m: not (202003 <= m <= 202009),
    "pre (<=202002)": lambda m: m <= 202002,
    "post (>=202010)": lambda m: m >= 202010,
}


def add_months(m: int, k: int) -> int:
    t = (m // 100) * 12 + (m % 100 - 1) + k
    return (t // 12) * 100 + t % 12 + 1


def rolling_median(x: np.ndarray, w: int = 7) -> np.ndarray:
    n, med = len(x), np.full(len(x), np.nan)
    for i in range(n):
        seg = x[max(0, i - w // 2): min(n, i + w // 2 + 1)]
        seg = seg[~np.isnan(seg)]
        if len(seg) >= 4:
            med[i] = np.median(seg)
    return med


def phase_months(k: int, p: int) -> str:
    names = "ene feb mar abr may jun jul ago sep oct nov dic".split()
    return "/".join(names[j] for j in range(k, 12, p))


def phase_test(z: np.ndarray, months: list[int], p: int):
    ok = ~np.isnan(z)
    zz, ph = z[ok], np.array([(m % 100 - 1) % p for m in months])[ok]
    n = len(zz)
    if n <= p + 2 or any((ph == k).sum() < 2 for k in range(p)):
        return None
    mu = zz.mean()
    ssb = sum((ph == k).sum() * (zz[ph == k].mean() - mu) ** 2 for k in range(p))
    sst = ((zz - mu) ** 2).sum()
    if sst <= 0 or ssb >= sst:
        return None
    F = (ssb / (p - 1)) / ((sst - ssb) / (n - p))
    means = [zz[ph == k].mean() for k in range(p)]
    return dict(n=n, r2=ssb / sst, F=F, p=float(stats.f.sf(F, p - 1, n - p)),
                peak=phase_months(int(np.argmax(means)), p), low=phase_months(int(np.argmin(means)), p),
                amplitude=max(means) - min(means))


def acf(z: np.ndarray, lag: int) -> float:
    a, b = z[:-lag], z[lag:]
    ok = ~np.isnan(a) & ~np.isnan(b)
    if ok.sum() < 6:
        return float("nan")
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def bh(p: np.ndarray) -> np.ndarray:
    n, order = len(p), np.argsort(p)
    q = np.empty(n)
    q[order] = np.minimum.accumulate((p[order] * n / (np.arange(n) + 1))[::-1])[::-1]
    return np.minimum(q, 1)


def aggregate_series(summary: pl.DataFrame) -> dict[str, tuple[list[int], np.ndarray]]:
    s = {r["foto_mes"]: r for r in summary.iter_rows(named=True)}
    months = sorted(s)
    out = {"tasa de salidas (clientes que se van en el mes)": ([], []), "tasa de altas": ([], []),
           "tasa de BAJA+2 (mes de la etiqueta)": ([], [])}
    for m in months:
        prev = s.get(add_months(m, -1))
        if prev and prev["bajas1"] is not None and (prev["bajas1"] + prev["bajas2"] + prev["continua"]) > 0:
            k = "tasa de salidas (clientes que se van en el mes)"
            out[k][0].append(m); out[k][1].append(prev["bajas1"] / prev["filas"])
        if prev and s[m]["altas"] is not None:
            out["tasa de altas"][0].append(m); out["tasa de altas"][1].append(s[m]["altas"] / prev["filas"])
        if m <= 202106:
            out["tasa de BAJA+2 (mes de la etiqueta)"][0].append(m)
            out["tasa de BAJA+2 (mes de la etiqueta)"][1].append(s[m]["bajas2"] / s[m]["filas"])
    return {k: (ms, np.array(v, dtype=float)) for k, (ms, v) in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parquet_dir")
    ap.add_argument("quality_dir")
    ap.add_argument("out_dir")
    a = ap.parse_args()
    q, out = Path(a.quality_dir), Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md = ["# Ciclos estacionales de 2, 3, 4 y 6 meses", "",
          "Fase = meses del calendario con el mismo resto: p=2 (ene/mar/may/jul/sep/nov vs resto), p=3 (trimestres), "
          "p=4 (cuatrimestres), p=6 (semestres). `R²` = parte de la variación (sin tendencia) explicada por la fase. "
          "Exploratorio: pocos años y autocorrelación → p-valores optimistas.", ""]

    # ---------------- A. series agregadas ---------------------------------- #
    summary = pl.read_csv(q / "month_summary.csv")
    rows, acf_rows = [], []
    for i, (name, (months, x)) in enumerate(aggregate_series(summary).items()):
        pl.DataFrame({"foto_mes": months, "valor": x}).write_csv(out / f"serie_{i}.csv")
        for wname, keep in WINDOWS.items():
            xm = np.array([v if keep(m) else np.nan for m, v in zip(months, x)])
            if np.sum(~np.isnan(xm)) < 8:
                continue
            med = rolling_median(xm)
            rel = xm / med - 1
            for p in PERIODS:
                r = phase_test(rel, months, p)
                if r:
                    rows.append(dict(serie=name, ventana=wname, periodo=p, **r))
            if wname == "todo":
                for lag in range(1, 13):
                    acf_rows.append(dict(serie=name, lag=lag, acf=acf(rel, lag), cota95=1.96 / np.sqrt(np.sum(~np.isnan(rel)))))
    agg = pl.DataFrame(rows)
    agg.write_csv(out / "agregado_fases.csv")
    pl.DataFrame(acf_rows).write_csv(out / "agregado_acf.csv")
    md += ["## A. Series agregadas", ""]
    for name in agg["serie"].unique(maintain_order=True):
        md += [f"### {name}", "", "| ventana | p | n | R² | p-valor | fase alta | fase baja | amplitud |", "|---|---|---|---|---|---|---|---|"]
        for r in agg.filter(pl.col("serie") == name).iter_rows(named=True):
            star = " **" if r["p"] < 0.05 / len(PERIODS) else ""
            md.append(f"| {r['ventana']} | {r['periodo']} | {r['n']} | {r['r2']:.2f} | {r['p']:.3f}{star} | {r['peak']} | {r['low']} | {r['amplitude']:.1%} |")
        ac = [r for r in acf_rows if r["serie"] == name and r["lag"] in (2, 3, 4, 6, 12)]
        md += ["", "Autocorrelación (sin tendencia): " + ", ".join(f"lag {r['lag']}: {r['acf']:+.2f}" for r in ac)
               + f" (cota 95 % ≈ ±{ac[0]['cota95']:.2f})", ""]
    md += ["`**` = p < 0,0125 (Bonferroni sobre los 4 períodos). Ojo: un ciclo de 3 meses también aparece como ciclo de 6 "
           "(y uno de 2, como 4 y 6) porque los períodos son múltiplos; el período verdadero suele ser el más chico con R² parecido.", ""]

    # ---------------- B. variables ----------------------------------------- #
    st = pl.read_parquet(q / "var_month_stats.parquet")
    broken = {(m, v) for m, v in pl.read_csv(q / "broken_vars.csv").select("foto_mes", "var").iter_rows()}
    months = sorted(st["foto_mes"].unique().to_list())
    keep = WINDOWS["sin_pandemia"]
    res = []
    for var, g in st.group_by("var"):
        var = var[0]
        g = g.sort("foto_mes")
        null_pct = g["null_pct"].to_numpy()
        for stat in ("zero_pct", "mean"):
            x = g[stat].to_numpy().astype(float)
            x[null_pct > 0.5] = np.nan
            for i, m in enumerate(months):
                if (m, var) in broken or not keep(m):
                    x[i] = np.nan
            med = rolling_median(x)
            d = x - med
            s = np.nanstd(d) if np.sum(~np.isnan(d)) > 6 else 0
            if not s:
                continue
            z = d / s
            for p in PERIODS:
                r = phase_test(z, months, p)
                if r:
                    res.append(dict(var=var, stat=stat, periodo=p, **r))
    var_df = pl.DataFrame(res)
    var_df = var_df.with_columns(q=pl.Series(bh(var_df["p"].to_numpy()))).sort("r2", descending=True)
    var_df.write_csv(out / "variables_fases.csv")
    hits = var_df.filter((pl.col("q") < 0.05) & (pl.col("r2") > 0.4))
    md += ["## B. Variables con ciclo (excluye 202003–202009 y meses rotos)", "",
           f"Pruebas: {var_df.height:,}. Con q < 0,05 y R² > 0,4: **{hits.height}**.", ""]
    for p in PERIODS:
        h = hits.filter(pl.col("periodo") == p)
        md += [f"### Período {p} ({h.height} variable-estadístico)", ""]
        for r in h.head(12).iter_rows(named=True):
            md.append(f"- {r['var']} ({r['stat']}): R² {r['r2']:.2f}, q {r['q']:.3f}, alta en {r['peak']}")
        md.append("")

    # ---------------- C. ciclos por antigüedad ------------------------------ #
    lf = pl.scan_parquet(str(Path(a.parquet_dir) / "**" / "*.parquet"), hive_partitioning=True)
    df = (lf.filter(pl.col("foto_mes") <= 202106)
            .select("foto_mes", pl.col("cliente_antiguedad").cast(pl.Int32).alias("ant"),
                    (pl.col("clase_ternaria") == "BAJA+2").cast(pl.Int8).alias("y")).drop_nulls("ant").collect())
    tenure_rows = []
    md += ["## C. Ciclos según la antigüedad del cliente (meses mod p)", "",
           "Tasa de BAJA+2 por (antigüedad mod p). `razón` = tasa más alta / más baja. Ventanas: etiquetas hasta 201912 (pre), desde 202010 (post).", "",
           "| ventana | p | clientes-mes | tasa media | razón máx/mín | fase alta | p-valor χ² |", "|---|---|---|---|---|---|---|"]
    for wname, cond in (("todo", pl.lit(True)), ("pre", pl.col("foto_mes") <= 201912), ("post", pl.col("foto_mes") >= 202010)):
        d = df.filter(cond)
        if d.height == 0:
            continue
        for p in (2, 3, 4, 6, 12):
            g = d.group_by((pl.col("ant") % p).alias("fase")).agg(n=pl.len(), k=pl.col("y").sum()).sort("fase")
            n, k = g["n"].to_numpy(), g["k"].to_numpy()
            if len(n) < p or (k == 0).any():
                continue
            chi = stats.chi2_contingency(np.vstack([k, n - k]))
            rate = k / n
            tenure_rows.append(dict(ventana=wname, periodo=p, ratio=rate.max() / rate.min(), chi2_p=chi.pvalue, fase_alta=int(np.argmax(rate))))
            md.append(f"| {wname} | {p} | {n.sum():,} | {k.sum() / n.sum():.3%} | {rate.max() / rate.min():.2f} | {int(g['fase'][int(np.argmax(rate))])} | {chi.pvalue:.2g} |")
    pl.DataFrame(tenure_rows).write_csv(out / "antiguedad_fases.csv")
    hz = df.group_by("ant").agg(n=pl.len(), tasa=pl.col("y").mean()).filter((pl.col("n") >= 3000) & (pl.col("ant") <= 72)).sort("ant")
    hz.write_csv(out / "antiguedad_tasa.csv")
    md += ["", "Tasa de BAJA+2 por antigüedad (meses), con al menos 3.000 clientes-mes:", "",
           ", ".join(f"{r['ant']}: {r['tasa']:.2%}" for r in hz.iter_rows(named=True)), ""]

    (out / "estacionalidad_resumen.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
