"""Evaluación de los experimentos de 2019 contra el campeón H1 (folds 201907-201910).

Uso: python scripts/exp_eval.py config/c19_exp.yaml

A. Modelos reentrenados (VEL, BAL, PERF, ROTAS): Δ contra H1 por fold, folds ganados, Δ/ruido de semillas.
B. Especialista de clientes con sueldo (SUELDO): se combina con H1 sólo para los clientes que cobran sueldo.
C. Políticas sin reentrenar, sobre los puntajes de H1:
   C1 multiplicador de K · C2 corrección por la tasa de bajas observada (BAJA+1 de M-1) · C3 K por segmento
   (umbral por segmento aprendido en los otros 3 folds: validación "dejando un fold afuera").
Escribe <out>/experimentos.md
"""
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
import yaml
from scipy.stats import ttest_rel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.utils import add_months  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
cfg = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
OUT, FR = Path(cfg["out"]), Path(cfg["frames"])
B = cfg["business"]
G, C = B["gain"], B["cost"]
lo, hi = cfg["ladder_meseta"]
FOLDS = cfg["dev_folds"]
ID, T = "numero_de_cliente", "clase_ternaria"
beta_of = lambda v: cfg["variants"].get(v, {}).get("undersample", cfg["undersample"])  # noqa: E731


def frame(m, cols=(ID, T)):
    return pl.read_parquet(FR / f"{m}.parquet", columns=list(cols))


def load(v, m):
    f = OUT / v / f"fold_{m}.parquet"
    return pl.read_parquet(f) if f.exists() else None


def cal(p, beta):
    return p / (p + (1 - p) / beta)


def ens(df):
    return np.mean([df[c].to_numpy() for c in df.columns if c.startswith("r_")], axis=0)


def curve(y, s):
    return np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))


def k_rule(pc, mult=B["k0_mult"]):
    return int(min(max(round(mult * (pc > B["prob_threshold"]).sum()), B["k_range"][0]), B["k_range"][1]))


def prob_on_rank(s, pc):
    """Probabilidad calibrada reasignada en el orden del puntaje s (monótona con el ranking)."""
    o = np.argsort(-s, kind="stable")
    out = np.empty(len(s))
    out[o] = np.sort(pc)[::-1]
    return out


def se_of(v, m):
    f = OUT / v / f"fold_{m}.seeds.json"
    if not f.exists():
        return None
    ps = np.array(json.loads(f.read_text())["meseta_por_semilla"])
    return float(ps.std(ddof=1) / np.sqrt(len(ps))) if len(ps) > 1 else None


def md(rows, head):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


# ----------------------------------------------------------------- base H1 por fold
base = {}
for m in FOLDS:
    df = load("H1", m).drop("y").join(frame(m, (ID, T, "mpayroll", "ctrx_quarter")), on=ID, how="left")
    y = (df[T] == "BAJA+2").fill_null(False).to_numpy()
    s = ens(df)
    pc = cal(df["p_base"].to_numpy(), cfg["undersample"])
    base[m] = dict(df=df, y=y, s=s, pc=pc, prob=prob_on_rank(s, pc), cv=curve(y, s), K=k_rule(pc))


def metrics(y, s, K):
    cv = curve(y, s)
    return dict(meseta=cv[lo - 1:hi].mean() / 1e6, regla=cv[K - 1] / 1e6, opt=cv.max() / 1e6)


L = ["# Experimentos con datos de 2019 (contra el campeón H1)", "",
     f"Folds {FOLDS[0]}–{FOLDS[-1]}. Métrica principal: ganancia media con K entre {lo:,} y {hi:,} (millones). "
     "'regla' = ganancia con K = 1,5·K0. Con 4 folds, el p mínimo de la permutación es 0,125; se mira también Δ/ruido "
     "(ruido = error estándar entre semillas, combinado).", ""]
H1m = {m: metrics(base[m]["y"], base[m]["s"], base[m]["K"]) for m in FOLDS}

# ----------------------------------------------------------------- A. modelos reentrenados
rows = [["H1 (campeón)", *[f"{H1m[m]['meseta']:.1f}" for m in FOLDS], f"**{np.mean([H1m[m]['meseta'] for m in FOLDS]):.1f}**", "", "", "", "",
         f"{np.mean([H1m[m]['regla'] for m in FOLDS]):.1f}"]]
