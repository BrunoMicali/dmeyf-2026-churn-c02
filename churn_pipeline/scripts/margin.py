"""Modelo especializado en el margen (re-ranker de la banda alrededor del corte).

Uso: python scripts/margin.py config/c02_ladder.yaml --name R1 [--hist 6] [--band 5000,20000] [--max-seconds 140]

Para cada fold T (mismas folds de la escalera):
  1. Se parte del ranking de E6 (puntajes fuera de muestra guardados en <out>/E6/fold_<mes>.parquet).
  2. En los meses de entrenamiento T-4..T-2 se toman SOLO los clientes que E6 puso en la banda [a, b) del ranking.
     Etiqueta: BAJA+2 = 1; BAJA+1 y CONTINUA = 0 (lo que importa en la banda es acertar el momento).
  3. El especialista ve las variables de E6 (mes, lag 1 y 2, deltas) + el puntaje y la posición de E6.
     Con --hist 6 agrega forma de la serie de 6 meses de las 30 variables más predictivas del EDA
     (media, desvío, pendiente, máximo, último - máximo, meses en cero).
  4. En el mes T: el top [0, a) de E6 queda fijo, la banda se reordena con el especialista, el resto sigue E6.
Escribe dos variantes: <name> (banda ordenada sólo por el especialista) y <name>b (promedio de rangos E6 y especialista).
"""
import argparse
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn import backtest as bt  # noqa: E402
from churn import fe_month as fe  # noqa: E402
from churn.fe_month import ID, TARGET, STATIC  # noqa: E402
from churn.utils import add_months  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--name", default="R1")
ap.add_argument("--base", default="E6")
ap.add_argument("--hist", type=int, default=0)
ap.add_argument("--band", default="5000,20000")
ap.add_argument("--folds")
ap.add_argument("--seeds", type=int, default=3)
ap.add_argument("--base-train", help="carpeta base para la banda de los meses de entrenamiento (por defecto = --base)")
ap.add_argument("--max-seconds", type=float, default=140)
a = ap.parse_args()
t0 = time.perf_counter()
cfg = bt.load_cfg(a.config)
v = cfg["variants"][a.base]
out = Path(cfg["out"])
lo, hi = (int(x) for x in a.band.split(","))
folds = [int(x) for x in a.folds.split(",")] if a.folds else list(cfg["dev_folds"])
store = bt.store_for(cfg, v)
lags = tuple(v.get("lags", [1, 2]))
params = {**cfg["params"], "objective": "binary", "verbosity": -1, "force_row_wise": True, "num_threads": cfg.get("threads", 2)}
rounds = cfg.get("rounds", 275)
seeds = cfg["seeds"][: a.seeds]

KEY = []
if a.hist:
    A = pl.read_csv(Path(cfg.get("eda", "../eda_c02")) / "auc_univariado.csv")
    bad = {"internet", "tmobile_app", "cmobile_app_trx"}
    KEY = [x for x in A.drop_nulls("fuerza")["var"].to_list() if x not in bad and x not in STATIC][:30]


def e6(m: int, base: str | None = None) -> pl.DataFrame:
    d = pl.read_parquet(out / (base or a.base) / f"fold_{m}.parquet")
    cols = [c for c in d.columns if c.startswith("r_") and c != "r_timing"]
    d = d.select(ID, "y", "p_base", pl.mean_horizontal(cols).alias("s_e6"))
    return d.sort("s_e6", descending=True).with_row_index("pos_e6").with_columns(pl.col("pos_e6").cast(pl.Float32))


def hist_feats(sub: pl.DataFrame, m: int) -> pl.DataFrame:
    """Forma de la serie de 6 meses (m-5..m) de las variables KEY."""
    if not KEY:
        return sub
    vals = [sub.select(ID, *KEY)]
    for k in range(1, a.hist):
        mm = add_months(m, -k)
        f = store.get(mm).select(ID, *[pl.col(c).alias(f"{c}__{k}") for c in KEY]) if store.has(mm) else None
        vals.append(f)
    H = sub.select(ID)
    for f in vals[1:]:
        if f is not None:
            H = H.join(f, on=ID, how="left")
    H = H.join(vals[0], on=ID, how="left")
    t = np.arange(a.hist, dtype=np.float64)[::-1] * -1.0          # m-5 .. m  ->  -5 .. 0
    t = t[::-1]
    newc = {}
    for c in KEY:
        cols = [f"{c}__{k}" for k in range(a.hist - 1, 0, -1) if f"{c}__{k}" in H.columns] + [c]
        M = H.select(cols).to_numpy().astype(np.float64)              # columnas en orden temporal
        tt = np.arange(M.shape[1], dtype=np.float64)
        mu = np.nanmean(M, 1)
        tc = tt - tt.mean()
        ok = ~np.isnan(M)
        slope = np.nansum((M - mu[:, None]) * tc, 1) / np.maximum((ok * tc ** 2).sum(1), 1e-9)
        mx = np.nanmax(M, 1)
        newc[f"h6_{c}_media"] = mu
        newc[f"h6_{c}_desvio"] = np.nanstd(M, 1)
        newc[f"h6_{c}_pendiente"] = slope
        newc[f"h6_{c}_ult_menos_max"] = M[:, -1] - mx
        newc[f"h6_{c}_meses_cero"] = (M == 0).sum(1).astype(np.float64)
    return sub.with_columns([pl.Series(k, v_.astype(np.float32)) for k, v_ in newc.items()])


