"""Features por mes con memoria acotada (bases de millones de filas).

En lugar de cargar toda la historia y calcular lags sobre ella, cada mes se transforma
una vez (`build_frame`) y se guarda en `frames/<mes>.parquet`. Los lags y deltas de un mes m se
arman uniendo la tabla de m-1 y m-2 sólo para las filas que hacen falta (por ejemplo, las
filas muestreadas para entrenar).

Transformaciones por mes:
  - se descartan fechas de calendario y variables que cambian de valor cada mes sin información
  - las variables "rotas" de ese mes (un valor único, ver quality/broken_vars.csv) pasan a NA
  - variables de dominio (tarjetas, saldos, transferencias, proporciones)
  - opcional (rank=True): montos llevados a percentil dentro del mes, con el cero fijo
"""
from __future__ import annotations

from pathlib import Path

import polars as pl

from .utils import add_months

ID, MONTH, TARGET = "numero_de_cliente", "foto_mes", "clase_ternaria"
EXCLUDE = ["Visa_fultimo_cierre", "Master_fultimo_cierre", "Visa_Fvencimiento", "Master_Fvencimiento",
           "Visa_fechaalta", "Master_fechaalta", "Visa_Finiciomora", "Master_Finiciomora"]
STATIC = ["cliente_edad", "cliente_antiguedad"]          # sin lags ni deltas
MONEY_PREFIXES = ("m", "Visa_m", "Master_m")


def read_broken(quality_dir: str | Path | None) -> dict[int, list[str]]:
    f = Path(quality_dir) / "broken_vars.csv" if quality_dir else None
    if not f or not f.exists():
        return {}
    out: dict[int, list[str]] = {}
    for m, v in pl.read_csv(f).select(MONTH, "var").iter_rows():
        out.setdefault(int(m), []).append(v)
    zj = Path(quality_dir) / "zero_jumps.csv"      # variables que "se apagan": >= 90 % ceros cuando lo normal era <= 60 %
    if zj.exists():
        z = pl.read_csv(zj).filter((pl.col("zero_pct") >= 0.9) & (pl.col("zero_med") <= 0.6))
        for m, v in z.select(MONTH, "var").iter_rows():
            if v not in out.setdefault(int(m), []):
                out[int(m)].append(v)
    return out


def _sdiv(a: pl.Expr, b: pl.Expr) -> pl.Expr:
    return pl.when(b != 0).then(a / b)


# Variables derivadas -> componentes. Si un componente está roto en el mes, la derivada también (si no, por ejemplo
# trx_total suma sólo los canales sanos y parece una caída real de actividad).
TRX_CANALES = ["ctarjeta_debito_transacciones", "ctarjeta_visa_transacciones", "ctarjeta_master_transacciones",
               "ccallcenter_transacciones", "chomebanking_transacciones", "catm_trx", "catm_trx_other", "cmobile_app_trx",
               "ccajas_transacciones"]
DERIVADAS = {"consumo_total_tc": ["mtarjeta_visa_consumo", "mtarjeta_master_consumo"],
             "saldo_total_tc": ["Visa_msaldototal", "Master_msaldototal"],
             "limite_total_tc": ["Visa_mlimitecompra", "Master_mlimitecompra"],
             "trx_total": ["ctarjeta_debito_transacciones", "ctarjeta_visa_transacciones", "ctarjeta_master_transacciones",
                           "ccallcenter_transacciones", "chomebanking_transacciones", "catm_trx"],
             "transf_neto": ["mtransferencias_recibidas", "mtransferencias_emitidas"],
             "sin_payroll": ["cpayroll_trx"],
             "caja_sobre_saldo": ["mcaja_ahorro", "mcuentas_saldo"],
             "payroll_sobre_saldo": ["mpayroll", "mcuentas_saldo"],
             "rentab_por_producto": ["mrentabilidad", "cproductos"],
             "uso_limite_tc": ["Visa_msaldototal", "Master_msaldototal", "Visa_mlimitecompra", "Master_mlimitecompra"]}


def derivadas_rotas(rotas: list[str]) -> list[str]:
    """Variables que hay que dar por rotas además de `rotas`: las derivadas de nuestro dominio con algún componente roto y
    ctrx_quarter (total de transacciones del trimestre) si se rompen 2 o más canales de transacciones."""
    r = set(rotas)
    extra = [d for d, comp in DERIVADAS.items() if r & set(comp)]
    if len(r & set(TRX_CANALES)) >= 2:
        extra.append("ctrx_quarter")
    return sorted(set(extra) - r)