for v, desc in [("VEL", "+ velocidad de la caída"), ("BAL", "+ balance activos/pasivos"), ("PERF", "+ perfiles (dimensiones + k-means)")]:
    got = {m: load(v, m) for m in FOLDS}
    if any(x is None for x in got.values()):
        rows.append([f"{v} {desc}", *["…" for _ in FOLDS], "(faltan folds)", "", "", "", "", ""])
        continue
    vm = {}
    for m in FOLDS:
        df = got[m].drop("y").join(frame(m), on=ID, how="left")
        y = (df[T] == "BAJA+2").fill_null(False).to_numpy()
        vm[m] = metrics(y, ens(df), k_rule(cal(df["p_base"].to_numpy(), beta_of(v))))
    a = np.array([H1m[m]["meseta"] for m in FOLDS])
    b = np.array([vm[m]["meseta"] for m in FOLDS])
    d = b - a
    noise = np.sqrt(np.mean([(se_of("H1", m) or 0) ** 2 + (se_of(v, m) or 0) ** 2 for m in FOLDS]))
    rows.append([f"{v} {desc}", *[f"{x:.1f}" for x in b], f"**{b.mean():.1f}**", f"{d.mean():+.2f}", f"{(d > 0).sum()}/4",
                 f"{ttest_rel(b, a).pvalue:.3f}", f"{d.mean() / noise:.1f}" if noise else "", f"{np.mean([vm[m]['regla'] for m in FOLDS]):.1f}"])
L += ["## A. Variables nuevas (reentrenando)", "",
      md(rows, ["modelo", *map(str, FOLDS), "media", "Δ vs H1", "folds ganados", "p_t", "Δ/ruido", "media regla K"]), ""]

# ROTAS: sólo importa en el fold con variables rotas
bj = json.loads(Path(cfg["broken_json"]).read_text())
rot = [m for m in FOLDS if bj.get(str(m))]
if rot and all(load("ROTAS", m) is not None for m in rot):
    rr = []
    for m in rot:
        df = load("ROTAS", m).drop("y").join(frame(m), on=ID, how="left")
        y = (df[T] == "BAJA+2").fill_null(False).to_numpy()
        x = metrics(y, ens(df), k_rule(cal(df["p_base"].to_numpy(), cfg["undersample"])))
        rr.append([m, len(bj[str(m)]), f"{H1m[m]['meseta']:.1f}", f"{x['meseta']:.1f}", f"{x['meseta'] - H1m[m]['meseta']:+.1f}",
                   f"{H1m[m]['regla']:.1f}", f"{x['regla']:.1f}"])
    L += ["## A2. Reentrenar sin las variables rotas del mes a predecir", "",
          "H1 anula la variable sólo en el mes roto (el modelo la vio llena al entrenar); ROTAS la saca de todos los meses.", "",
          md(rr, ["mes", "variables rotas", "H1 meseta", "ROTAS meseta", "Δ", "H1 regla K", "ROTAS regla K"]), ""]

