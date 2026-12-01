"""Compara todas las variables crudas mes a mes y marca problemas de rango, unidades, sobrerrepresentación y nulos.
Uso: python scripts/calidad_variables.py ../prod2/state/data ../exp19
Salidas: calidad_estadisticas.csv (variable x mes), calidad_alertas.csv (una fila por alerta), calidad_variables.md.

Referencia de cada mes = mediana de los 3 meses anteriores (los primeros 3 meses se comparan con los 3 siguientes).
Alertas (umbrales fijados de antemano):
- NULOS: % de nulos sube o baja >= 10 puntos contra la referencia (o la variable aparece/desaparece entera).
- CERO: % de ceros cambia >= 15 puntos (incluye "todo en cero" = rotura).
- CONSTANTE: un solo valor en el mes cuando la referencia tenía variación.
- SOBRE_REP: el valor más frecuente distinto de cero pesa >= 10 % de los no nulos y >= 3 veces su peso en la referencia
  (valores por defecto, imputaciones, topes).
- UNIDADES: la mediana de los valores distintos de cero cambia por un factor cercano a una potencia de 10 (x10, x100,
  x1000 o su inversa, ±30 %): típico de cambio de unidad o de escala.
- RANGO: p1 o p99 de los no nulos se mueve más de 3 veces (o cambia de signo) contra la referencia, sin ser unidades.
- SIGNO: % de valores negativos cambia >= 10 puntos.
Los montos crecen ~3-4 % por mes por inflación: los umbrales están muy por encima de eso."""
import sys
from pathlib import Path
import numpy as np
import polars as pl

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
ID = "numero_de_cliente"
rows = []
for f in sorted(D.glob("foto_mes=*")):
    m = int(f.name.split("=")[1])
    d = pl.read_parquet(f / "*.parquet")
    cols = [c for c in d.columns if c not in (ID, "foto_mes", "clase_ternaria")]
    n = d.height
    for c in cols:
        s = d[c].cast(pl.Float64)
        nn = s.drop_nulls()
        nz = nn.filter(nn != 0)
        r = dict(foto_mes=m, var=c, n=n, nulos=s.null_count() / n, ceros=(nn == 0).sum() / n, negativos=(nn < 0).sum() / max(len(nn), 1),
                 unicos=nn.n_unique(), p1=nn.quantile(0.01) if len(nn) else None, p50=nn.quantile(0.5) if len(nn) else None,
                 p99=nn.quantile(0.99) if len(nn) else None, minimo=nn.min(), maximo=nn.max(),
                 mediana_nz=nz.abs().median() if len(nz) else None, moda_nz=None, moda_nz_pct=0.0)
        if len(nz):
            vc = nz.value_counts(sort=True).row(0)
            r["moda_nz"], r["moda_nz_pct"] = vc[0], vc[1] / len(nn)
        rows.append(r)
    print(m, len(cols), flush=True)
S = pl.DataFrame(rows, infer_schema_length=None).sort("var", "foto_mes")
S.write_csv(OUT / "calidad_estadisticas.csv")

meses = sorted(S["foto_mes"].unique().to_list())


def ref_months(m):
    i = meses.index(m)
    return meses[max(0, i - 3):i] if i >= 3 else meses[i + 1:i + 4]


def pot10(x):
    if x is None or not np.isfinite(x) or x <= 0:
        return None
    for k in (10, 100, 1000, 10000):
        for t in (k, 1 / k):
            if abs(x / t - 1) <= 0.3:
                return f"x{k}" if t > 1 else f"/{k}"
    return None


