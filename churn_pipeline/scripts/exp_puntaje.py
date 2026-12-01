"""Compara variantes contra una referencia (H1 por defecto; 4.º argumento) en los folds que cada una puede correr (mismas 10 semillas).
Métricas: meseta (K entre 2,5 y 4,5 % de la cartera), K regla 1,25·K0, óptimo; ruido = desvío entre semillas de la meseta / sqrt(n)."""
import json, sys
from pathlib import Path
import numpy as np, polars as pl
import sys as _sys; _sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # banda relativa 2,5-4,5 % de la cartera

E = Path(sys.argv[1] if len(sys.argv) > 1 else "../exp19")
G, C, BETA = 1_072_500, 27_500, 0.1
FR = Path(sys.argv[3] if len(sys.argv) > 3 else "../prod_val/state/frames")
VARS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["B3", "SL1", "SL13"]
REF = sys.argv[4] if len(sys.argv) > 4 else "H1"   # variante de referencia


def met(v, m):
    d = pl.read_parquet(E / v / f"fold_{m}.parquet")
    fr = FR / f"{m}.parquet"
    if fr.exists():   # etiquetas actuales del frame (los puntajes de producción se guardan antes de conocer la clase)
        d = d.drop("y").join(pl.read_parquet(fr, columns=["numero_de_cliente", "clase_ternaria"]), on="numero_de_cliente", how="left")
        d = d.with_columns((pl.col("clase_ternaria") == "BAJA+2").fill_null(False).alias("y"))
    y = d["y"].to_numpy().astype(bool)
    s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
    p = d["p_base"].to_numpy(); pc = p / (p + (1 - p) / BETA)
    k = int(min(max(round(1.25 * (pc > 0.025).sum()), 4000), 15000))
    sj = E / v / f"fold_{m}.seeds.json"
    ps = json.loads(sj.read_text())["meseta_por_semilla"] if sj.exists() else []
    return dict(meseta=meseta_value(cv), regla=cv[k - 1] / 1e6, optimo=cv.max() / 1e6, ps=ps)


L = ["| variante | folds | Δ meseta | Δ regla 1,25 | Δ óptimo | folds ganados (meseta) | Δ/ruido |", "|---|---|---|---|---|---|---|"]
for v in VARS:
    folds = sorted(int(p.stem.split("_")[1]) for p in (E / v).glob("fold_*.parquet"))
    if not folds:
        continue
    dm, dr, do, se = [], [], [], []
    for m in folds:
        a, b = met(REF, m), met(v, m)
        dm.append(b["meseta"] - a["meseta"]); dr.append(b["regla"] - a["regla"]); do.append(b["optimo"] - a["optimo"])
        if a["ps"] and b["ps"]:
            se.append(np.sqrt(np.var(a["ps"], ddof=1) / len(a["ps"]) + np.var(b["ps"], ddof=1) / len(b["ps"])))
        print(v, m, {k: round(x, 1) for k, x in b.items() if k != "ps"}, REF, {k: round(x, 1) for k, x in a.items() if k != "ps"})
    noise = np.sqrt(np.sum(np.square(se))) / len(se) if se else np.nan
    L.append(f"| {v} | {','.join(map(str, folds))} | {np.mean(dm):+.2f} | {np.mean(dr):+.2f} | {np.mean(do):+.2f} | "
             f"{sum(x > 0 for x in dm)}/{len(dm)} | {np.mean(dm) / noise:.1f} |")
print("\n".join(L))