# ----------------------------------------------------------------- B. especialista sueldo
if all(load("SUELDO", m) is not None for m in FOLDS):
    rows, tot = [], {"h1": [], "prob": [], "rank": []}
    for m in FOLDS:
        b0 = base[m]
        sp = load("SUELDO", m).select(ID, "p_base").rename({"p_base": "p_sp"})
        df = b0["df"].select(ID).with_row_index("_i").join(sp, on=ID, how="left").sort("_i")
        psp = cal(df["p_sp"].to_numpy(), beta_of("SUELDO"))
        sal = (b0["df"]["mpayroll"].fill_null(0) > 0).to_numpy()
        # (a) promedio de probabilidades para los que cobran sueldo (puede cambiar cuántos entran al top)
        pf = np.where(sal, (b0["prob"] + psp) / 2, b0["prob"])
        # (b) sólo reordena dentro del segmento (no cambia cuántos entran)
        s2 = b0["s"].copy()
        idx = np.flatnonzero(sal)
        r_h1 = pl.Series(b0["s"][idx]).rank().to_numpy()
        r_sp = pl.Series(psp[idx]).rank().to_numpy()
        new_order = np.argsort(-(r_h1 + r_sp), kind="stable")
        s2[idx[new_order]] = np.sort(b0["s"][idx])[::-1]
        y = b0["y"]
        K = b0["K"]
        m_prob, m_rank = metrics(y, pf, K), metrics(y, s2, K)
        cov = lambda sc: int((y & sal)[np.argsort(-sc, kind="stable")][:K].sum())  # noqa: E731
        rows.append([m, int((y & sal).sum()), cov(b0["s"]), cov(pf), cov(s2), f"{H1m[m]['meseta']:.1f}", f"{m_prob['meseta']:.1f}",
                     f"{m_rank['meseta']:.1f}"])
        tot["h1"].append(H1m[m]["meseta"]); tot["prob"].append(m_prob["meseta"]); tot["rank"].append(m_rank["meseta"])
    a = np.array(tot["h1"])
    L += ["## B. Especialista para clientes con sueldo", "",
          "Entrenado sólo con clientes que cobran sueldo (todas sus bajas + 30 % de CONTINUA, con historia, velocidad y balance). "
          "(a) promedia su probabilidad con la de H1 para esos clientes; (b) sólo reordena dentro del segmento.", "",
          md(rows, ["mes", "BAJA+2 con sueldo", "capturadas H1", "capturadas (a)", "capturadas (b)", "H1 meseta", "(a) meseta", "(b) meseta"]), "",
          f"Δ media (a): {np.mean(tot['prob']) - a.mean():+.2f} M ({(np.array(tot['prob']) > a).sum()}/4 folds) · "
          f"(b): {np.mean(tot['rank']) - a.mean():+.2f} M ({(np.array(tot['rank']) > a).sum()}/4 folds).", ""]

# ----------------------------------------------------------------- C1. multiplicador de K
mults = [1.0, 1.25, 1.5, 1.75, 2.0]
rows = []
for mu in mults:
    g = [base[m]["cv"][k_rule(base[m]["pc"], mu) - 1] / 1e6 for m in FOLDS]
    rows.append([mu, *[f"{x:.1f}" for x in g], f"**{np.mean(g):.1f}**"])
# elección honesta: el multiplicador se elige con los otros 3 folds y se aplica al que queda afuera
grid_m = np.round(np.arange(0.8, 2.01, 0.05), 2)
gm = {m: np.array([base[m]["cv"][k_rule(base[m]["pc"], mu) - 1] / 1e6 for mu in grid_m]) for m in FOLDS}
lofo, lofo_mu = [], []
for m in FOLDS:
    mu = grid_m[np.argmax(sum(gm[o] for o in FOLDS if o != m))]
    lofo_mu.append(mu)
    lofo.append(base[m]["cv"][k_rule(base[m]["pc"], mu) - 1] / 1e6)
rows.append(["elegido en los otros 3 folds (" + ", ".join(f"{x:g}" for x in lofo_mu) + ")", *[f"{x:.1f}" for x in lofo], f"**{np.mean(lofo):.1f}**"])
opt = [base[m]["cv"].max() / 1e6 for m in FOLDS]
rows.append(["óptimo (oráculo)", *[f"{x:.1f}" for x in opt], f"{np.mean(opt):.1f}"])
L += ["## C1. Multiplicador de K (K = mult × K0), puntajes de H1", "", md(rows, ["mult", *map(str, FOLDS), "media"]), ""]

# ----------------------------------------------------------------- C2. corrección por tasa de bajas observada
rows, g0, g1 = [], [], []
for m in FOLDS:
    def rate(mm):
        f = frame(mm)
        return float((f[T] == "BAJA+1").sum() / f.height)
    tr = np.mean([rate(add_months(m, -k)) for k in (2, 3, 4)])          # meses de entrenamiento (BAJA+1 conocida)
    ob = rate(add_months(m, -1))                                          # BAJA+1 del mes intermedio (conocida en M)
    r = ob / tr
    pc = base[m]["pc"]
    pa = pc * r / (pc * r + (1 - pc))
    K0, K1 = base[m]["K"], k_rule(pa)
    a0, a1 = base[m]["cv"][K0 - 1] / 1e6, base[m]["cv"][K1 - 1] / 1e6
    g0.append(a0); g1.append(a1)
    rows.append([m, f"{tr:.4%}", f"{ob:.4%}", f"{r:.2f}", f"{K0:,}", f"{K1:,}", f"{a0:.1f}", f"{a1:.1f}", f"{a1 - a0:+.1f}"])