al = []
for c in S["var"].unique().to_list():
    sv = S.filter(pl.col("var") == c)
    by = {r["foto_mes"]: r for r in sv.iter_rows(named=True)}
    for m in meses:
        if m not in by:
            continue
        r, ref = by[m], [by[x] for x in ref_months(m) if x in by]
        if not ref:
            continue
        med = lambda k: float(np.nanmedian([x[k] if x[k] is not None else np.nan for x in ref]))
        add = lambda tipo, det: al.append(dict(foto_mes=m, var=c, tipo=tipo, detalle=det))
        if abs(r["nulos"] - med("nulos")) >= 0.10:
            add("NULOS", f"{med('nulos'):.0%} → {r['nulos']:.0%}")
        if abs(r["ceros"] - med("ceros")) >= 0.15:
            add("CERO", f"{med('ceros'):.0%} → {r['ceros']:.0%}")
        if r["unicos"] <= 1 and med("unicos") > 1 and r["nulos"] < 1:
            add("CONSTANTE", f"un solo valor ({r['p50']})")
        mp = med("moda_nz_pct")
        if r["moda_nz_pct"] >= 0.10 and r["moda_nz_pct"] >= 3 * max(mp, 1e-9):
            add("SOBRE_REP", f"valor {r['moda_nz']:g}: {mp:.1%} → {r['moda_nz_pct']:.1%} de los no nulos")
        if abs(r["negativos"] - med("negativos")) >= 0.10:
            add("SIGNO", f"negativos {med('negativos'):.0%} → {r['negativos']:.0%}")
        mz, mzr = r["mediana_nz"], med("mediana_nz")
        u = pot10(mz / mzr) if mz and np.isfinite(mzr) and mzr > 0 else None
        if u and r["unicos"] > 20:
            add("UNIDADES", f"mediana ≠0 {mzr:,.4g} → {mz:,.4g} ({u})")
        elif r["unicos"] > 20 and r["nulos"] < 0.99:
            for q in ("p1", "p99"):
                a, b = med(q), r[q]
                if b is None or not np.isfinite(a) or a == 0:
                    continue
                if np.sign(a) != np.sign(b) and b != 0:
                    add("RANGO", f"{q} cambia de signo: {a:,.4g} → {b:,.4g}")
                elif b != 0 and (abs(b / a) > 3 or abs(b / a) < 1 / 3):
                    add("RANGO", f"{q} {a:,.4g} → {b:,.4g} (x{b / a:.2g})")
A = pl.DataFrame(al).sort("foto_mes", "var") if al else pl.DataFrame()
A.write_csv(OUT / "calidad_alertas.csv")

# resumen markdown
L = ["# Calidad de variables mes a mes (datos crudos, 201901-202006)", "",
     "Referencia de cada mes: mediana de los 3 meses anteriores. Umbrales en scripts/calidad_variables.py.", "",
     "## Alertas por mes y tipo", "", "| mes | " + " | ".join(sorted(A["tipo"].unique())) + " | total |", "|---|" + "---|" * (A["tipo"].n_unique() + 1)]
P = A.group_by("foto_mes", "tipo").len().pivot(on="tipo", index="foto_mes", values="len").fill_null(0).sort("foto_mes")
tipos = sorted(A["tipo"].unique())
for r in P.iter_rows(named=True):
    L.append(f"| {r['foto_mes']} | " + " | ".join(str(r.get(t, 0)) for t in tipos) + f" | {sum(r.get(t, 0) for t in tipos)} |")
V = A.group_by("var").agg(pl.len().alias("alertas"), pl.col("foto_mes").n_unique().alias("meses"),
                          pl.col("tipo").unique().sort().str.join(", ").alias("tipos")).sort("meses", "alertas", descending=True)
L += ["", "## Variables con alertas en más meses", "", "| variable | meses con alerta | alertas | tipos |", "|---|---|---|---|"]
L += [f"| {r['var']} | {r['meses']} | {r['alertas']} | {r['tipos']} |" for r in V.head(40).iter_rows(named=True)]
for t in ("UNIDADES", "SOBRE_REP", "NULOS", "SIGNO", "RANGO"):
    x = A.filter(pl.col("tipo") == t)
    if x.height:
        L += ["", f"## {t} ({x.height})", "", "| mes | variable | detalle |", "|---|---|---|"]
        L += [f"| {r['foto_mes']} | {r['var']} | {r['detalle']} |" for r in x.head(80).iter_rows(named=True)]
(OUT / "calidad_variables.md").write_text("\n".join(L) + "\n")
print(A.group_by("tipo").len())
