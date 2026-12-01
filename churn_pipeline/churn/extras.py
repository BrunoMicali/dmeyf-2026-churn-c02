"""Variables adicionales para experimentos (se enchufan en backtest.run_fold como `extras`).

Cada clase es un callable (sub, m) -> sub con columnas nuevas, y expone cols(). Sólo usan el mes m y meses
anteriores (nunca etiquetas del futuro). Las que se "ajustan" (ProfileFeats) lo hacen SÓLO con los meses de
entrenamiento del fold.

  VelShape      velocidad de la caída: pendiente de 3 meses, (último - máx) relativo, meses desde el máximo,
                racha de caída, meses desde el último valor positivo (variables clave)
  BalanceFeats  balance de activos y pasivos: depósitos, deudas, posición neta, proporciones; y su cambio mensual
  ProfileFeats  7 puntajes por dimensión (percentiles dentro del mes) + cluster k-means (k=8) + distancias +
                tasa de BAJA+2 del cluster en los meses de entrenamiento
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

from .fe_month import ID, TARGET
from .utils import add_months

c = pl.col

VEL_VARS = ["ctrx_quarter", "mcuentas_saldo", "mcaja_ahorro", "mpayroll", "mpasivos_margen", "consumo_total_tc",
            "trx_total", "chomebanking_transacciones", "ctarjeta_debito_transacciones", "mtarjeta_visa_consumo"]


def _series(store, sub: pl.DataFrame, m: int, vars_: list[str], n: int) -> dict[str, np.ndarray]:
    """Matriz (filas de sub) x (n meses, del más viejo al actual) para cada variable."""
    H = sub.select(ID, *vars_)
    for k in range(1, n):
        mm = add_months(m, -k)
        if store.has(mm):
            H = H.join(store.get(mm).select(ID, *[c(v).alias(f"{v}__{k}") for v in vars_]), on=ID, how="left")
    out = {}
    for v in vars_:
        cols = [f"{v}__{k}" for k in range(n - 1, 0, -1) if f"{v}__{k}" in H.columns] + [v]
        out[v] = H.select(cols).to_numpy().astype(np.float64)
    return out


class VelShape:
    def __init__(self, store, vars_=None, n: int = 6):
        self.store, self.n = store, n
        self.vars = [v for v in (vars_ or VEL_VARS)]

    def cols(self) -> list[str]:
        return [f"vel_{v}_{s}" for v in self.vars for s in ("pend3", "caida_rel", "meses_desde_max", "racha_caida", "meses_desde_pos")]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        vars_ = [v for v in self.vars if v in sub.columns]
        S = _series(self.store, sub, m, vars_, self.n)
        new = {}
        with np.errstate(all="ignore"):
            for v in self.vars:
                if v not in S:
                    for s in ("pend3", "caida_rel", "meses_desde_max", "racha_caida", "meses_desde_pos"):
                        new[f"vel_{v}_{s}"] = np.full(sub.height, np.nan)
                    continue
                M = S[v]
                last3 = M[:, -3:]
                t = np.array([-1.0, 0.0, 1.0])
                ok = ~np.isnan(last3)
                mu = np.nanmean(last3, 1)
                new[f"vel_{v}_pend3"] = np.nansum((last3 - mu[:, None]) * t, 1) / np.maximum((ok * t ** 2).sum(1), 1e-9)
                mx = np.nanmax(M, 1)
                new[f"vel_{v}_caida_rel"] = (M[:, -1] - mx) / (np.abs(mx) + 1.0)
                filled = np.where(np.isnan(M), -np.inf, M)
                new[f"vel_{v}_meses_desde_max"] = (M.shape[1] - 1 - filled.argmax(1)).astype(float)
                dif = np.diff(M, axis=1)
                down = (dif < 0)[:, ::-1]                       # del más reciente hacia atrás
                new[f"vel_{v}_racha_caida"] = np.where(down.all(1), down.shape[1], down.argmin(1)).astype(float)
                pos = (M > 0)[:, ::-1]
                new[f"vel_{v}_meses_desde_pos"] = np.where(pos.any(1), pos.argmax(1), M.shape[1]).astype(float)
        return sub.with_columns([pl.Series(k, x.astype(np.float32)) for k, x in new.items()])


DEP = ["mcuentas_saldo", "mplazo_fijo_pesos", "mplazo_fijo_dolares", "minversion1_pesos", "minversion1_dolares", "minversion2"]
DEU = ["mprestamos_personales", "mprestamos_prendarios", "mprestamos_hipotecarios", "Visa_msaldototal", "Master_msaldototal"]
BAL = ["bal_depositos", "bal_deudas", "bal_posicion_neta", "bal_share_depositos", "bal_margen_total", "bal_share_margen_pasivos"]


def _balance(df: pl.DataFrame) -> pl.DataFrame:
    dep = [x for x in DEP if x in df.columns]
    deu = [x for x in DEU if x in df.columns]
    for x in ("mactivos_margen", "mpasivos_margen"):
        if x not in df.columns:
            df = df.with_columns(pl.lit(None, pl.Float32).alias(x))
    df = df.with_columns(pl.sum_horizontal([c(x).fill_null(0) for x in dep] or [pl.lit(0.0)]).alias("bal_depositos"),
                         pl.sum_horizontal([c(x).fill_null(0) for x in deu] or [pl.lit(0.0)]).alias("bal_deudas"),
                         (c("mactivos_margen") + c("mpasivos_margen")).alias("bal_margen_total"))
    return df.with_columns((c("bal_depositos") - c("bal_deudas")).alias("bal_posicion_neta"),
                           (c("bal_depositos") / (c("bal_depositos").abs() + c("bal_deudas").abs())).alias("bal_share_depositos"),
                           (c("mpasivos_margen") / (c("mactivos_margen").abs() + c("mpasivos_margen").abs())).alias("bal_share_margen_pasivos"))


class BalanceFeats:
    def __init__(self, store):
        self.store = store

    def cols(self) -> list[str]:
        return BAL + [f"{x}_delta1" for x in BAL]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        cur = _balance(sub).select(ID, *BAL)
        pm = add_months(m, -1)
        if self.store.has(pm):
            prev = _balance(self.store.get(pm)).select(ID, *[c(x).alias(f"{x}__p") for x in BAL])
            cur = cur.join(prev, on=ID, how="left").with_columns([(c(x) - c(f"{x}__p")).alias(f"{x}_delta1") for x in BAL])
        else:
            cur = cur.with_columns([pl.lit(None, pl.Float64).alias(f"{x}_delta1") for x in BAL])
        cur = cur.select(ID, *self.cols()).with_columns([c(x).cast(pl.Float32) for x in self.cols()])
        return sub.join(cur, on=ID, how="left")


DIMS = {
    "transaccional": ["ctrx_quarter", "ctarjeta_debito_transacciones", "ctarjeta_visa_transacciones", "catm_trx", "chomebanking_transacciones"],
    "vinculo": ["cproductos", "cpayroll_trx", "ccuenta_debitos_automaticos", "ctarjeta_visa_debitos_automaticos", "cpagomiscuentas"],
    "ahorro": ["mcuentas_saldo", "mcaja_ahorro", "mplazo_fijo_pesos", "mpasivos_margen", "minversion1_pesos"],
    "credito": ["mprestamos_personales", "Visa_msaldototal", "Master_msaldototal", "Visa_mlimitecompra", "Master_mlimitecompra"],
    "riesgo": ["Visa_delinquency", "Master_delinquency", "Visa_status", "Master_status", "cdescubierto_preacordado"],
    "canales": ["chomebanking_transacciones", "ccallcenter_transacciones", "ccajas_transacciones", "catm_trx_other"],
}
DIM_NAMES = list(DIMS) + ["trayectoria"]


class ProfileFeats:
    """Puntajes por dimensión + perfiles k-means ajustados con los meses de entrenamiento del fold."""

    def __init__(self, store, train: list[int], k: int = 8, seed: int = 2019):
        self.store, self.k, self._sc = store, k, {}
        rows = [self.scores(t) for t in train if store.has(t)]
        S = pl.concat([r.join(store.get(t).select(ID, TARGET), on=ID, how="left").with_columns(pl.lit(t).alias("_m"))
                       for r, t in zip(rows, train)])
        X = S.select(DIM_NAMES).fill_null(0.5).to_numpy()
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(X), min(60000, len(X)), replace=False)
        self.C = self._kmeans(X[idx], k, rng)
        lab = self._assign(X)
        y = (S[TARGET] == "BAJA+2").fill_null(False).to_numpy()
        self.rate = np.array([y[lab == j].mean() if (lab == j).any() else y.mean() for j in range(k)])

    @staticmethod
    def _kmeans(X, k, rng, it=25):
        C = X[rng.choice(len(X), 1)]
        for _ in range(1, k):                                   # k-means++
            d = ((X[:, None, :] - C[None]) ** 2).sum(2).min(1)
            C = np.vstack([C, X[rng.choice(len(X), 1, p=d / d.sum())]])
        for _ in range(it):
            lab = ((X[:, None, :] - C[None]) ** 2).sum(2).argmin(1)
            C = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
        return C

    def _assign(self, X):
        out = np.empty(len(X), dtype=int)
        for i in range(0, len(X), 50000):
            out[i:i + 50000] = ((X[i:i + 50000, None, :] - self.C[None]) ** 2).sum(2).argmin(1)
        return out

    def scores(self, m: int) -> pl.DataFrame:
        """Percentil dentro del mes de cada variable, promediado por dimensión. Trayectoria: percentil del cambio
        mensual de transacciones y saldo."""
        if m in self._sc:
            return self._sc[m]
        fr = self.store.get(m)
        n = fr.height
        ex = []
        for d, vs in DIMS.items():
            vs = [v for v in vs if v in fr.columns]
            ex.append(pl.mean_horizontal([(c(v).rank("average") / n) for v in vs]).alias(d) if vs else pl.lit(0.5).alias(d))
        df = fr.select(ID, *ex)
        pm = add_months(m, -1)
        p = None
        if self.store.has(pm):
            p = self.store.get(pm).select(ID, c("ctrx_quarter").alias("_t"), c("mcuentas_saldo").alias("_s")) \
                if {"ctrx_quarter", "mcuentas_saldo"} <= set(fr.columns) else None
        if self.store.has(pm) and p is not None:
            t = fr.select(ID, "ctrx_quarter", "mcuentas_saldo").join(p, on=ID, how="left")
            t = t.with_columns(((c("ctrx_quarter") - c("_t")).rank("average") / n * 0.5 +
                                (c("mcuentas_saldo") - c("_s")).rank("average") / n * 0.5).alias("trayectoria"))
            df = df.join(t.select(ID, "trayectoria"), on=ID, how="left")
        else:
            df = df.with_columns(pl.lit(0.5).alias("trayectoria"))
        self._sc[m] = df.with_columns([c(x).cast(pl.Float32) for x in DIM_NAMES])
        return self._sc[m]

    def cols(self) -> list[str]:
        return [f"dim_{d}" for d in DIM_NAMES] + ["perfil", "perfil_tasa_b2"] + [f"perfil_dist{j}" for j in range(self.k)]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        sc = self.scores(m)
        j = sub.select(ID).join(sc, on=ID, how="left")
        X = j.select(DIM_NAMES).fill_null(0.5).to_numpy()
        lab = self._assign(X)
        D = np.sqrt(((X[:, None, :] - self.C[None]) ** 2).sum(2))
        new = {f"dim_{d}": X[:, i] for i, d in enumerate(DIM_NAMES)}
        new["perfil"] = lab.astype(float)
        new["perfil_tasa_b2"] = self.rate[lab]
        new.update({f"perfil_dist{k}": D[:, k] for k in range(self.k)})
        return sub.with_columns([pl.Series(k, x.astype(np.float32)) for k, x in new.items()])

    def describe(self) -> pl.DataFrame:
        return pl.DataFrame({"perfil": list(range(self.k)), "tasa_b2_train": self.rate,
                             **{d: self.C[:, i] for i, d in enumerate(DIM_NAMES)}})


FECHAS = ["Visa_Finiciomora", "Master_Finiciomora", "Visa_Fvencimiento", "Master_Fvencimiento", "Visa_fechaalta",
          "Master_fechaalta"]
CIERRES = ["Visa_fultimo_cierre", "Master_fultimo_cierre"]
A_CERO = ["mpayroll", "cpayroll_trx", "ccuenta_debitos_automaticos", "ctarjeta_visa_debitos_automaticos",
          "ctarjeta_visa_transacciones", "ctarjeta_master_transacciones", "ctarjeta_debito_transacciones", "cpagomiscuentas"]


class FechaFeats:
    """Las 6 variables de "fecha" que el frame excluye ya vienen en días relativos (días en mora, días al vencimiento,
    días desde el alta). Se agregan crudas + mora (en mora, mora nueva, días de mora vs el mes anterior) y eventos
    "pasó a cero" (valor 0 en m y > 0 en m-1) de vínculos clave."""

    def __init__(self, store, data_dir):
        self.store, self.data_dir, self._c = store, Path(data_dir), {}

    def _raw(self, m: int):
        if m not in self._c:
            f = self.data_dir / f"foto_mes={m}"
            self._c[m] = pl.read_parquet(f / "*.parquet", columns=[ID] + FECHAS).with_columns(
                [c(x).cast(pl.Float32) for x in FECHAS]) if f.exists() else None
        return self._c[m]

    def cols(self) -> list[str]:
        return (FECHAS + ["mora_alguna", "mora_nueva", "mora_dias_max", "mora_dias_delta"]
                + [f"a_cero_{x}" for x in A_CERO])

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        cur = self._raw(m)
        pm = add_months(m, -1)
        prev = self._raw(pm) if self.store.has(pm) else None
        if cur is None:
            return sub.with_columns([pl.lit(None, pl.Float32).alias(x) for x in self.cols()])
        mx = pl.max_horizontal(c("Visa_Finiciomora"), c("Master_Finiciomora"))
        cur = cur.with_columns(mx.alias("mora_dias_max"),
                               (c("Visa_Finiciomora").is_not_null() | c("Master_Finiciomora").is_not_null()).cast(pl.Float32).alias("mora_alguna"))
        if prev is not None:
            p = prev.select(ID, pl.max_horizontal(c("Visa_Finiciomora"), c("Master_Finiciomora")).alias("_pm"))
            cur = cur.join(p, on=ID, how="left").with_columns(
                (c("mora_dias_max") - c("_pm")).alias("mora_dias_delta"),
                (c("mora_dias_max").is_not_null() & c("_pm").is_null()).cast(pl.Float32).alias("mora_nueva")).drop("_pm")
        else:
            cur = cur.with_columns(pl.lit(None, pl.Float32).alias("mora_dias_delta"), pl.lit(None, pl.Float32).alias("mora_nueva"))
        ac = [x for x in A_CERO if x in sub.columns]
        if self.store.has(pm) and ac:
            pv = self.store.get(pm).select(ID, *[c(x).alias(f"{x}__p") for x in ac])
            z = sub.select(ID, *ac).join(pv, on=ID, how="left").select(
                ID, *[((c(x) == 0) & (c(f"{x}__p").fill_null(0) > 0)).cast(pl.Float32).alias(f"a_cero_{x}") for x in ac])
            # si la variable del mes es nula (rota/anulada o sin dato) el evento queda NA: no se confunde con "pasó a cero"
        else:
            z = sub.select(ID, *[pl.lit(None, pl.Float32).alias(f"a_cero_{x}") for x in ac])
        for x in A_CERO:
            if x not in ac:
                z = z.with_columns(pl.lit(None, pl.Float32).alias(f"a_cero_{x}"))
        out = cur.join(z, on=ID, how="left").select(ID, *self.cols()).with_columns([c(x).cast(pl.Float32) for x in self.cols()])
        return sub.join(out, on=ID, how="left")


class CierreFeats:
    """fultimo_cierre = días desde el último cierre del resumen. El valor crudo se corre de mes a mes (los ciclos de
    facturación son 3-4 valores que cambian con el calendario), así que se usa relativo a la moda del mes: 0 = ciclo
    principal, 7-21 = otros ciclos, valores grandes = la tarjeta no cerró resumen (inactiva)."""

    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)

    def cols(self) -> list[str]:
        return [f"{x}_rel" for x in CIERRES] + ["cierre_sin_resumen"]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        f = self.data_dir / f"foto_mes={m}"
        if not f.exists():
            return sub.with_columns([pl.lit(None, pl.Float32).alias(x) for x in self.cols()])
        d = pl.read_parquet(f / "*.parquet", columns=[ID] + CIERRES).with_columns([c(x).cast(pl.Float32) for x in CIERRES])
        d = d.with_columns([(c(x) - c(x).drop_nulls().mode().min()).alias(f"{x}_rel") for x in CIERRES])
        d = d.with_columns((pl.max_horizontal([c(f"{x}_rel") for x in CIERRES]) > 35).cast(pl.Float32).alias("cierre_sin_resumen"))
        return sub.join(d.select(ID, *self.cols()), on=ID, how="left")


class Ratio6:
    """Valor del mes relativo a la propia historia del cliente: x / media de 6 meses (requiere HistShape antes)."""

    def __init__(self, vars_):
        self.vars = list(vars_)

    def cols(self) -> list[str]:
        return [f"r6_{x}" for x in self.vars]

    def __call__(self, sub: pl.DataFrame, m: int) -> pl.DataFrame:
        ex = [pl.when(c(f"h6_{x}_media").abs() > 1e-6).then(c(x) / c(f"h6_{x}_media")).otherwise(None).cast(pl.Float32).alias(f"r6_{x}")
              for x in self.vars if x in sub.columns and f"h6_{x}_media" in sub.columns]
        miss = [pl.lit(None, pl.Float32).alias(f"r6_{x}") for x in self.vars if not (x in sub.columns and f"h6_{x}_media" in sub.columns)]
        return sub.with_columns(ex + miss)