def _domain(df: pl.DataFrame) -> pl.DataFrame:
    has = lambda *cs: all(c in df.columns for c in cs)   # noqa: E731
    f32 = pl.Float32
    ex = []
    if has("ctarjeta_visa"):
        ex.append((pl.col("ctarjeta_visa") > 0).cast(f32).alias("tiene_visa"))
    if has("ctarjeta_master"):
        ex.append((pl.col("ctarjeta_master") > 0).cast(f32).alias("tiene_master"))
    if has("mtarjeta_visa_consumo", "mtarjeta_master_consumo"):
        ex.append((pl.col("mtarjeta_visa_consumo") + pl.col("mtarjeta_master_consumo")).alias("consumo_total_tc"))
    if has("Visa_msaldototal", "Master_msaldototal"):
        ex.append((pl.col("Visa_msaldototal") + pl.col("Master_msaldototal")).alias("saldo_total_tc"))
    if has("Visa_mlimitecompra", "Master_mlimitecompra"):
        ex.append((pl.col("Visa_mlimitecompra") + pl.col("Master_mlimitecompra")).alias("limite_total_tc"))
    trx = [c for c in ("ctarjeta_debito_transacciones", "ctarjeta_visa_transacciones",
                       "ctarjeta_master_transacciones", "ccallcenter_transacciones",
                       "chomebanking_transacciones", "catm_trx") if c in df.columns]
    if trx:
        ex.append(pl.sum_horizontal(trx).alias("trx_total"))
    if has("mtransferencias_recibidas", "mtransferencias_emitidas"):
        ex.append((pl.col("mtransferencias_recibidas") - pl.col("mtransferencias_emitidas")).alias("transf_neto"))
    if has("cpayroll_trx"):
        ex.append((pl.col("cpayroll_trx") == 0).cast(f32).alias("sin_payroll"))
    if has("mcaja_ahorro", "mcuentas_saldo"):
        ex.append(_sdiv(pl.col("mcaja_ahorro"), pl.col("mcuentas_saldo")).alias("caja_sobre_saldo"))
    if has("mpayroll", "mcuentas_saldo"):
        ex.append(_sdiv(pl.col("mpayroll"), pl.col("mcuentas_saldo")).alias("payroll_sobre_saldo"))
    if has("mrentabilidad", "cproductos"):
        ex.append(_sdiv(pl.col("mrentabilidad"), pl.col("cproductos")).alias("rentab_por_producto"))
    df = df.with_columns([e.cast(f32) for e in ex])
    if has("saldo_total_tc", "limite_total_tc"):
        df = df.with_columns(_sdiv(pl.col("saldo_total_tc"), pl.col("limite_total_tc")).cast(f32).alias("uso_limite_tc"))
    return df


def _rank_money(df: pl.DataFrame, cols: list[str]) -> pl.DataFrame:
    """Percentil dentro del mes: positivos y negativos por separado, el cero queda en 0."""
    ex = []
    for c in cols:
        x = pl.col(c)
        pos = pl.when(x > 0).then(x).rank("average") / (x > 0).sum()
        neg = pl.when(x < 0).then(-x).rank("average") / (x < 0).sum()
        ex.append(pl.when(x > 0).then(pos).when(x < 0).then(-neg).when(x == 0).then(0.0)
                    .otherwise(None).cast(pl.Float32).alias(c))
    return df.with_columns(ex)


def build_frame(root: str | Path, m: int, broken: dict[int, list[str]], rank: bool = False) -> pl.DataFrame:
    df = pl.read_parquet(Path(root) / f"{MONTH}={m}" / "*.parquet")
    df = df.drop([c for c in EXCLUDE + [MONTH] if c in df.columns])
    feats = [c for c, t in df.schema.items() if c not in (ID, TARGET) and t.is_numeric()]
    df = df.with_columns([pl.col(c).cast(pl.Float32) for c in feats])
    bv = [v for v in broken.get(m, []) if v in df.columns]
    if bv:
        df = df.with_columns([pl.lit(None, dtype=pl.Float32).alias(v) for v in bv])
    df = _domain(df)
    dv = [v for v in broken.get(m, []) if v in df.columns and v not in bv]   # derivadas rotas (calculadas recién)
    if bv or dv:
        df = df.with_columns([pl.lit(None, dtype=pl.Float32).alias(v) for v in set(bv + dv) if v in df.columns])
    if rank:
        df = _rank_money(df, [c for c in feats if c.startswith(MONEY_PREFIXES)])
    if TARGET not in df.columns:
        df = df.with_columns(pl.lit(None, dtype=pl.String).alias(TARGET))
    return df.select([ID, TARGET] + [c for c in df.columns if c not in (ID, TARGET)])


