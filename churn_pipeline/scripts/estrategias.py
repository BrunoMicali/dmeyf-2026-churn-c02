"""Estrategias de producción baratas (sin entrenar), con los puntajes ya guardados.
Elegir con 2019 (201907-201910) y confirmar con 2020 (201911-202004). Ganancia real en millones."""
import itertools
from pathlib import Path
import numpy as np, polars as pl
import sys as _sys; _sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from churn.utils import meseta_value  # banda relativa 2,5-4,5 % de la cartera

R = Path("..")
G, C, BETA, TH = 1_072_500, 27_500, 0.1, 0.025
M19, M20 = [201907, 201908, 201909, 201910], [201911, 201912, 202001, 202002, 202003, 202004]
DIRS = {"H1": [R / "prod2/state/scores/campeon"], "PERF": [R / "prod2/state/scores/retador_perfiles"],
        "BAL": [R / "exp19/BAL", R / "exp20/BAL"], "B3": [R / "exp19/B3", R / "exp20/B3"],
        "VEL": [R / "exp19/VEL", R / "exp20/VEL"], "FIJO": [R / "exp20/FIJO"]}
FR = R / "prod2/state/frames"
ID = "numero_de_cliente"
_c = {}


def add(m, k):
    y, mm = divmod(m // 100 * 12 + m % 100 - 1 + k, 12)
    return y * 100 + mm + 1


def load(model, m):
    if (model, m) in _c:
        return _c[(model, m)]
    f = next((d / f"fold_{m}.parquet" for d in DIRS[model] if (d / f"fold_{m}.parquet").exists()), None)
    if f is None:
        _c[(model, m)] = None
        return None
    d = pl.read_parquet(f).sort(ID)
    s = np.mean([d[c].to_numpy() for c in d.columns if c.startswith("r_")], 0)
    _c[(model, m)] = (d[ID].to_numpy(), s, d["p_base"].to_numpy())
    return _c[(model, m)]


_y = {}
def labels(m, ids):
    if m not in _y:
        f = pl.read_parquet(FR / f"{m}.parquet", columns=[ID, "clase_ternaria"]).sort(ID)
        _y[m] = f
    f = _y[m]
    j = pl.DataFrame({ID: ids}).join(f, on=ID, how="left")
    return (j["clase_ternaria"] == "BAJA+2").fill_null(False).to_numpy()


def rank01(x):
    return pl.Series(x).rank("average").to_numpy() / len(x)


def combo(models, m):
    parts = [load(x, m) for x in models]
    if any(p is None for p in parts):
        return None
    ids = parts[0][0]
    assert all((p[0] == ids).all() for p in parts)
    s = np.mean([rank01(p[1]) for p in parts], 0) if len(parts) > 1 else parts[0][1]
    p = np.mean([p[2] for p in parts], 0)
    y = labels(m, ids)
    o = np.argsort(-s, kind="stable")
    cv = np.cumsum(np.where(y[o], G, -C))
    return dict(ids=ids, s=s, p=p, y=y, cv=cv, n=len(s), o=o)


def cal(p):
    return p / (p + (1 - p) / BETA)


def clipk(k, n):
    return int(min(max(round(k), 1000), min(20000, n)))


def platt_k(cur, prev):
    """Recalibración con M-2: regresión logística de y sobre logit(p calibrada) del mes con clase; K = # p' > umbral."""
    x = np.log(np.clip(cal(prev["p"]), 1e-6, 1 - 1e-6) / (1 - np.clip(cal(prev["p"]), 1e-6, 1 - 1e-6)))
    y = prev["y"].astype(float)
    a, b = 1.0, 0.0
    for _ in range(50):                      # Newton
        z = a * x + b; q = 1 / (1 + np.exp(-z)); w = q * (1 - q) + 1e-9
        g = np.array([((q - y) * x).sum(), (q - y).sum()])
        H = np.array([[(w * x * x).sum(), (w * x).sum()], [(w * x).sum(), w.sum()]])
        a, b = np.array([a, b]) - np.linalg.solve(H, g)
    xc = np.log(np.clip(cal(cur["p"]), 1e-6, 1 - 1e-6) / (1 - np.clip(cal(cur["p"]), 1e-6, 1 - 1e-6)))
    pc = 1 / (1 + np.exp(-(a * xc + b)))
    return int((pc > TH).sum())


def kopt_frac(prev, smooth=1500):
    cv = np.convolve(prev["cv"], np.ones(smooth) / smooth, mode="same")
    return (int(cv[:20000].argmax()) + 1) / prev["n"]


def policies(cur, prev, frac):
    n = cur["n"]
    k0 = (cal(cur["p"]) > TH).sum()
    out = {"K0x1.25": clipk(1.25 * k0, n), "fijo%": clipk(frac * n, n)}
    if prev is not None:
        out["Kopt_M-2%"] = clipk(kopt_frac(prev) * n, n)
        out["platt_M-2"] = clipk(platt_k(cur, prev), n)
        out["mediana3"] = int(np.median([out["K0x1.25"], out["fijo%"], out["Kopt_M-2%"]]))
    return out


def gain(cur, k):
    return cur["cv"][k - 1] / 1e6


lines = []
P = lambda *a: lines.append(" ".join(str(x) for x in a))

# ---------- 1-3: reglas de K sobre el campeón; % fijo elegido con 2019
grid = np.round(np.arange(0.020, 0.0551, 0.0025), 4)
g19 = {f: sum(gain(c, clipk(f * c["n"], c["n"])) for m in M19 if (c := combo(["H1"], m))) for f in grid}
frac = max(g19, key=g19.get)
P(f"% fijo elegido con 2019: {frac:.2%} (ganancia 2019 {g19[frac]:.1f})")
tab = {}
for per, months in (("2019", M19), ("2020", M20)):
    for m in months:
        cur = combo(["H1"], m)
        pm = add(m, -2)
        prev = combo(["H1"], pm) if load("H1", pm) is not None else None
        for k, v in policies(cur, prev, frac).items():
            tab.setdefault(k, {}).setdefault(per, []).append((m, gain(cur, v), v))
        tab.setdefault("óptimo", {}).setdefault(per, []).append((m, cur["cv"].max() / 1e6, int(cur["cv"].argmax() + 1)))
P("\n## Reglas de K (campeón H1)\n")
P("| regla | 2019 total | meses 2019 | 2020 total | 2020 por mes |")
P("|---|---|---|---|---|")
for k, d in tab.items():
    a, b = d.get("2019", []), d.get("2020", [])
    P(f"| {k} | {sum(x[1] for x in a):.1f} | {len(a)} | {sum(x[1] for x in b):.1f} | {' · '.join(f'{x[1]:.0f}' for x in b)} |")

# ---------- 4: combinaciones de modelos (elige con 2019 por meseta 2,5-4,5 %)
P("\n## Combinar modelos (promedio de rankings). Meseta 2,5-4,5 % y regla K0x1.25\n")
P("| combinación | 2019 meseta | 2019 regla | 2020 meseta | 2020 regla |")
P("|---|---|---|---|---|")
base = ["H1", "PERF", "BAL", "B3", "VEL"]
res = []
for r in range(1, 6):
    for cmb in itertools.combinations(base, r):
        if "H1" not in cmb:
            continue
        row = []
        for months in (M19, M20):
            ms, rg = [], []
            for m in months:
                c = combo(list(cmb), m)
                ms.append(meseta_value(c["cv"]))
                rg.append(gain(c, clipk(1.25 * (cal(c["p"]) > TH).sum(), c["n"])))
            row += [np.mean(ms), np.sum(rg)]
        res.append(("+".join(cmb), *row))
res.sort(key=lambda x: -x[1])
for r_ in res:
    P(f"| {r_[0]} | {r_[1]:.2f} | {r_[2]:.1f} | {r_[3]:.2f} | {r_[4]:.1f} |")

# ---------- 5: congelado + reentrenado (sólo 2020)
P("\n## Congelado + reentrenado (2020)\n")
for cmb in (["H1"], ["FIJO"], ["H1", "FIJO"]):
    ms, rg = [], []
    for m in M20:
        c = combo(cmb, m)
        ms.append(meseta_value(c["cv"]))
        rg.append(gain(c, clipk(1.25 * (cal(c["p"]) > TH).sum(), c["n"])))
    P(f"- {'+'.join(cmb)}: meseta media {np.mean(ms):.2f}, regla total {np.sum(rg):.1f}  ({' · '.join(f'{x:.0f}' for x in rg)})")
txt = "\n".join(lines)
print(txt)
(R / "exp20/estrategias.md").write_text("# Estrategias de producción sin entrenar\n\n" + txt + "\n", encoding="utf-8")