def band_rows(m: int, lag_cols, order) -> tuple[np.ndarray, np.ndarray, pl.DataFrame]:
    sc = e6(m, a.base_train).filter((pl.col("pos_e6") >= lo) & (pl.col("pos_e6") < hi)).select(ID, "s_e6", "pos_e6")
    fr = store.get(m).join(sc, on=ID, how="inner")
    sub = fe.with_history(fr, m, store, lag_cols, lags)
    sub = hist_feats(sub, m)
    return sub


import warnings  # noqa: E402
warnings.filterwarnings("ignore", category=RuntimeWarning)
for T in folds:
    fA, fB = out / a.name / f"fold_{T}.parquet", out / f"{a.name}b" / f"fold_{T}.parquet"
    if fA.exists() and fB.exists():
        continue
    if time.perf_counter() - t0 > a.max_seconds:
        print("[pausa] volvé a correr el mismo comando para continuar")
        sys.exit(0)
    L = add_months(T, -2)
    train = [add_months(L, -i) for i in range(v["n_train"])][::-1]
    base_cols = [c for c in store.base_cols(T) if v.get("dominio", True) or c not in bt.DOMAIN]
    lag_cols = [c for c in base_cols if c not in STATIC]
    order = fe.feature_order(base_cols, lag_cols, lags) + ["s_e6", "pos_e6"]
    subs = [band_rows(m, lag_cols, order) for m in train]
    hcols = [c for c in subs[0].columns if c.startswith("h6_")]
    cols = order + hcols
    X = np.vstack([s.select(cols).to_numpy().astype(np.float32) for s in subs])
    y = np.concatenate([(s[TARGET] == "BAJA+2").fill_null(False).to_numpy() for s in subs]).astype(np.int8)
    # mes T
    E = e6(T)
    band = E.filter((pl.col("pos_e6") >= lo) & (pl.col("pos_e6") < hi))
    fr = store.get(T).join(band.select(ID, "s_e6", "pos_e6"), on=ID, how="inner")
    subT = hist_feats(fe.with_history(fr, T, store, lag_cols, lags), T)
    XT = subT.select(cols).to_numpy().astype(np.float32)
    ck = out / a.name / f"fold_{T}.ck.npz"
    ck.parent.mkdir(parents=True, exist_ok=True)
    p, done = np.zeros(len(XT)), 0
    if ck.exists():
        try:
            with np.load(ck) as z:
                p, done = z["p"].copy(), int(z["done"])
        except Exception:
            p, done = np.zeros(len(XT)), 0
    for sd in seeds[done:]:
        if time.perf_counter() - t0 > a.max_seconds:
            np.savez(ck, p=p, done=done)
            print(f"[pausa] fold {T}: {done}/{len(seeds)} semillas. Volvé a correr el mismo comando")
            sys.exit(0)
        mdl = lgb.train({**params, "seed": sd}, lgb.Dataset(X, label=y), num_boost_round=rounds)
        p = p + bt.rank01(mdl.predict(XT))
        done += 1
        if len(seeds) > 3:
            tmp = ck.with_name(ck.stem + ".tmp.npz")
            np.savez(tmp, p=p, done=done)
            import os
            os.replace(tmp, ck)
    p = p / len(seeds)
    spec = pl.DataFrame({ID: subT[ID], "r_spec": p})
    E = E.join(spec, on=ID, how="left")
    n = E.height
    r_e6_band = (hi - E["pos_e6"].to_numpy()) / (hi - lo)               # 1 arriba de la banda, 0 abajo
    pos = E["pos_e6"].to_numpy()
    top, inb = pos < lo, (pos >= lo) & (pos < hi)
    rs = E["r_spec"].fill_null(0).to_numpy()
    sA = np.where(top, 2 + E["s_e6"].to_numpy(), np.where(inb, 1 + rs, E["s_e6"].to_numpy()))
    rb = pl.Series(np.where(inb, 0.5 * pl.Series(r_e6_band).rank().to_numpy() / n + 0.5 * pl.Series(rs).rank().to_numpy() / n, 0)).to_numpy()
    sB = np.where(top, 2 + E["s_e6"].to_numpy(), np.where(inb, 1 + rb, E["s_e6"].to_numpy()))
    for f, s in ((fA, sA), (fB, sB)):
        f.parent.mkdir(parents=True, exist_ok=True)
        pl.DataFrame({ID: E[ID], "y": E["y"], "p_base": E["p_base"], "r_final": s}).write_parquet(f)
    print(f"  fold {T}: banda {band.height:,} filas, entrenamiento {len(y):,} filas ({int(y.sum())} BAJA+2), "
          f"{len(cols)} columnas ({time.perf_counter() - t0:.0f}s)", flush=True)
print("folds completas")