def build_all(root: str | Path, out: str | Path, quality_dir: str | Path | None, rank: bool = False,
              max_seconds: float = 1e9) -> bool:
    """Genera frames/<mes>.parquet para todos los meses. Reanudable. Devuelve True si terminó."""
    import time
    t0 = time.perf_counter()
    root, out = Path(root), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    broken = read_broken(quality_dir)
    months = sorted(int(p.name.split("=")[1]) for p in root.glob(f"{MONTH}=*"))
    for m in months:
        f = out / f"{m}.parquet"
        if f.exists():
            continue
        if time.perf_counter() - t0 > max_seconds:
            return False
        build_frame(root, m, broken, rank).write_parquet(f, compression="zstd")
        print(f"  frame {m} ({time.perf_counter() - t0:.0f}s)", flush=True)
    return True


class FrameStore:
    """Acceso a frames/<mes>.parquet con un caché chico en memoria."""

    def __init__(self, path: str | Path, max_cached: int = 8, transform=None):
        """transform(df, mes) -> df se aplica al leer cada mes (p. ej. montos a pesos constantes, banderas)."""
        self.path, self.max_cached, self._c, self.transform = Path(path), max_cached, {}, transform

    def has(self, m: int) -> bool:
        return (self.path / f"{m}.parquet").exists()

    def get(self, m: int) -> pl.DataFrame:
        if m not in self._c:
            if len(self._c) >= self.max_cached:
                self._c.pop(next(iter(self._c)))
            df = pl.read_parquet(self.path / f"{m}.parquet")
            self._c[m] = self.transform(df, m) if self.transform else df
        return self._c[m]

    def base_cols(self, m: int) -> list[str]:
        return [c for c in self.get(m).columns if c not in (ID, TARGET)]


def consistency_flags(df: pl.DataFrame) -> pl.DataFrame:
    """Banderas de inconsistencia que en el control de consistencia mostraron lift alto para BAJA+2."""
    c, f32, ex = pl.col, pl.Float32, []
    for t, tarj in (("Visa", "ctarjeta_visa"), ("Master", "ctarjeta_master")):
        if {tarj, f"{t}_msaldototal"} <= set(df.columns):
            ex.append(((c(tarj) == 0) & c(f"{t}_msaldototal").is_not_null() & (c(f"{t}_msaldototal") != 0)).fill_null(False).cast(f32).alias(f"inc_{t.lower()}_resumen_sin_tarjeta"))
        if {f"{t}_msaldototal", f"{t}_mlimitecompra"} <= set(df.columns):
            ex.append((c(f"{t}_msaldototal") > 2 * c(f"{t}_mlimitecompra").abs() + 1).fill_null(False).cast(f32).alias(f"inc_{t.lower()}_saldo_2x_limite"))
    if {"ccaja_ahorro", "mcaja_ahorro"} <= set(df.columns):
        ex.append(((c("ccaja_ahorro") > 0) & (c("mcaja_ahorro") == 0)).fill_null(False).cast(f32).alias("inc_caja_ahorro_sin_saldo"))
    if {"ccomisiones_mantenimiento", "mcomisiones_mantenimiento"} <= set(df.columns):
        ex.append(((c("ccomisiones_mantenimiento") > 0) & (c("mcomisiones_mantenimiento") == 0)).fill_null(False).cast(f32).alias("inc_comision_sin_monto"))
    df = df.with_columns(ex)
    return df.with_columns(pl.sum_horizontal([e.meta.output_name() for e in ex]).cast(f32).alias("inc_total"))


def money_transform(macro_csv: str | Path, how: str):
    """Montos del mes llevados a pesos de 202108 (how='ipc') o a dólares CCL (how='ccl')."""
    mac = pl.read_csv(macro_csv)
    fac = dict(zip(mac["foto_mes"], mac["factor_a_pesos_202108"] if how == "ipc" else 1.0 / mac["ccl"]))

    def f(df: pl.DataFrame, m: int) -> pl.DataFrame:
        cols = [x for x in df.columns if x.startswith(MONEY_PREFIXES) and x not in (ID, TARGET) and df.schema[x].is_numeric()]
        return df.with_columns([(pl.col(x) * fac[m]).cast(pl.Float32) for x in cols])
    return f


def feature_order(base_cols: list[str], lag_cols: list[str], lags: tuple[int, ...]) -> list[str]:
    order = list(base_cols)
    for k in lags:
        order += [f"{c}_lag{k}" for c in lag_cols] + [f"{c}_delta{k}" for c in lag_cols]
    return order


def with_history(sub: pl.DataFrame, m: int, store: FrameStore, lag_cols: list[str],
                 lags: tuple[int, ...] = (1, 2)) -> pl.DataFrame:
    """Suma lags y deltas (x - lag) de los meses m-k a las filas de `sub` (mes m)."""
    for k in lags:
        prev = store.get(add_months(m, -k)).select(
            [ID] + [pl.col(c).alias(f"{c}_lag{k}") for c in lag_cols])
        sub = sub.join(prev, on=ID, how="left")
        sub = sub.with_columns([(pl.col(c) - pl.col(f"{c}_lag{k}")).alias(f"{c}_delta{k}") for c in lag_cols])
    return sub
