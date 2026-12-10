"""Backtest con origen móvil y holdout, para bases grandes (memoria acotada, reanudable).

    python -m churn.backtest frames config/c02_backtest.yaml [--rank]       # una vez por tipo de feature
    python -m churn.backtest run    config/c02_backtest.yaml --variant n3    # corre las folds de desarrollo
    python -m churn.backtest report config/c02_backtest.yaml --variants n3,n6
    # el holdout se corre y se informa sólo con --holdout (hacerlo una vez, al final)

Cada fold T simula la entrega real para el mes T:
  - L = T-2 es el último mes con BAJA+2 conocida; se entrena con los `n_train` meses L-n+1..L
  - T-1 es el mes intermedio: sólo cuenta su BAJA+1 (la BAJA+2 de T-1 necesita T+1)
  - la clase de T se usa SÓLO para medir
Miembros (LightGBM binario): base (BAJA+2), baja12 (BAJA+1 o BAJA+2), baja1 (BAJA+1); los dos
últimos suman el mes intermedio. Todos conservan sus positivos y el `undersample` del resto
(mismo sorteo por cliente-mes-semilla). El puntaje es el promedio de rangos entre miembros y semillas.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
import yaml

from . import fe_month as fe
from .fe_month import ID, TARGET, STATIC, FrameStore
from .utils import add_months, auc

DOMAIN = ["tiene_visa", "tiene_master", "consumo_total_tc", "saldo_total_tc", "limite_total_tc", "uso_limite_tc",
          "trx_total", "transf_neto", "sin_payroll", "caja_sobre_saldo", "payroll_sobre_saldo", "rentab_por_producto"]
MEMBERS = [("base", ["BAJA+2"], False), ("baja12", ["BAJA+1", "BAJA+2"], True), ("baja1", ["BAJA+1"], True),
           ("timing", ["BAJA+2"], False)]   # timing: sólo entre bajas de meses con ambas clases (BAJA+2 vs BAJA+1)


def load_cfg(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def store_for(cfg: dict, v: dict) -> FrameStore:
    """Opciones de la variante: frames (otra carpeta), rank, flags (banderas de consistencia), monto (ipc | ccl)."""
    steps = []
    if v.get("flags"):
        steps.append(lambda df, m: fe.consistency_flags(df))
    if v.get("monto"):
        steps.append(fe.money_transform(cfg.get("macro", "../data/macro/macro_mensual.csv"), v["monto"]))
    if v.get("rank_mes"):   # montos en percentil dentro del mes (0-1): saca inflación y cambios de escala
        def rk(df, m):
            cols = [x for x in df.columns if x.startswith(fe.MONEY_PREFIXES) and x not in (ID, TARGET)
                    and df.schema[x].is_numeric()]
            n = df.height
            return df.with_columns([(pl.col(x).rank("average") / n).cast(pl.Float32) for x in cols])
        steps.append(rk)

    if v.get("norm_mes"):   # montos normalizados dentro de cada mes (saca inflación / escala; ver PSI)
        nm = v["norm_mes"]

        def nrm(df, m):
            cols = [x for x in df.columns if x.startswith(fe.MONEY_PREFIXES) and x not in (ID, TARGET) and df.schema[x].is_numeric()]
            ex = []
            for x in cols:
                nz = pl.col(x).filter(pl.col(x) != 0)
                if nm.get("tipo", "escala") == "escala":   # x / mediana de |x| distinta de 0: ceros siguen en 0, signo intacto
                    ex.append((pl.col(x) / nz.abs().median()).cast(pl.Float32).alias(x))
                else:                                       # z robusto: (x - mediana) / IQR, con todos los valores del mes
                    ex.append(((pl.col(x) - pl.col(x).median()) / (pl.col(x).quantile(0.75) - pl.col(x).quantile(0.25)))
                              .cast(pl.Float32).alias(x))
            return df.with_columns(ex)
        steps.append(nrm)

    if v.get("rank_vars"):   # variables con cambios de escala: percentil dentro del mes (0-1)
        rvs = set(v["rank_vars"])
        steps.append(lambda df, m: df.with_columns([(pl.col(x).rank("average") / df.height).cast(pl.Float32)
                                                    for x in df.columns if x in rvs]))

    if v.get("romper"):   # prueba de estrés: variables "rotas" (anuladas) en los meses indicados
        rv, rm = set(v["romper"]["vars"]), set(v["romper"]["meses"])
        steps.append(lambda df, m: df.with_columns([pl.lit(None, pl.Float32).alias(c) for c in df.columns if c in rv])
                     if m in rm else df)

    for cr in v.get("corregir", []):   # correcciones de calidad: variables a NA en meses con datos erróneos
        cvv, cmm = set(cr["vars"]), set(cr["meses"])
        steps.append(lambda df, m, cvv=cvv, cmm=cmm: df.with_columns(
            [pl.lit(None, pl.Float32).alias(c) for c in df.columns if c in cvv]) if m in cmm else df)

    if v.get("escalar"):  # prueba de estrés: drift simulado (variables multiplicadas por un factor en los meses indicados)
        ev, em, fac = set(v["escalar"]["vars"]), set(v["escalar"]["meses"]), v["escalar"].get("factor", 0.5)
        steps.append(lambda df, m: df.with_columns([(pl.col(c) * fac).cast(pl.Float32) for c in df.columns if c in ev])
                     if m in em else df)

    path = str(v.get("frames", cfg["frames"])) + ("_rank" if v.get("rank") else "")
    raw = FrameStore(path, max_cached=4)   # frames sin transformar (vecinos para arrastrar / interpolar)
    holder = {}

    def vecino(m, cols):
        return raw.get(m).select(ID, *[c for c in cols if c in raw.get(m).columns]) if raw.has(m) else None

    if v.get("arrastrar"):   # variables rotas del mes: se reemplazan por el valor del cliente en m-1 (en vez de NA)
        av, am = list(v["arrastrar"]["vars"]), set(v["arrastrar"]["meses"])

        def arr(df, m):
            if m not in am:
                return df
            cols = [c for c in av if c in df.columns]
            pv = vecino(add_months(m, -1), cols)
            if pv is None:
                return df
            pv = pv.rename({c: f"{c}__p" for c in cols if c in pv.columns})
            df = df.join(pv, on=ID, how="left")
            return df.with_columns([pl.col(f"{c}__p").cast(pl.Float32).alias(c) for c in cols if f"{c}__p" in df.columns]
                                   ).drop([f"{c}__p" for c in cols if f"{c}__p" in df.columns])
        steps.append(arr)

    if v.get("interpolar"):   # meses de ENTRENAMIENTO con variables rotas: promedio de m-1 y m+1 del cliente
        import json as _json
        from .fe_month import derivadas_rotas
        bj = {int(k): x for k, x in _json.loads(Path(cfg["broken_json"]).read_text()).items()}

        def itp(df, m):
            lim = holder.get("T")
            rot = bj.get(m, [])
            if not rot or lim is None or m >= lim:     # el mes a predecir no tiene m+1 conocido: no se toca
                return df
            cols = [c for c in set(rot) | set(derivadas_rotas(rot)) if c in df.columns]
            a, b = vecino(add_months(m, -1), cols), vecino(add_months(m, 1), cols)
            if a is None and b is None:
                return df
            parts = [x.rename({c: f"{c}__{k}" for c in cols if c in x.columns}) for k, x in (("a", a), ("b", b)) if x is not None]
            for x in parts:
                df = df.join(x, on=ID, how="left")
            ex = [pl.mean_horizontal([pl.col(f"{c}__{k}") for k in ("a", "b") if f"{c}__{k}" in df.columns]).cast(pl.Float32).alias(c)
                  for c in cols]
            return df.with_columns(ex).drop([x for x in df.columns if x.endswith(("__a", "__b"))])
        steps.append(itp)

    def tr(df, m):
        for f in steps:
            df = f(df, m)
        return df
    st = FrameStore(path, transform=tr if steps else None)
    st._limite = holder   # run_fold fija el mes a predecir (interpolar sólo usa meses anteriores)
    return st


def psi_cols(store, cols, train, T, thr, bins=10, n=60_000) -> list[str]:
    """Variables con PSI > thr entre los meses de entrenamiento (juntos) y el mes a predecir. No usa clases."""
    rng = np.random.default_rng(T)
    tr = pl.concat([store.get(m).select(cols) for m in train])
    tr = tr.sample(min(n, tr.height), seed=int(rng.integers(1e9)))
    te = store.get(T).select(cols)
    te = te.sample(min(n, te.height), seed=int(rng.integers(1e9)))
    out = []
    for c in cols:
        a, b = tr[c].cast(pl.Float64).to_numpy(), te[c].cast(pl.Float64).to_numpy()
        an, bn = np.isnan(a), np.isnan(b)
        qs = np.unique(np.nanquantile(a, np.linspace(0, 1, bins + 1)[1:-1])) if (~an).any() else np.array([])
        ha = np.bincount(np.searchsorted(qs, a[~an], side="right"), minlength=len(qs) + 1)
        hb = np.bincount(np.searchsorted(qs, b[~bn], side="right"), minlength=len(qs) + 1)
        pa = np.append(ha, an.sum()) / len(a) + 1e-4
        pb = np.append(hb, bn.sum()) / len(b) + 1e-4
        if float(((pb - pa) * np.log(pb / pa)).sum()) > thr:
            out.append(c)
    return out


class ScoreLags:
    """Puntaje fuera de muestra del cliente en m-k (de folds ya corridas: el fold m usa sólo meses <= m-2,
    así que el puntaje de m-1 se conoce al predecir m). Agrega score_lag{k}."""

    def __init__(self, dirs: list[str], lags=(1, 2), agregados: bool = False, faltantes: bool = False):
        """agregados: historia acumulada del riesgo (media y máximo de los lags, meses en el 5 % de mayor riesgo).
        faltantes: si no hay puntaje de un mes (comienzo de la historia), las columnas quedan en NA en vez de error."""
        self.dirs, self.lags, self._c = [Path(d) for d in dirs], tuple(lags), {}
        self.agregados, self.faltantes = agregados, faltantes

    def score(self, m: int) -> pl.DataFrame | None:
        if m not in self._c:
            f = next((d / f"fold_{m}.parquet" for d in self.dirs if (d / f"fold_{m}.parquet").exists()), None)
            if f is None:
                self._c[m] = None
            else:
                df = pl.read_parquet(f)
                cols = [c for c in df.columns if c.startswith("r_") and c != "r_timing"]
                d = df.select(ID, pl.mean_horizontal(cols).cast(pl.Float32).alias("s"))
                self._c[m] = d.with_columns((pl.col("s") >= pl.col("s").quantile(0.95)).cast(pl.Float32).alias("alto"))
        return self._c[m]

    def missing(self, months) -> list[int]:
        if self.faltantes:
            return []
        return sorted({add_months(m, -k) for m in months for k in self.lags if self.score(add_months(m, -k)) is None})

    def cols(self) -> list[str]:
        """score_lag{k} y, con más de un lag, score_delta{k} = lag1 - lag k (cambio de riesgo en k-1 meses)."""
        ag = ["score_media", "score_max", "score_meses_alto"] if self.agregados else []
        return [f"score_lag{k}" for k in self.lags] + [f"score_delta{k}" for k in self.lags[1:]] + ag

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        for k in self.lags:
            sc = self.score(add_months(m, -k))
            if sc is None:
                sub = sub.with_columns(pl.lit(None, pl.Float32).alias(f"score_lag{k}"), pl.lit(None, pl.Float32).alias(f"_alto{k}"))
            else:
                sub = sub.join(sc.rename({"s": f"score_lag{k}", "alto": f"_alto{k}"}), on=ID, how="left")
        k1 = f"score_lag{self.lags[0]}"
        sub = sub.with_columns([(pl.col(k1) - pl.col(f"score_lag{k}")).alias(f"score_delta{k}") for k in self.lags[1:]])
        if self.agregados:   # riesgo acumulado: bajas que tardan en manifestarse suelen venir con riesgo alto sostenido
            L = [pl.col(f"score_lag{k}") for k in self.lags]
            sub = sub.with_columns(pl.mean_horizontal(L).cast(pl.Float32).alias("score_media"),
                                   pl.max_horizontal(L).cast(pl.Float32).alias("score_max"),
                                   pl.sum_horizontal([pl.col(f"_alto{k}") for k in self.lags]).cast(pl.Float32).alias("score_meses_alto"))
        return sub.drop([f"_alto{k}" for k in self.lags])


class HistShape:
    """Forma de la serie de `n` meses (m-n+1..m) de variables clave: media, desvío, pendiente,
    último - máximo y meses en cero. Agrega h6_<var>_<stat>."""
    STATS = ("media", "desvio", "pendiente", "ult_menos_max", "meses_cero")

    def __init__(self, store, vars_, n=6):
        self.store, self.vars, self.n = store, list(vars_), n

    def cols(self) -> list[str]:
        return [f"h6_{c}_{s}" for c in self.vars for s in self.STATS]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        H = sub.select(ID, *self.vars)
        for k in range(1, self.n):
            mm = add_months(m, -k)
            if self.store.has(mm):
                H = H.join(self.store.get(mm).select(ID, *[pl.col(c).alias(f"{c}__{k}") for c in self.vars]), on=ID, how="left")
        new = {}
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            for c in self.vars:
                cols = [f"{c}__{k}" for k in range(self.n - 1, 0, -1) if f"{c}__{k}" in H.columns] + [c]
                M = H.select(cols).to_numpy().astype(np.float64)
                tt = np.arange(M.shape[1], dtype=np.float64)
                tc = tt - tt.mean()
                ok = ~np.isnan(M)
                mu = np.nanmean(M, 1)
                new[f"h6_{c}_media"] = mu
                new[f"h6_{c}_desvio"] = np.nanstd(M, 1)
                new[f"h6_{c}_pendiente"] = np.nansum((M - mu[:, None]) * tc, 1) / np.maximum((ok * tc ** 2).sum(1), 1e-9)
                new[f"h6_{c}_ult_menos_max"] = M[:, -1] - np.nanmax(M, 1)
                new[f"h6_{c}_meses_cero"] = (M == 0).sum(1).astype(np.float64)
        return sub.with_columns([pl.Series(k, x.astype(np.float32)) for k, x in new.items()])


def key_vars(cfg: dict, k: int = 30) -> list[str]:
    A = pl.read_csv(Path(cfg.get("eda", "../eda_c02")) / "auc_univariado.csv")
    bad = {"internet", "tmobile_app", "cmobile_app_trx"}
    return [x for x in A.drop_nulls("fuerza")["var"].to_list() if x not in bad and x not in STATIC][:k]


def false_exits(store, m: int, T: int) -> set:
    """Clientes de m etiquetados como baja que reaparecen en la base hasta el mes T (inclusive): etiqueta falsa."""
    def ids(a, b):
        s = set()
        for mm in range(0, 60):
            x = add_months(a, mm)
            if x > b:
                break
            if store.has(x):
                s |= set(pl.read_parquet(store.path / f"{x}.parquet", columns=[ID])[ID].to_list())
        return s
    return dict(b1=ids(add_months(m, 2), T), b2=ids(add_months(m, 3), T))


# --------------------------------------------------------------------------- #
# entrenamiento y predicción de una fold
# --------------------------------------------------------------------------- #
def rank01(x: np.ndarray) -> np.ndarray:
    return pl.Series(x).rank("average").to_numpy() / len(x)


def phase_cols(m: int, n: int, fases) -> np.ndarray:
    """Fase del calendario del mes m: (mes-1) mod p, una columna por período p (mes = 1..12)."""
    if not fases:
        return np.empty((n, 0), np.float32)
    return np.tile(np.array([(m % 100 - 1) % q for q in fases], np.float32), (n, 1))


SEGMENTS = {"sueldo": lambda fr: (pl.col("mpayroll").fill_null(0) > 0)}


def train_union(store, train, inter, seed, ratio, lag_cols, lags, order, fases=(), drop_false=None, extra=None,
                segment=None, mask_p: float = 0.0, b1x=None) -> dict:
    """Filas candidatas de todos los miembros (con sus features), para una semilla.
    b1x(fr, m) -> máscara booleana: BAJA+1 de los meses de entrenamiento que el miembro base NO usa como negativos."""
    X, cls, u, is_inter, bx = [], [], [], [], []
    for m, flag in [(t, False) for t in train] + [(t, True) for t in inter]:
        fr = store.get(m)
        if segment:
            fr = fr.filter(SEGMENTS[segment](fr))
        uu = np.random.default_rng([seed, m]).random(fr.height)
        known_pos = (fr[TARGET] == "BAJA+1") if flag else fr[TARGET].is_in(["BAJA+1", "BAJA+2"])
        keep = known_pos.fill_null(False).to_numpy() | (uu < ratio)
        if drop_false is not None and not flag and m in drop_false:
            fx, idv = drop_false[m], fr[ID]
            bad = ((fr[TARGET] == "BAJA+1").fill_null(False) & idv.is_in(list(fx["b1"]))) | \
                  ((fr[TARGET] == "BAJA+2").fill_null(False) & idv.is_in(list(fx["b2"])))
            keep &= ~bad.to_numpy()
        if b1x is not None and not flag:
            fr = fr.with_columns(pl.Series("_b1x", np.asarray(b1x(fr, m), bool)))
        sub = fe.with_history(fr.filter(pl.Series(keep)), m, store, lag_cols, lags)
        if extra is not None:
            sub = extra(sub, m)
        if mask_p:   # entrenamiento robusto: en cada mes, una fracción de variables "se rompe" (valor y deltas en NA)
            rr = np.random.default_rng([seed, m, 99])
            rot = [c for c in lag_cols if rr.random() < mask_p]
            nul = [c for c in sub.columns if c in rot or any(c == f"{r}_delta{k}" for r in rot for k in lags)]
            sub = sub.with_columns([pl.lit(None, pl.Float32).alias(c) for c in nul])
        X.append(np.hstack([sub.select(order).to_numpy().astype(np.float32, copy=False), phase_cols(m, sub.height, fases)]))
        cls.append(np.array(sub[TARGET].fill_null("NA").to_list(), dtype="<U8"))
        u.append(uu[keep])
        is_inter.append(np.full(sub.height, flag))
        bx.append(((sub[TARGET] != "BAJA+2").fill_null(True) & sub["_b1x"]).to_numpy() if "_b1x" in sub.columns
                  else np.zeros(sub.height, bool))
    return dict(X=np.vstack(X), cls=np.concatenate(cls), u=np.concatenate(u), inter=np.concatenate(is_inter),
                b1x=np.concatenate(bx))


def baja3_matrix(store, T, seed, ratio, lag_cols, lags, order, extra, opt, months=None):
    """Miembro BAJA+3: clientes que siguen 2 meses y se van al tercero (CONTINUA en t y BAJA+2 en t+1).
    Las clases ternarias los cuentan como CONTINUA: es el punto ciego de las categorías. En T sólo se conoce
    para t <= T-3, así que se entrena con T-3-n+1..T-3. opt: {n_train: 3, incluir_b2: false}."""
    n = opt.get("n_train", 3) if isinstance(opt, dict) else 3
    both = isinstance(opt, dict) and opt.get("incluir_b2", False)
    need = max(lags, default=0)
    months = months if months is not None else [add_months(T, -3 - i) for i in range(n)][::-1]
    months = [t for t in months if store.has(t) and store.has(add_months(t, 1)) and store.has(add_months(t, -need))]
    X, Y = [], []
    for m in months:
        fr = store.get(m)
        nxt = store.get(add_months(m, 1)).select(ID, pl.col(TARGET).alias("_t1"))
        j = fr.select(ID, TARGET).join(nxt, on=ID, how="left")
        b3 = ((j[TARGET] == "CONTINUA") & (j["_t1"] == "BAJA+2")).fill_null(False).to_numpy()
        pos = b3 | ((j[TARGET] == "BAJA+2").fill_null(False).to_numpy() if both else False)
        # BAJA+1 / BAJA+2 del mes quedan fuera si no son positivos (no son "se queda")
        other = j[TARGET].is_in(["BAJA+1", "BAJA+2"]).fill_null(False).to_numpy() & ~pos
        uu = np.random.default_rng([seed, m, 3]).random(fr.height)
        keep = (pos | (uu < ratio)) & ~other
        sub = fe.with_history(fr.filter(pl.Series(keep)), m, store, lag_cols, lags)
        if extra is not None:
            sub = extra(sub, m)
        X.append(sub.select(order).to_numpy().astype(np.float32, copy=False))
        Y.append(pos[keep].astype(np.int8))
    return np.vstack(X), np.concatenate(Y)


def b1x_rule(cfg: dict, v: dict, T: int | None = None, store=None):
    """Filas de los meses de entrenamiento que el miembro base NO usa como negativos (ruido de etiqueta):
    v["b1_descartar"]: BAJA+1 que se confunden con BAJA+2 — "todas" · "inactivas" (ctrx_quarter <= 20 y
      mcuentas_saldo <= 1000) · {"confusas": q, "s0_dir": dir o lista} (puntaje fuera de muestra S0 en el q superior).
    v["b3_descartar"]: true → CONTINUA de m que son BAJA+2 en m+1 (se van al tercer mes). Sólo en meses m <= T-3,
      los únicos en que esa etiqueta ya se conoce al predecir T (sin fuga)."""
    r, r3 = v.get("b1_descartar"), v.get("b3_descartar")
    if not r and not r3:
        return None
    b1 = lambda fr: (fr[TARGET] == "BAJA+1").fill_null(False).to_numpy()
    if not r:
        f1 = None
    elif r == "todas":
        f1 = lambda fr, m: b1(fr)
    elif r == "inactivas":
        f1 = lambda fr, m: b1(fr) & fr.select(((pl.col("ctrx_quarter") <= 20) & (pl.col("mcuentas_saldo") <= 1000))
                                              .fill_null(False)).to_series().to_numpy()
    elif isinstance(r, dict) and "confusas" in r:
        q, dirs = r["confusas"], r.get("s0_dir", "../exp19/S0")
        dirs = [Path(x) for x in (dirs if isinstance(dirs, list) else [dirs])]

        def f1(fr, m):
            sf = next((d / f"fold_{m}.parquet" for d in dirs if (d / f"fold_{m}.parquet").exists()), None)
            if sf is None:
                raise RuntimeError(f"falta el puntaje fuera de muestra de {m} (S0) en {dirs} para b1_descartar confusas")
            sc = pl.read_parquet(sf)
            sc = sc.select(ID, pl.mean_horizontal([c for c in sc.columns if c.startswith("r_")]).alias("_s"))
            j = fr.select(ID).join(sc, on=ID, how="left")["_s"].fill_null(0).to_numpy()
            return b1(fr) & (j >= np.quantile(j, 1 - q))
    else:
        raise ValueError(f"b1_descartar desconocido: {r}")

    def f3(fr, m):
        if T is None or m > add_months(T, -3) or store is None or not store.has(add_months(m, 1)):
            return np.zeros(fr.height, bool)
        nxt = store.get(add_months(m, 1)).select(ID, pl.col(TARGET).alias("_t1"))
        j = fr.select(ID, TARGET).join(nxt, on=ID, how="left")
        return ((j[TARGET] == "CONTINUA") & (j["_t1"] == "BAJA+2")).fill_null(False).to_numpy()

    def f(fr, m):
        out = np.zeros(fr.height, bool)
        if f1 is not None:
            out |= f1(fr, m)
        if r3:
            out |= f3(fr, m)
        return out
    return f


def member_matrix(U: dict, positive: list[str], use_inter: bool, ratio: float, name: str = ""):
    cls, u, inter = U["cls"], U["u"], U["inter"]
    if name == "timing":
        keep = ~inter & np.isin(cls, ["BAJA+1", "BAJA+2"])
        return U["X"][keep], (cls[keep] == "BAJA+2").astype(np.int8)
    y = np.isin(cls, positive) & ~inter
    if use_inter and "BAJA+1" in positive:
        y = y | ((cls == "BAJA+1") & inter)     # en el mes intermedio sólo cuenta la BAJA+1
    valid = np.ones(len(cls), bool) if use_inter else ~inter
    keep = valid & (y | (u < ratio))
    if name == "base" and "b1x" in U:   # BAJA+1 descartadas como negativos (se confunden con BAJA+2)
        keep &= ~U["b1x"]
    return U["X"][keep], y[keep].astype(np.int8)


def predict_chunks(mdl, X: np.ndarray, size: int = 40_000) -> np.ndarray:
    return np.concatenate([mdl.predict(X[i:i + size]) for i in range(0, len(X), size)])


def canary_select(store, train, inter, seeds, ratio, lag_cols, lags, order, fases, drop_false, extra,
                  params, rounds, opt) -> np.ndarray:
    """Canaritos: se agregan `n` columnas de ruido y se entrena el miembro base con `seeds` semillas.
    Una variable se queda si en al menos `min_votes` semillas su importancia (gain) supera el percentil
    `q` de la importancia de los canaritos. Devuelve los índices de columnas que se conservan."""
    n, q = opt.get("n", 50), opt.get("q", 0.9)
    use = seeds[: opt.get("seeds", 1)]
    votes = None
    for sd in use:
        U = train_union(store, train, inter, sd, ratio, lag_cols, lags, order, fases, drop_false, extra)
        X, y = member_matrix(U, ["BAJA+2"], False, ratio, "base")
        rng = np.random.default_rng(sd)
        Xc = np.hstack([X, rng.random((X.shape[0], n), dtype=np.float32)])
        mdl = lgb.train({**params, "seed": sd}, lgb.Dataset(Xc, label=y), num_boost_round=rounds)
        imp = mdl.feature_importance("gain")
        ok = imp[: X.shape[1]] > np.quantile(imp[X.shape[1]:], q)
        votes = ok.astype(int) if votes is None else votes + ok
        del U, X, Xc
    keep = np.flatnonzero(votes >= opt.get("min_votes", 1))
    return keep


def fold_importance(cfg, v, T, store, train, inter, seeds, ratio, lag_cols, lags, order, fases, drop_false, extra,
                    params, rounds) -> dict:
    """Importancia (gain) de cada columna, con el miembro base entrenado SOLO con los meses de entrenamiento
    del fold y `imp_seeds` semillas. Se guarda en <out>/_imp/fold_T.json para reusarla entre variantes."""
    import json
    f = Path(cfg["out"]) / "_imp" / f"fold_{T}.json"
    if f.exists():
        d = json.loads(f.read_text())
        if d["order"] == order:
            return dict(zip(d["order"], d["gain"]))
    gain = np.zeros(len(order))
    for sd in seeds[: v.get("imp_seeds", 2)]:
        U = train_union(store, train, inter, sd, ratio, lag_cols, lags, order, fases, drop_false, extra)
        X, y = member_matrix(U, ["BAJA+2"], False, ratio, "base")
        mdl = lgb.train({**params, "seed": sd}, lgb.Dataset(X, label=y), num_boost_round=rounds)
        gain += mdl.feature_importance("gain")[: len(order)]
        del U, X
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"order": order, "gain": gain.tolist()}))
    return dict(zip(order, gain.tolist()))


def run_fold(cfg: dict, v: dict, T: int, store: FrameStore) -> pl.DataFrame:
    if hasattr(store, "_limite") and store._limite.get("T") != T:   # interpolación: depende del fold
        store._limite["T"] = T
        store._c.clear()
    ratio, lags = v.get("undersample", cfg["undersample"]), tuple(v.get("lags", [1, 2]))
    L, need = add_months(T, -2), max(lags, default=0)
    train = [add_months(L, -i) for i in range(v["n_train"])][::-1]
    train = [t for t in train if store.has(t) and store.has(add_months(t, -need))]
    inter = [t for t in [add_months(T, -1)] if store.has(add_months(t, -need))]
    if v.get("excluir"):   # meses con etiquetas anómalas (cuarentena): se saltean y se completa con meses anteriores
        ex = set(v["excluir"])
        cand = [add_months(L, -i) for i in range(24)]
        train = [t for t in cand if t not in ex and store.has(t) and store.has(add_months(t, -need))][:v["n_train"]][::-1]
        inter = [t for t in inter if t not in ex]
    if v.get("train_fijo"):   # modelo congelado: siempre los mismos meses de entrenamiento, se aplica a cualquier T
        train, inter = list(v["train_fijo"]), list(v.get("inter_fijo", []))
    base_cols = store.base_cols(T)
    if not v.get("dominio", True):
        base_cols = [c for c in base_cols if c not in DOMAIN]
    base_cols = [c for c in base_cols if c not in v.get("drop", [])]
    dropped_T = []
    if v.get("drop_broken_T"):
        import json
        bj = json.loads(Path(cfg["broken_json"]).read_text())
        dropped_T = bj.get(str(T), [])
        base_cols = [c for c in base_cols if c not in dropped_T]
    drifted = psi_cols(store, [c for c in base_cols if c not in STATIC], train, T, v["drift_psi"]) if v.get("drift_psi") else []
    base_cols = [c for c in base_cols if c not in drifted]
    lag_cols = [c for c in base_cols if c not in STATIC]
    order = fe.feature_order(base_cols, lag_cols, lags)
    extras = []
    if v.get("score_lag"):
        sl = ScoreLags(v["score_lag"]["dirs"], v["score_lag"].get("lags", [1, 2]), v["score_lag"].get("agregados", False),
                       v["score_lag"].get("faltantes", False))
        miss = sl.missing(train + inter + [T])
        if miss:
            raise RuntimeError(f"faltan puntajes fuera de muestra de los meses {miss}: correr antes el puntuador")
        extras.append(sl)
        order = order + sl.cols()
    if v.get("hist6"):
        kv = [x for x in key_vars(cfg, v["hist6"].get("vars", 30)) if x not in dropped_T and x not in v.get("drop", [])]
        hs = HistShape(store, kv, v["hist6"].get("n", 6))
        extras.append(hs)
        order = order + hs.cols()
    from . import extras as ex
    if v.get("vel"):
        vs = ex.VelShape(store, [x for x in ex.VEL_VARS if x not in dropped_T])
        extras.append(vs)
        order = order + vs.cols()
    if v.get("bal"):
        bs = ex.BalanceFeats(store)
        extras.append(bs)
        order = order + bs.cols()
    if v.get("fechas"):
        ff = ex.FechaFeats(store, cfg["data_dir"] if "data_dir" in cfg else str(Path(cfg["frames"]).parent / "data"))
        extras.append(ff)
        order = order + ff.cols()
    if v.get("cierres"):
        cf = ex.CierreFeats(cfg["data_dir"] if "data_dir" in cfg else str(Path(cfg["frames"]).parent / "data"))
        extras.append(cf)
        order = order + cf.cols()
    if v.get("ratios6") and v.get("hist6"):   # después de HistShape (usa sus medias)
        r6 = ex.Ratio6([x for x in hs.vars if x in base_cols])
        extras.append(r6)
        order = order + r6.cols()
    if v.get("perfil"):
        pf = ex.ProfileFeats(store, train, k=v["perfil"].get("k", 8) if isinstance(v["perfil"], dict) else 8)
        extras.append(pf)
        order = order + pf.cols()
        if v.get("_ck"):
            pf.describe().write_csv(v["_ck"] + ".perfiles.csv")

    def extra(sub, m):
        for e in extras:
            sub = e(sub, m)
        return sub
    if not extras:
        extra = None  # noqa: F811
    members = [m for m in MEMBERS if m[0] in v.get("members", [x[0] for x in MEMBERS[:3]])]
    off = v.get("seed_offset", 0)
    seeds = cfg["seeds"][off: off + v.get("seeds", 3)]
    params = {**cfg["params"], **v.get("params", {}), "objective": "binary", "verbosity": -1, "force_row_wise": True,
              "num_threads": cfg.get("threads", 2)}
    rounds = v.get("rounds", cfg.get("rounds", 275))

    drop_false = {m: false_exits(store, m, T) for m in train} if v.get("sin_bajas_falsas") else None
    fases = tuple(v.get("fases", []))
    sel_names = None
    if v.get("imp_top") or v.get("lag_top"):
        imp = fold_importance(cfg, v, T, store, train, inter, seeds, ratio, lag_cols, lags, order, fases, drop_false,
                              extra, params, rounds)
        if v.get("lag_top"):       # lags y deltas sólo para las variables base más importantes (suma de sus columnas)
            agg = {c: imp.get(c, 0) + sum(imp.get(f"{c}_{t}{k}", 0) for k in lags for t in ("lag", "delta")) for c in lag_cols}
            lag_cols = sorted(lag_cols, key=lambda c: -agg[c])[: v["lag_top"]]
            order = fe.feature_order(base_cols, lag_cols, lags) + [c for c in order if c.startswith("score_")]
        if v.get("imp_top"):
            sel_names = set(sorted(imp, key=lambda c: -imp[c])[: v["imp_top"]])
    if v.get("_solo_orden"):   # sólo los nombres de las variables (para la importancia en el panel)
        return None, dict(order=list(order) + [f"fase_{f}" for f in fases])
    fr = store.get(T)
    XTdf = fe.with_history(fr, T, store, lag_cols, lags)
    if extra is not None:
        XTdf = extra(XTdf, T)
    XT = np.hstack([XTdf.select(order).to_numpy().astype(np.float32, copy=False),
                    phase_cols(T, fr.height, fases)])
    sel = None
    if sel_names is not None:
        sel = np.array([i for i, c in enumerate(order) if c in sel_names])
        XT = XT[:, sel]
    if v.get("canaritos"):
        sel = canary_select(store, train, inter, seeds, ratio, lag_cols, lags, order, fases, drop_false, extra,
                            params, rounds, v["canaritos"])
        XT = XT[:, sel]
    ranks = {m[0]: np.zeros(fr.height) for m in members}
    pbase = np.zeros(fr.height)
    probs = {m[0]: np.zeros(fr.height) for m in members}
    # Acumuladores reanudables: con muchas semillas un fold no entra en una tanda; se guarda el progreso
    # después de cada semilla en <fold>.ck.npz y se retoma en la próxima corrida.
    ck = Path(v["_ck"] + ".npz") if v.get("_ck") else None
    deadline = v.get("_deadline")
    yT = (fr[TARGET] == "BAJA+2").fill_null(False).to_numpy()
    G, C = cfg["business"]["gain"], cfg["business"]["cost"]
    from .utils import meseta_value
    mspec = cfg.get("ladder_meseta")
    done, per_seed, per_k35 = [], [], []
    if ck is not None and ck.exists():
        try:
            with np.load(ck) as z:      # cerrar el archivo: en Windows un archivo abierto no se puede reemplazar
                done, per_seed = [int(x) for x in z["done"]], z["per_seed"].tolist()
                per_k35 = z["per_k35"].tolist() if "per_k35" in z.files else []
                for m in members:
                    ranks[m[0]], probs[m[0]] = z[f"r_{m[0]}"].copy(), z[f"p_{m[0]}"].copy()
                if v.get("baja3") and "r_baja3" in z.files:
                    ranks["baja3"], probs["baja3"] = z["r_baja3"].copy(), np.zeros(fr.height)
                pbase = z["pbase"].copy()
        except Exception as e:  # checkpoint cortado a mitad de escritura: se arranca el fold de cero
            print(f"  [aviso] checkpoint ilegible ({e.__class__.__name__}); el fold {T} arranca de cero", flush=True)
            done, per_seed, per_k35 = [], [], []
    for seed in seeds:
        if seed in done:
            continue
        if deadline is not None and time.time() > deadline:
            return None, dict(fold=T, seeds_done=len(done), seeds_total=len(seeds))
        mdir = (Path(v["_modelos"]) if v.get("_modelos") else Path(v.get("_mdir") or Path(v["_ck"]).parent / "modelos")) \
            if v.get("train_fijo") and (v.get("_ck") or v.get("_modelos")) else None
        need_files = [f"{n_}_{seed}.txt" for n_, _, _ in members] + ([f"baja3_{seed}.txt"] if v.get("baja3") else [])
        cached = mdir is not None and all((mdir / f).exists() for f in need_files)
        if mdir is not None and not cached and v.get("_solo_cargar"):
            raise RuntimeError(f"faltan modelos entrenados en {mdir}: correr antes `python -m churn.prod entrenar`")
        U = None if cached else train_union(store, train, inter, seed, ratio, lag_cols, lags, order, fases, drop_false,
                                            extra, v.get("segmento"), v.get("robusto_p", 0.0), b1x_rule(cfg, v, T, store))
        if U is not None and sel is not None:
            U["X"] = U["X"][:, sel]
        seed_rank = np.zeros(fr.height)
        for name, positive, use_inter in members:
            if cached or (mdir is not None and (mdir / f"{name}_{seed}.txt").exists()):   # ya entrenado: se carga
                mdl = lgb.Booster(model_file=str(mdir / f"{name}_{seed}.txt"))
            else:
                if mdir is not None and deadline is not None and time.time() > deadline + 30:
                    return None, dict(fold=T, seeds_done=len(done), seeds_total=len(seeds))
                X, y = member_matrix(U, positive, use_inter, ratio, name)
                mdl = lgb.train({**params, "seed": seed}, lgb.Dataset(X, label=y), num_boost_round=rounds)
                if mdir is not None:
                    mdir.mkdir(parents=True, exist_ok=True)
                    mdl.save_model(str(mdir / f"{name}_{seed}.txt"))
            p = predict_chunks(mdl, XT)
            r = rank01(p)
            ranks[name] = ranks[name] + r
            probs[name] = probs[name] + p
            seed_rank += r / len(members)
            if name == "base":
                pbase = pbase + p
        del U
        if v.get("baja3"):
            if cached or (mdir is not None and (mdir / f"baja3_{seed}.txt").exists()):
                mdl = lgb.Booster(model_file=str(mdir / f"baja3_{seed}.txt"))
            else:
                b3m = None
                if v.get("train_fijo"):   # congelado: meses fijos cuya BAJA+3 se conoce (t+1 con BAJA+2)
                    b3m = [t for t in v["train_fijo"] if add_months(t, 1) <= max(v["train_fijo"])]
                X3, y3 = baja3_matrix(store, T, seed, ratio, lag_cols, lags, order, extra, v["baja3"], months=b3m)
                if sel is not None:
                    X3 = X3[:, sel]
                mdl = lgb.train({**params, "seed": seed}, lgb.Dataset(X3, label=y3), num_boost_round=rounds)
                if mdir is not None:
                    mdir.mkdir(parents=True, exist_ok=True)
                    mdl.save_model(str(mdir / f"baja3_{seed}.txt"))
            r = rank01(predict_chunks(mdl, XT))
            ranks["baja3"] = ranks.get("baja3", np.zeros(fr.height)) + r
            probs.setdefault("baja3", np.zeros(fr.height))
            seed_rank = (seed_rank * len(members) + r) / (len(members) + 1)
        cv = np.cumsum(np.where(yT[np.argsort(-seed_rank, kind="stable")], G, -C))
        per_seed.append(meseta_value(cv, mspec))
        per_k35.append(float(cv[max(1, round(0.035 * len(cv))) - 1] / 1e6))   # ganancia con K = 3,5 % de la cartera
        done.append(seed)
        if ck is not None and len(seeds) > 1:
            tmp = ck.with_name(ck.stem + ".tmp.npz")      # escritura atómica: si se corta, el checkpoint anterior queda sano
            np.savez(tmp, done=np.array(done), per_seed=np.array(per_seed), per_k35=np.array(per_k35), pbase=pbase,
                     **{f"r_{k}": r_ for k, r_ in ranks.items()}, **{f"p_{m[0]}": probs[m[0]] for m in members})
            import os
            os.replace(tmp, ck)
    n = len(seeds)
    ranks = {k: r / n for k, r in ranks.items()}
    probs = {k: p / n for k, p in probs.items()}
    pbase = pbase / n
    if v.get("_ck"):
        import json
        Path(v["_ck"] + ".seeds.json").write_text(json.dumps({"seeds": done, "meseta_por_semilla": per_seed, "k35_por_semilla": per_k35}))
    out = pl.DataFrame({ID: fr[ID], "y": (fr[TARGET] == "BAJA+2").fill_null(False).cast(pl.Int8),
                        "p_base": pbase, **{f"r_{k}": r for k, r in ranks.items()},
                        **{f"p_{k}": pl.Series(p).cast(pl.Float32) for k, p in probs.items() if k != "base"}})
    meta = dict(fold=T, train=train, inter=inter, features=len(order) + len(fases) if sel is None else int(len(sel)), drifted=drifted)
    meta["order"] = list(order) + [f"fase_{f}" for f in fases] if sel is None else [order[i] for i in sel if i < len(order)]
    return out, meta


# --------------------------------------------------------------------------- #
# evaluación
# --------------------------------------------------------------------------- #
def gain_curve(y: np.ndarray, s: np.ndarray, gain: float, cost: float) -> np.ndarray:
    o = np.argsort(-s, kind="stable")
    return np.cumsum(np.where(y[o] == 1, gain, -cost))


def eval_fold(df: pl.DataFrame, cfg: dict) -> dict:
    """Con business.ref_clients el rango de K, K fijo y la meseta se escalan por clientes del mes
    (útil si la cartera cambia de tamaño: en 2019 había 124 mil clientes y en 2021, 165 mil)."""
    b = cfg["business"]
    n = df.height
    sc = n / b["ref_clients"] if b.get("ref_clients") else 1.0
    lo, hi = (max(1, round(x * sc)) for x in b["k_range"])
    k_fixed = round(b["k_fixed"] * sc)
    m0, m1, step = b["meseta"]
    mes_ks = range(round(m0 * sc), round(m1 * sc) + 1, max(1, round(step * sc)))
    y = df["y"].to_numpy()
    p = df["p_base"].to_numpy()
    beta = cfg["undersample"]
    k0 = int((p / (p + (1 - p) / beta) > b["prob_threshold"]).sum())
    k_rule = int(min(max(round(b["k0_mult"] * k0), lo), hi))
    ranks = {c[2:]: df[c].to_numpy() for c in df.columns if c.startswith("r_")}
    scores = {"base": ranks["base"]}
    if len(ranks) > 1:
        scores["ens"] = np.mean(list(ranks.values()), axis=0)
    out = {"pos": int(y.sum()), "k0": k0, "k_rule": k_rule, "k_range": (lo, hi), "k_fixed": k_fixed}
    for name, s in scores.items():
        cv = gain_curve(y, s, b["gain"], b["cost"])
        k_or = lo + int(np.argmax(cv[lo - 1:hi]))
        out[name] = dict(oracle=cv[k_or - 1], k_oracle=k_or, k_rule=cv[k_rule - 1], fijo=cv[k_fixed - 1],
                         meseta=np.mean([cv[k - 1] for k in mes_ks]), auc=auc(y, s))
    return out


def md_table(rows: list[list], header: list[str]) -> str:
    f = lambda r: "| " + " | ".join(str(x) for x in r) + " |"   # noqa: E731
    return "\n".join([f(header), f(["---"] * len(header))] + [f(r) for r in rows])


def report(cfg: dict, variants: list[str], holdout: bool) -> str:
    out_dir = Path(cfg["out"])
    folds = list(cfg["dev_folds"]) + ([cfg["holdout"]] if holdout else [])
    M = lambda x: f"{x / 1e6:,.1f}"   # noqa: E731
    lines, summary = [f"# Backtest {', '.join(variants)}", ""], []
    for vn in variants:
        rows, per = [], {}
        for T in folds:
            f = out_dir / vn / f"fold_{T}.parquet"
            if not f.exists():
                continue
            e = eval_fold(pl.read_parquet(f), cfg)
            per[T] = e
            tag = f"{T}{' (holdout)' if T == cfg['holdout'] else ''}"
            for name in [k for k in ("base", "ens") if k in e]:
                m = e[name]
                rows.append([tag, name, e["pos"], f"{e['k0']:,} → {e['k_rule']:,} ({e['k_range'][0]:,}–{e['k_range'][1]:,})", M(m["k_rule"]), M(m["fijo"]),
                             M(m["meseta"]), f"{M(m['oracle'])} ({m['k_oracle']:,})", f"{m['auc']:.4f}"])
        lines += [f"## {vn}", "", md_table(rows, ["fold", "puntaje", "positivos", "K0 → K (rango)", "gan. K=1,5·K0 (M)",
                                                   "gan. K fijo (M)", "meseta (M)",
                                                   "óptimo (K)", "AUC"]), ""]
        dev = [T for T in per if T != cfg["holdout"]]
        for name in ("base", "ens"):
            vals = {r: [per[T][name][r] for T in dev if name in per[T]] for r in ("k_rule", "fijo", "meseta", "oracle")}
            if vals["k_rule"]:
                summary.append([vn, name, len(dev), M(np.mean(vals["k_rule"])), M(np.min(vals["k_rule"])),
                                M(np.mean(vals["fijo"])), M(np.mean(vals["meseta"])), M(np.mean(vals["oracle"]))])
    lines += ["## Resumen (folds de desarrollo)", "",
              md_table(summary, ["variante", "puntaje", "folds", "media K=1,5·K0", "peor fold", "media K fijo",
                                 "media meseta", "media óptimo"]), ""]
    text = "\n".join(lines)
    (out_dir / f"report_{'_'.join(variants)}{'_holdout' if holdout else ''}.md").write_text(text, encoding="utf-8")
    return text


# --------------------------------------------------------------------------- #
def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # consola de Windows
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["frames", "run", "report"])
    ap.add_argument("config")
    ap.add_argument("--variant")
    ap.add_argument("--variants")
    ap.add_argument("--rank", action="store_true", help="frames con montos en percentil por mes")
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--folds", help="lista de meses separada por comas (reemplaza dev_folds)")
    ap.add_argument("--max-seconds", type=float, default=140)
    a = ap.parse_args()
    cfg = load_cfg(a.config)

    if a.cmd == "frames":
        done = fe.build_all(cfg["parquet"], str(cfg["frames"]) + ("_rank" if a.rank else ""), cfg.get("quality"),
                            rank=a.rank, max_seconds=a.max_seconds)
        print("frames completos" if done else "[pausa] volvé a correr el mismo comando para continuar")
    elif a.cmd == "run":
        v = cfg["variants"][a.variant]
        store, t0 = store_for(cfg, v), time.perf_counter()
        folds = ([int(x) for x in a.folds.split(",")] if a.folds else list(cfg["dev_folds"])) + ([cfg["holdout"]] if a.holdout else [])
        out_dir = Path(cfg["out"]) / a.variant
        out_dir.mkdir(parents=True, exist_ok=True)
        for T in folds:
            f = out_dir / f"fold_{T}.parquet"
            if f.exists():
                continue
            if time.perf_counter() - t0 > a.max_seconds:
                print("[pausa] volvé a correr el mismo comando para continuar")
                return
            vv = {**v, "_ck": str(out_dir / f"fold_{T}"), "_deadline": time.time() + a.max_seconds - (time.perf_counter() - t0)}
            df, meta = run_fold(cfg, vv, T, store)
            if df is None:
                print(f"[pausa] fold {T}: {meta['seeds_done']}/{meta['seeds_total']} semillas. Volvé a correr el mismo comando")
                return
            df.write_parquet(f)
            print(f"  fold {T}: train={meta['train']} inter={meta['inter']} features={meta['features']} "
                  f"{'drift=' + str(len(meta['drifted'])) + ' ' if meta.get('drifted') else ''}({time.perf_counter() - t0:.0f}s)", flush=True)
        print("folds completas")
    else:
        print(report(cfg, (a.variants or a.variant).split(","), a.holdout))


if __name__ == "__main__":
    main()
