"""Combinaciones que se calculan con puntajes ya corridos (sin reentrenar), folds 2019, contra DIVF.
1) Descomposición con el miembro timing: P(B2) = P(B12) · P(B2 | baja) (variante TIMING), y mezclas
   a·rank(base) + b·rank(baja12) + c·rank(p_baja12 · p_timing).
2) Ensamble de políticas de actualización: promedio de rankings de DIVF (móvil), DIVF_EXP (creciente) y DIVF_FIJO
   (congelado). Uso: python scripts/combinaciones_offline.py ../exp_nube ../prod_val/state/frames"""
import sys
from pathlib import Path
import numpy as np, polars as pl
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # noqa: E402
E, FR = Path(sys.argv[1]), Path(sys.argv[2])
G, C, FOLDS = 1_072_500, 27_500, (201907, 201908, 201909, 201910)


def load(v, T):
    f = E / v / f"fold_{T}.parquet"
    return pl.read_parquet(f).sort("numero_de_cliente") if f.exists() else None


def gan(s, y):
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
    return meseta_value(cv), float(cv[round(0.035 * len(y)) - 1] / 1e6)


rk = lambda x: pl.Series(x).rank().to_numpy() / len(x)
res = {}
for T in FOLDS:
    ref = load("DIVF", T)
    if ref is None:
        continue
    y = ref.select("numero_de_cliente").join(pl.read_parquet(FR / f"{T}.parquet", columns=["numero_de_cliente", "clase_ternaria"]),
                                            on="numero_de_cliente", how="left")
    y = (y["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()
    sref = np.mean([ref[c].to_numpy() for c in ref.columns if c.startswith("r_")], 0)
    cand = {"DIVF": sref}
    t = load("TIMING", T)
    if t is not None and "p_timing" in t.columns:
        rb, r12 = t["r_base"].to_numpy(), t["r_baja12"].to_numpy()
        dec = rk(t["p_baja12"].to_numpy() * t["p_timing"].to_numpy())
        for a, b, c in ((1, 1, 0), (0.45, 0.45, 0.10), (0.4, 0.4, 0.2), (0.5, 0.25, 0.25), (0, 0, 1)):
            cand[f"timing {a}/{b}/{c}"] = a * rb + b * r12 + c * dec
    pol = {k: load(k, T) for k in ("DIVF_EXP", "DIVF_FIJO")}
    if all(x is not None for x in pol.values()):
        ra = {k: rk(np.mean([x[c].to_numpy() for c in x.columns if c.startswith("r_")], 0)) for k, x in pol.items()}
        r0 = rk(sref)
        cand["móvil+creciente"] = (r0 + ra["DIVF_EXP"]) / 2
        cand["móvil+congelado"] = (r0 + ra["DIVF_FIJO"]) / 2
        cand["congelado+creciente"] = (ra["DIVF_FIJO"] + ra["DIVF_EXP"]) / 2
        cand["los tres"] = (r0 + ra["DIVF_FIJO"] + ra["DIVF_EXP"]) / 3
    for k, s in cand.items():
        res.setdefault(k, []).append(gan(s, y))
L = ["# Combinaciones fuera de línea (folds 2019, contra DIVF)", "", "| combinación | meses | Δ meseta/mes | Δ K 3,5 %/mes | meses ganados |", "|---|---|---|---|---|"]
base = np.array(res.get("DIVF", []))
for k, v in res.items():
    v = np.array(v)
    if k == "DIVF" or len(v) != len(base):
        continue
    d = v - base
    L.append(f"| {k} | {len(v)} | {d[:, 0].mean():+.2f} | {d[:, 1].mean():+.2f} | {(d[:, 0] > 0).sum()}/{len(v)} |")
L += ["", "Elegido de antemano: se adopta sólo con Δ meseta >= 1,5 M/mes y >= 3/4 meses, y se confirma con 30 semillas."]
print("\n".join(L))
