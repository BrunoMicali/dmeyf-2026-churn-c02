"""Escalera de experimentos aditivos: compara cada paso contra su padre, fold por fold.

Uso: python scripts/ladder.py config/c02_ladder.yaml

En el YAML, `ladder:` es una lista de pasos {name, parent, desc}; cada `name` es una variante
de `variants:` ya corrida con `python -m churn.backtest run CONFIG --variant NAME`.
Puntaje de un paso = promedio de los rangos r_* que guardó la fold (o `score: [base, baja12]`).
Métrica principal: ganancia media con K en `ladder_meseta` (por defecto 8.000–12.000).
Regla de aceptación: Δ media > 0 y mejora en al menos `min_wins` folds (por defecto 5 de 8).
"""
import sys
from pathlib import Path

import numpy as np
import polars as pl
import yaml

sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # consola de Windows
cfg = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
b = cfg["business"]
G, C = b["gain"], b["cost"]
k0, k1 = cfg.get("ladder_meseta", [8000, 12000])
min_wins = cfg.get("min_wins", 6)
min_delta = cfg.get("min_delta", 3.0)   # millones: ~2 veces la diferencia entre dos juegos de semillas (paso de control)
out = Path(cfg["out"])


def auc(y, s):
    r = pl.Series(s).rank("average").to_numpy()
    n1 = y.sum()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))


def fold_score(df, score_cols, combine):
    if combine == "producto":     # P(se va en 1-2 meses, calibrada) x P(BAJA+2 | se va)
        p = df["p_baja12"].to_numpy()
        beta = cfg["undersample"]
        return p / (p + (1 - p) / beta) * df["p_timing"].to_numpy()
    cols = [f"r_{c}" for c in score_cols] if score_cols else [c for c in df.columns if c.startswith("r_") and c != "r_timing"]
    return np.mean([df[c].to_numpy() for c in cols], axis=0)


def metrics(name, score_cols, combine=None, dirs=None):
    """dirs: varias carpetas con las mismas folds y otras semillas -> se promedian los puntajes (semillerío)."""
    rows = {}
    for f in sorted((out / name).glob("fold_*.parquet")):
        T = int(f.stem.split("_")[1])
        df = pl.read_parquet(f)
        if dirs:
            others = [out / d / f.name for d in dirs if d != name]
            if not all(o.exists() for o in others):
                continue
            s = np.mean([fold_score(df, score_cols, combine)] +
                        [fold_score(pl.read_parquet(o), score_cols, combine) for o in others], axis=0)
            y = df["y"].to_numpy()
            cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")] == 1, G, -C))
            rows[T] = dict(meseta=cv[k0 - 1:k1].mean() / 1e6, k10=cv[9999] / 1e6, opt=cv.max() / 1e6, auc=auc(y, s))
            continue
        if combine == "producto":     # P(se va en 1-2 meses, calibrada) x P(BAJA+2 | se va)
            p = df["p_baja12"].to_numpy()
            beta = cfg["undersample"]
            s = p / (p + (1 - p) / beta) * df["p_timing"].to_numpy()
        else:
            cols = [f"r_{c}" for c in score_cols] if score_cols else [c for c in df.columns if c.startswith("r_") and c != "r_timing"]
            s = np.mean([df[c].to_numpy() for c in cols], axis=0)
        y = df["y"].to_numpy()
        cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")] == 1, G, -C))
        rows[T] = dict(meseta=cv[k0 - 1:k1].mean() / 1e6, k10=cv[9999] / 1e6, opt=cv.max() / 1e6, auc=auc(y, s))
    return rows


steps = cfg["ladder"]
M = {st["name"]: metrics(st.get("dir", st["name"]), st.get("score"), st.get("combine"), st.get("dirs")) for st in steps
     if (out / st.get("dir", st["name"])).exists()}   # dir: reusar las folds de otra variante (mismas semillas)
