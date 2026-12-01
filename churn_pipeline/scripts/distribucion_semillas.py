"""Distribución de ganancias por semilla. Uso: python scripts/distribucion_semillas.py ../exp_dist A,B,C ../prod2/state/frames [REF]
Cada semilla es un modelo entrenado con esa semilla (ensamble de sus miembros); se mide:
- meseta (K entre 2,5 y 4,5 % de la cartera) y ganancia con K = 3,5 %, por semilla y fold (de fold_*.seeds.json);
- total por semilla = suma de los folds de 2019 y de 2020 con la misma semilla (pareado entre modelos: misma lista de semillas);
- semillerío = el modelo que se entrega (promedio de rankings de todas las semillas), del fold_*.parquet.
Comparación contra REF (DIVF por defecto): diferencia de medias con IC 90 % (bootstrap pareado por semilla) y
probabilidad de que una semilla del modelo supere a la misma semilla de REF."""
import json, sys
from pathlib import Path
import numpy as np, polars as pl
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # noqa: E402

E, MODS, FR = Path(sys.argv[1]), sys.argv[2].split(","), Path(sys.argv[3])
REF = sys.argv[4] if len(sys.argv) > 4 else "DIVF"
G, C = 1_072_500, 27_500
rows, semi = [], []
for mo in MODS:
    for sj in sorted((E / mo).glob("fold_*.seeds.json")):
        T = int(sj.name.split("_")[1].split(".")[0])
        j = json.loads(sj.read_text())
        for i, (sd, me) in enumerate(zip(j["seeds"], j["meseta_por_semilla"])):
            k = j.get("k35_por_semilla", [None] * len(j["seeds"]))
            rows.append(dict(modelo=mo, fold=T, anio=T // 100 if T < 201911 else 2020, semilla=sd, meseta=me, k35=k[i] if i < len(k) else None))
        d = pl.read_parquet(E / mo / f"fold_{T}.parquet").drop("y").join(
            pl.read_parquet(FR / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]), on="numero_de_cliente")
        y = (d["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
        s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
        cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
        semi.append(dict(modelo=mo, fold=T, meseta=meseta_value(cv), k35=float(cv[round(0.035 * len(y)) - 1] / 1e6)))
S, M = pl.DataFrame(rows), pl.DataFrame(semi)
S.write_csv(E / "ganancia_por_semilla.csv"); M.write_csv(E / "ganancia_semillerio.csv")
per = lambda x, q: float(np.percentile(x, q))
L = [f"# Distribución de ganancias por semilla ({S['semilla'].n_unique()} semillas)", ""]
for tramo, cond in (("2019 (201907-201910)", pl.col("fold") <= 201910), ("2020 (201911-202004)", pl.col("fold") >= 201911)):
    x = S.filter(cond)
    nf = x["fold"].n_unique()
    if not nf:
        continue
    tot = x.group_by("modelo", "semilla").agg(pl.col("meseta").sum(), pl.col("k35").sum(), pl.len().alias("nf")).filter(pl.col("nf") == nf)
    ref = tot.filter(pl.col("modelo") == REF).select("semilla", pl.col("meseta").alias("r"))
    L += [f"## {tramo}: total de {nf} folds por semilla (meseta, M$)", "",
          "| modelo | media | desvío | p10 | p50 | p90 | mín | máx | semillerío | Δ vs " + REF + " (IC 90 %) | P(semilla > " + REF + ") |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for mo in MODS:
        t = tot.filter(pl.col("modelo") == mo)
        if not t.height:
            continue
        v = t["meseta"].to_numpy()
        sm = M.filter((pl.col("modelo") == mo) & cond)["meseta"].sum()
        pr = t.join(ref, on="semilla")
        if mo != REF and pr.height:
            dlt = (pr["meseta"] - pr["r"]).to_numpy()
            rng = np.random.default_rng(0)
            bs = [rng.choice(dlt, len(dlt)).mean() for _ in range(2000)]
            comp = f"{dlt.mean():+.1f} ({per(bs, 5):+.1f} a {per(bs, 95):+.1f}) | {(dlt > 0).mean():.0%}"
        else:
            comp = "— | —"
        L.append(f"| {mo} | {v.mean():.1f} | {v.std(ddof=1):.1f} | {per(v, 10):.1f} | {per(v, 50):.1f} | {per(v, 90):.1f} | "
                 f"{v.min():.1f} | {v.max():.1f} | {sm:.1f} | {comp} |")
    L.append("")
L += ["## Por fold: media ± desvío entre semillas (meseta, M$)", "", "| fold | " + " | ".join(MODS) + " |", "|---|" + "---|" * len(MODS)]
for T in sorted(S["fold"].unique()):
    c = []
    for mo in MODS:
        v = S.filter((pl.col("modelo") == mo) & (pl.col("fold") == T))["meseta"].to_numpy()
        c.append(f"{v.mean():.1f} ± {v.std(ddof=1):.1f}" if len(v) > 1 else "—")
    L.append(f"| {T} | " + " | ".join(c) + " |")
L += ["", "Semillerío = ganancia del modelo que promedia todas las semillas (lo que se entrega); suele superar a la media de",
      "las semillas individuales. El desvío entre semillas mide la estabilidad de un modelo de una sola semilla."]
print("\n".join(L))