L += ["## C2. Corregir la probabilidad por la tasa de bajas observada", "",
      "r = tasa de BAJA+1 del mes intermedio / tasa media de los meses de entrenamiento; p' = p·r / (p·r + 1 − p).", "",
      md(rows, ["mes", "tasa B+1 entren.", "tasa B+1 M-1", "r", "K regla", "K corregido", "gan. regla", "gan. corregida", "Δ"]), "",
      f"Δ media: {np.mean(g1) - np.mean(g0):+.2f} M.", ""]

# ----------------------------------------------------------------- C3. K por segmento (dejando un fold afuera)
def seg(df):
    sal = (df["mpayroll"].fill_null(0) > 0).to_numpy()
    act = df["ctrx_quarter"].fill_null(0).to_numpy()
    a = np.where(act <= 10, 0, np.where(act <= 50, 1, 2))
    return sal.astype(int) * 3 + a


SEGN = {0: "sin sueldo ≤10 trx", 1: "sin sueldo 11-50", 2: "sin sueldo >50", 3: "con sueldo ≤10", 4: "con sueldo 11-50", 5: "con sueldo >50"}
grid = np.linspace(0.005, 0.15, 59)
gain_tab = {}
for m in FOLDS:
    sg = seg(base[m]["df"])
    y, pr = base[m]["y"], base[m]["prob"]
    for k in SEGN:
        msk = sg == k
        gain_tab[(m, k)] = np.array([((y & msk & (pr > t)).sum() * G - ((~y) & msk & (pr > t)).sum() * C) / 1e6 for t in grid])
rows, gs, gg, gl = [], [], [], []
for m in FOLDS:
    others = [x for x in FOLDS if x != m]
    th = {k: grid[np.argmax(sum(gain_tab[(o, k)] for o in others))] for k in SEGN}
    sg = seg(base[m]["df"])
    y, pr = base[m]["y"], base[m]["prob"]
    send = np.zeros(len(y), bool)
    for k, t in th.items():
        send |= (sg == k) & (pr > t)
    g_seg = (y[send].sum() * G - (~y[send]).sum() * C) / 1e6
    g_glob = base[m]["cv"][base[m]["K"] - 1] / 1e6
    g_lofo = lofo[FOLDS.index(m)]
    gs.append(g_seg); gg.append(g_glob); gl.append(g_lofo)
    rows.append([m, f"{base[m]['K']:,}", f"{g_glob:.1f}", f"{int(send.sum()):,}", f"{g_seg:.1f}", f"{g_seg - g_glob:+.1f}",
                 ", ".join(f"{SEGN[k].split()[0][:3]}{k}:{t:.3f}" for k, t in th.items())])
L += ["## C3. Umbral de probabilidad por segmento (sueldo × actividad), aprendido en los otros 3 folds", "",
      md(rows, ["mes", "K global", "gan. global", "envíos por segmento", "gan. por segmento", "Δ", "umbrales aprendidos"]), "",
      f"Δ media contra la regla global 1,5·K0: {np.mean(gs) - np.mean(gg):+.2f} M · contra el multiplicador global elegido en los otros "
      f"3 folds: {np.mean(gs) - np.mean(gl):+.2f} M (lo justo: separa 'cortar por segmento' de 'cortar más arriba').", ""]

# perfiles encontrados (si corrió PERF)
pf = sorted((OUT / "PERF").glob("fold_*.perfiles.csv"))
if pf:
    d = pl.read_csv(pf[-1]).sort("tasa_b2_train", descending=True)
    L += [f"## Perfiles k-means (ajustados con los meses de entrenamiento de {pf[-1].stem.split('_')[1].split('.')[0]})", "",
          "Centro de cada perfil en cada dimensión (percentil medio 0–1) y su tasa de BAJA+2 en entrenamiento.", "",
          md([[r["perfil"], f"{r['tasa_b2_train']:.3%}"] + [f"{r[x]:.2f}" for x in d.columns[2:]] for r in d.iter_rows(named=True)],
             ["perfil", "tasa B+2"] + d.columns[2:]), ""]
txt = "\n".join(L)
(OUT / "experimentos.md").write_text(txt, encoding="utf-8")
print(txt)
