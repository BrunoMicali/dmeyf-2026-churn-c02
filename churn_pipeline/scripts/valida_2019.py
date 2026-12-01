"""Comparación de modelos candidatos SÓLO con datos de 2019 (folds 201907-201910, etiquetas por presencia).

Uso: python scripts/valida_2019.py config/prod_validacion.yaml [--meseta 6000,10000]
Lee state/scores/<modelo>/fold_<mes>.parquet (puntajes fuera de muestra del calentamiento) y las etiquetas
recalculadas en state/frames. Escribe state/validacion_2019.md.
"""
import argparse
import json
import sys
from itertools import product
from pathlib import Path

import numpy as np
import polars as pl
import yaml
from scipy.stats import ttest_rel

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--meseta", default="6000,10000")
ap.add_argument("--folds", default="201907,201908,201909,201910")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
st = Path(cfg["root"]) / "state"
b = cfg["business"]
G, C, beta = b["gain"], b["cost"], cfg["train"]["undersample"]
lo, hi = (int(x) for x in a.meseta.split(","))
folds = [int(x) for x in a.folds.split(",")]
models = list(cfg["models"])

R = {}
for name in models:
    for T in folds:
        f = st / "scores" / name / f"fold_{T}.parquet"
        if not f.exists():
            continue
        df = pl.read_parquet(f).drop("y").join(pl.read_parquet(st / "frames" / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]),
                                                on="numero_de_cliente", how="left")
        y = (df["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
        cols = [c for c in df.columns if c.startswith("r_")]
        s = np.mean([df[c].to_numpy() for c in cols], axis=0)
        cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
        p = df["p_base"].to_numpy()
        k0 = int((p / (p + (1 - p) / beta) > b["prob_threshold"]).sum())
        r = pl.Series(s).rank().to_numpy()
        n1 = y.sum()
        sj = st / "scores" / name / f"fold_{T}.seeds.json"
        se = None
        if sj.exists():
            ps = np.array(json.loads(sj.read_text())["meseta_por_semilla"])
            se = float(ps.std(ddof=1) / np.sqrt(len(ps))) if len(ps) > 1 else None
        R[(name, T)] = dict(meseta=cv[lo - 1:hi].mean() / 1e6, opt=cv.max() / 1e6, kopt=int(cv.argmax() + 1), k0=k0,
                            cv=cv, n=len(y), pos=int(n1), auc=(r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)), se=se)

lines = ["# Validación con datos de 2019 únicamente", "",
         f"Folds {folds[0]}–{folds[-1]} (entrenamiento con los 3 meses previos con BAJA+2 conocida; etiquetas recalculadas "
         f"por presencia con datos hasta 201912). Métrica: ganancia media con K en {lo:,}–{hi:,} (millones).", "",
         "| modelo | " + " | ".join(str(T) for T in folds) + " | media | AUC media | ruido semillas |", "|---|" + "---|" * (len(folds) + 3)]
for name in models:
    if not all((name, T) in R for T in folds):
        continue
    v = [R[(name, T)]["meseta"] for T in folds]
    se = [R[(name, T)]["se"] for T in folds if R[(name, T)]["se"] is not None]
    lines.append(f"| {name} | " + " | ".join(f"{x:.1f}" for x in v) + f" | **{np.mean(v):.1f}** | "
                 f"{np.mean([R[(name, T)]['auc'] for T in folds]):.4f} | {np.mean(se):.2f} |" if se else " |")

pairs = [(models[i], models[j]) for i in range(len(models)) for j in range(len(models)) if i < j]
lines += ["", "## Comparaciones pareadas (4 folds)", "",
          "Con 4 folds la permutación exacta tiene sólo 16 combinaciones: el p mínimo posible es 0,125. "
          "Por eso se mira también si la diferencia supera varias veces el ruido de semillas en cada fold.", "",
          "| A | B | Δ media (B−A) | folds que B gana | p_t | p_perm | Δ / ruido |", "|---|---|---|---|---|---|---|"]
for A, B in pairs:
    if not all((x, T) in R for x in (A, B) for T in folds):
        continue
    va = np.array([R[(A, T)]["meseta"] for T in folds])
    vb = np.array([R[(B, T)]["meseta"] for T in folds])
    d = vb - va
    perm = np.mean([abs((d * np.array(sg)).mean()) >= abs(d.mean()) - 1e-12 for sg in product([1, -1], repeat=len(d))])
    noise = np.sqrt(np.mean([(R[(A, T)]["se"] or 0) ** 2 + (R[(B, T)]["se"] or 0) ** 2 for T in folds]))
    lines.append(f"| {A} | {B} | {d.mean():+.2f} | {int((d > 0).sum())}/{len(d)} | {ttest_rel(vb, va).pvalue:.3f} | {perm:.3f} | "
                 f"{d.mean() / noise:.1f} |" if noise else "")

lines += ["", "## Regla de K (K = 1,5·K0) contra el óptimo", "",
          "| modelo | mes | clientes | BAJA+2 | K0 | K regla | gan. regla | K óptimo | gan. óptima | eficiencia |", "|---|---|---|---|---|---|---|---|---|---|"]
for name in models:
    for T in folds:
        if (name, T) not in R:
            continue
        x = R[(name, T)]
        for mult in (1.5,):
            k = int(min(max(round(mult * x["k0"]), b["k_range"][0]), b["k_range"][1]))
            g = x["cv"][k - 1] / 1e6
            lines.append(f"| {name} | {T} | {x['n']:,} | {x['pos']} | {x['k0']:,} | {k:,} | {g:.1f} | {x['kopt']:,} | {x['opt']:.1f} | {g / x['opt']:.0%} |")
# K como fracción de la cartera
lines += ["", "## K óptimo como fracción de los clientes", ""]
for name in models:
    fr = [R[(name, T)]["kopt"] / R[(name, T)]["n"] for T in folds if (name, T) in R]
    if fr:
        lines.append(f"- {name}: {', '.join(f'{x:.2%}' for x in fr)} (media {np.mean(fr):.2%})")
txt = "\n".join(lines)
(st / "validacion_2019.md").write_text(txt, encoding="utf-8")
print(txt)
