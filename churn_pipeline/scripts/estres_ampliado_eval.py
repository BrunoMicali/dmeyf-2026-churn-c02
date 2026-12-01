"""Evalúa el estrés ampliado (exp_estres): ganancia con K 3,5 % y meseta por mes y escenario para NA, ARR, REL y
ARR+REL (promedio de rankings); diferencias contra REL con IC 90 % (bootstrap sobre los meses) y meses ganados.
Uso: python scripts/estres_ampliado_eval.py ../exp_estres ../prod2/state/frames"""
import sys
from pathlib import Path
import numpy as np, polars as pl
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # noqa: E402
E, FR = Path(sys.argv[1]), Path(sys.argv[2])
G, C = 1_072_500, 27_500


def rank(v, T):
    f = E / v / f"fold_{T}.parquet"
    if not f.exists():
        return None
    d = pl.read_parquet(f).sort("numero_de_cliente")
    s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
    return d.select("numero_de_cliente").with_columns(pl.Series("s", pl.Series(s).rank().to_numpy() / len(s)))


def gan(df, T):
    y = df.join(pl.read_parquet(FR / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]), on="numero_de_cliente", how="left")
    yy = (y["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
    cv = np.cumsum(np.where(yy[np.argsort(-y["s"].to_numpy(), kind="stable")], G, -C))
    return float(cv[round(0.035 * len(yy)) - 1] / 1e6), meseta_value(cv)


rows = []
for T in sorted({int(p.name.split("_")[1].split(".")[0]) for p in E.glob("CONG_*/fold_*.parquet")}):
    sano = rank(f"CONG_{T}", T)
    for sc in ("azar15", "azar30", "imp15", "imp30", "jun20"):
        r = {k: rank(f"{k}_{sc}_{T}", T) for k in ("NA", "ARR", "REL")}
        if any(x is None for x in r.values()):
            continue
        comb = r["ARR"].join(r["REL"], on="numero_de_cliente", suffix="_r").select("numero_de_cliente", ((pl.col("s") + pl.col("s_r")) / 2).alias("s"))
        for k, df in {"SANO": sano, **r, "ARR+REL": comb}.items():
            k35, mes = gan(df, T)
            rows.append(dict(T=T, esc=sc, modo=k, k35=k35, meseta=mes))
D = pl.DataFrame(rows)
D.write_csv(E / "estres_ampliado.csv")
P = D.pivot(on="modo", index=["esc", "T"], values="k35").sort("esc", "T")
L = ["# Estrés ampliado: rotas vacías vs mes anterior vs respaldo (K 3,5 %, M$)", "",
     "divf congelado (20 semillas), respaldo reentrenado sin las rotas (20 semillas), folds 2019.", ""]
for sc in ("azar15", "azar30", "imp15", "imp30", "jun20"):
    x = P.filter(pl.col("esc") == sc)
    if not x.height:
        continue
    L += [f"## {sc}", "", "| mes | sano | NA | ARR | REL | ARR+REL |", "|---|---|---|---|---|---|"]
    L += [f"| {r['T']} | {r['SANO']:.1f} | {r['NA']:.1f} | {r['ARR']:.1f} | {r['REL']:.1f} | {r['ARR+REL']:.1f} |" for r in x.iter_rows(named=True)]
    L += ["", "| contra REL | Δ medio | IC 90 % (bootstrap por mes) | meses ganados |", "|---|---|---|---|"]
    rng = np.random.default_rng(0)
    for k in ("NA", "ARR", "ARR+REL"):
        d = (x[k] - x["REL"]).to_numpy()
        bs = [rng.choice(d, len(d)).mean() for _ in range(4000)]
        L.append(f"| {k} | {d.mean():+.1f} | {np.percentile(bs, 5):+.1f} a {np.percentile(bs, 95):+.1f} | {(d > 0).sum()}/{len(d)} |")
    L.append("")
print("\n".join(L))