folds = sorted(cfg["dev_folds"])
lines = ["# Escalera de experimentos", "",
         f"Métrica: ganancia media (millones) con K entre {k0:,} y {k1:,}. Se acepta un paso si mejora la media en más de "
         f"{min_delta:g} M y gana en al menos {min_wins} de {len(folds)} folds. Mismas semillas y folds en todos los pasos.", "",
         "| paso | agrega | padre | meseta | Δ vs padre | folds que mejora | AUC | ganancia K=10.000 | decisión |",
         "|---|---|---|---|---|---|---|---|---|"]
detail = ["", "## Detalle por fold (meseta, M)", "", "| paso | " + " | ".join(str(T) for T in folds) + " |",
          "|---|" + "---|" * len(folds)]
for st in steps:
    n = st["name"]
    if n not in M or not all(T in M[n] for T in folds):
        lines.append(f"| {n} | {st.get('desc', '')} | {st.get('parent') or '—'} | (faltan folds: {len(M.get(n, {}))}/{len(folds)}) | | | | | |")
        continue
    m = np.array([M[n][T]["meseta"] for T in folds])
    a = np.mean([M[n][T]["auc"] for T in folds])
    k10 = np.mean([M[n][T]["k10"] for T in folds])
    par = st.get("parent")
    if par and par in M and all(T in M[par] for T in folds):
        pm = np.array([M[par][T]["meseta"] for T in folds])
        d, w = m.mean() - pm.mean(), int((m > pm).sum())
        dec = "control (ruido)" if st.get("control") else ("✅ acepta" if d > min_delta and w >= min_wins else "❌ descarta")
        lines.append(f"| {n} | {st.get('desc', '')} | {par} | {m.mean():.1f} | {d:+.1f} ({d / pm.mean():+.1%}) | {w}/{len(folds)} | {a:.4f} | {k10:.1f} | {dec} |")
    else:
        lines.append(f"| {n} | {st.get('desc', '')} | — | {m.mean():.1f} | | | {a:.4f} | {k10:.1f} | línea de base |")
    detail.append(f"| {n} | " + " | ".join(f"{x:.1f}" for x in m) + " |")
# ---- test pareado por fold (t de Student y permutación exacta de signos) y ruido de semillas
from itertools import product  # noqa: E402
from scipy.stats import ttest_rel  # noqa: E402
tests = ["", "## Test pareado contra el padre (8 folds)", "",
         "p_t = t pareado; p_perm = permutación exacta de signos (2^8 combinaciones), ambas a dos colas. "
         "`ruido semillas` = error estándar de la media de semillas, promedio de las folds (si hay *.seeds.json).", "",
         "| paso | padre | Δ media | p_t | p_perm | ruido semillas (M) |", "|---|---|---|---|---|---|"]
for st in steps:
    n, par = st["name"], st.get("parent")
    if n not in M or not par or par not in M or not all(T in M[n] and T in M[par] for T in folds):
        continue
    d = np.array([M[n][T]["meseta"] - M[par][T]["meseta"] for T in folds])
    pt = ttest_rel([M[n][T]["meseta"] for T in folds], [M[par][T]["meseta"] for T in folds]).pvalue
    obs = abs(d.mean())
    perm = np.mean([abs((d * np.array(sg)).mean()) >= obs - 1e-12 for sg in product([1, -1], repeat=len(d))])
    se = []
    for T in folds:
        fj = out / st.get("dir", n) / f"fold_{T}.seeds.json"
        if fj.exists():
            import json
            ps = np.array(json.loads(fj.read_text())["meseta_por_semilla"])
            se.append(ps.std(ddof=1) / np.sqrt(len(ps)))
    tests.append(f"| {n} | {par} | {d.mean():+.2f} | {pt:.3f} | {perm:.3f} | {np.mean(se):.2f} |" if se else
                 f"| {n} | {par} | {d.mean():+.2f} | {pt:.3f} | {perm:.3f} | |")
text = "\n".join(lines + detail + tests)
(out / "escalera.md").write_text(text, encoding="utf-8")
print(text)
