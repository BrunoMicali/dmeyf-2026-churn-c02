"""Pipeline productivo mensual (consigna "pipeline productivo", DMEyF C02).

    python -m churn.prod init     config/prod.yaml        # una vez: historia 201901-201912, entrenamiento, calentamiento
    python -m churn.prod entrenar config/prod.yaml        # pipeline de ENTRENAMIENTO (offline): catálogo de modelos
    python -m churn.prod run    config/prod.yaml          # procesa los input/<yyyymm>.csv nuevos, en orden
    python -m churn.prod status config/prod.yaml          # qué meses se procesaron y cuánto tardaron

Cada archivo de input/ se procesa UNA sola vez (state/registry.json). Para cada mes M:
  1. lectura y validación del CSV (esquema, filas, duplicados; si trae clase, se descarta)
  2. calidad "online": variables rotas o apagadas en M comparando sólo con meses anteriores
  3. etiquetas por presencia: con M llega la BAJA+1 de M-1 y la BAJA+2 de M-2
  4. variables del mes (frame) y actualización de las etiquetas de M-1 y M-2
  5. puntaje de M con los modelos del catálogo (ya entrenados: sólo se cargan) y, si se configura,
     un retador que reentrena con ventana móvil; ensamble = promedio de rankings de los modelos elegidos
  6. salida output/churn_<M>.csv con el ensamble (probabilidad, enviar y campos comerciales)
  7. evaluación real: cómo le fue a cada modelo en M-2 (ya con BAJA+2 conocida)
  8. drift, alertas, tiempos -> state/history.parquet, state/results.parquet (los lee el panel)
Las etapas se guardan a medida que terminan (state/run_<M>.json): si el proceso se corta, se retoma.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
import yaml

from . import backtest as bt
from . import fe_month as fe
from .fe_month import ID, MONTH, TARGET, FrameStore  # noqa: F401
from .ingest import build_labels
from .utils import add_months, meseta_value

STAGES = ["leer", "calidad", "etiquetas", "variables", "modelos", "salida", "evaluacion", "monitoreo"]


# --------------------------------------------------------------------------- #
# configuración y estado
# --------------------------------------------------------------------------- #
class Ctx:
    def __init__(self, config: str, seeds: int | None = None, threads: int | None = None):
        self.cfg = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
        if threads:
            self.cfg["train"]["threads"] = threads
        root = Path(self.cfg["root"])
        self.input, self.output, self.state = root / "input", root / "output", root / "state"
        for p in (self.input, self.output, self.state, self.data, self.frames, self.scores, self.eda):
            p.mkdir(parents=True, exist_ok=True)
        if seeds:
            for m in self.cfg["models"].values():
                m["seeds"] = seeds
        # cfg en el formato que espera backtest.run_fold
        self.bt = {**self.cfg["train"], "business": self.cfg["business"], "out": str(self.state / "work"), "frames": str(self.state / "frames"),
                   "eda": str(self.eda), "broken_json": str(self.state / "broken.json"), "data_dir": str(self.state / "data"), "ladder_meseta": self.cfg["business"].get("meseta")}

    data = property(lambda s: s.state / "data")
    frames = property(lambda s: s.state / "frames")
    scores = property(lambda s: s.state / "scores")
    eda = property(lambda s: s.state / "eda")
    modelos = property(lambda s: s.state / "modelos")

    def months(self) -> list[int]:
        return sorted(int(p.name.split("=")[1]) for p in self.data.glob(f"{MONTH}=*"))

    def registry(self) -> dict:
        f = self.state / "registry.json"
        return json.loads(f.read_text()) if f.exists() else {"procesados": {}}

    def save_registry(self, r: dict) -> None:
        (self.state / "registry.json").write_text(json.dumps(r, indent=2))

    def store(self) -> FrameStore:
        return FrameStore(self.frames, max_cached=12)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def append_parquet(path: Path, df: pl.DataFrame, key: list[str]) -> None:
    """Agrega filas a un parquet de historial; si la clave ya existe, la reemplaza."""
    if path.exists():
        old = pl.read_parquet(path)
        old = old.join(df.select(key).unique(), on=key, how="anti")
        df = pl.concat([old, df], how="diagonal_relaxed")
    df.sort(key).write_parquet(path)


# --------------------------------------------------------------------------- #
# 1. lectura y validación
# --------------------------------------------------------------------------- #
def read_month_csv(path: Path, m: int, ref_cols: list[str] | None) -> tuple[pl.DataFrame, list[str]]:
    alerts = []
    if path.stat().st_size == 0:
        raise ValueError(f"{path.name}: archivo vacío")
    head = pl.read_csv(path, n_rows=0).columns
    # nombres: sin espacios y en el mismo formato que la referencia (mayúsculas/minúsculas)
    canon = {c.lower(): c for c in (ref_cols or []) + [ID, MONTH, TARGET]}
    ren = {c: canon.get(c.strip().lower(), c.strip()) for c in head}
    if any(k != v for k, v in ren.items()):
        alerts.append(f"{sum(k != v for k, v in ren.items())} nombres de columna normalizados (espacios o mayúsculas)")
    if len(set(ren.values())) < len(ren):
        raise ValueError(f"{path.name}: columnas repetidas después de normalizar nombres")
    sch = {c: (pl.Float64 if ren[c] == ID else pl.Int32 if ren[c] == MONTH else pl.Float32) for c in head if ren[c] != TARGET}
    try:
        df = pl.read_csv(path, schema_overrides=sch, null_values=["", "NA", "NaN"])
    except pl.exceptions.PolarsError:   # tipos forzados: lo que no es número pasa a NA, y se avisa cuántos
        raw = pl.read_csv(path, infer_schema=False, null_values=["", "NA", "NaN"])
        df = raw.with_columns([pl.col(c).str.strip_chars().str.replace(",", ".").cast(t, strict=False) for c, t in sch.items()])
        malos = {c: int(df[c].null_count() - raw[c].null_count()) for c in sch}
        malos = {c: n for c, n in malos.items() if n}
        alerts.append(f"valores no numéricos pasados a NA en {len(malos)} columnas: "
                      + ", ".join(f"{c} ({n})" for c, n in list(malos.items())[:8]))
    df = df.rename({k: v for k, v in ren.items() if k != v and k in df.columns})
    if df.height == 0:
        raise ValueError(f"{path.name}: sin filas")
    if df[ID].null_count():
        alerts.append(f"{df[ID].null_count()} filas sin numero_de_cliente: se descartan")
        df = df.filter(pl.col(ID).is_not_null())
    if TARGET in df.columns:
        df = df.drop(TARGET)
        alerts.append("el archivo traía clase_ternaria: se descartó")
    df = df.with_columns(pl.col(ID).round(0).cast(pl.Int64))
    if MONTH not in df.columns:
        df = df.with_columns(pl.lit(m, pl.Int32).alias(MONTH))
    meses = df[MONTH].unique().to_list()
    if meses != [m]:
        raise ValueError(f"{path.name}: foto_mes dentro del archivo = {meses}, esperado {m}")
    dup = df.height - df[ID].n_unique()
    if dup:
        alerts.append(f"{dup} clientes duplicados: se conserva la primera fila")
        df = df.unique(ID, keep="first", maintain_order=True)
    if ref_cols:      # columnas del último mes procesado (sin foto_mes)
        have = set(df.columns) - {MONTH}
        falt = sorted(set(ref_cols) - have)
        nuevas = sorted(have - set(ref_cols))
        if falt:
            alerts.append(f"faltan {len(falt)} columnas (se completan con NA): {', '.join(falt[:8])}")
            df = df.with_columns([pl.lit(None, pl.Float32).alias(c) for c in falt])
        if nuevas:
            alerts.append(f"{len(nuevas)} columnas nuevas (se ignoran): {', '.join(nuevas[:8])}")
            df = df.drop(nuevas)
        df = df.select(ref_cols + [MONTH])
    return df, alerts


def write_month(ctx: Ctx, df: pl.DataFrame, m: int) -> None:
    d = ctx.data / f"{MONTH}={m}"
    d.mkdir(parents=True, exist_ok=True)
    df.drop(MONTH).write_parquet(d / "part-00000.parquet", compression="zstd")


# --------------------------------------------------------------------------- #
# 2. calidad online (sólo compara contra meses anteriores)
# --------------------------------------------------------------------------- #
def month_stats(df: pl.DataFrame, m: int) -> pl.DataFrame:
    cols = [c for c in df.columns if c not in (ID, MONTH, TARGET) and c not in fe.EXCLUDE]
    n = df.height
    s = df.select([pl.col(c).null_count().alias(f"{c}|null") for c in cols] +
                  [(pl.col(c) == 0).sum().alias(f"{c}|zero") for c in cols] +
                  [pl.col(c).n_unique().alias(f"{c}|nu") for c in cols] +
                  [pl.col(c).mean().alias(f"{c}|mean") for c in cols] +
                  [pl.col(c).median().alias(f"{c}|median") for c in cols]).row(0, named=True)
    return pl.DataFrame({MONTH: [m] * len(cols), "var": cols, "n": [n] * len(cols),
                         "null_pct": [s[f"{c}|null"] / n for c in cols], "zero_pct": [s[f"{c}|zero"] / n for c in cols],
                         "n_unique": [s[f"{c}|nu"] for c in cols],
                         "mean": [float(s[f"{c}|mean"]) if s[f"{c}|mean"] is not None else None for c in cols],
                         "median": [float(s[f"{c}|median"]) if s[f"{c}|median"] is not None else None for c in cols]})


def detect_broken(cur: pl.DataFrame, past: pl.DataFrame | None, q: dict) -> tuple[list[str], list[str]]:
    """Rota = constante en el mes; apagada = casi todo ceros/nulos cuando antes no lo era. Devuelve (rotas, alertas)."""
    broken = cur.filter((pl.col("n_unique") <= 1) & (pl.col("null_pct") < 1))["var"].to_list()
    alerts = []
    if past is not None and past.height:
        ref = past.group_by("var").agg(pl.col("zero_pct").median().alias("z0"), pl.col("null_pct").median().alias("n0"),
                                       pl.col("n").median().alias("rows0"))
        j = cur.join(ref, on="var", how="left")
        off = j.filter(((pl.col("zero_pct") >= q["zero_off"]) & (pl.col("z0") <= q["zero_base"])) |
                       ((pl.col("null_pct") >= q["null_off"]) & (pl.col("n0") <= q["null_base"])))["var"].to_list()
        broken = sorted(set(broken) | set(off))
        rows0 = past.filter(pl.col(MONTH) == past[MONTH].max())["n"][0]     # contra el mes anterior (la cartera crece)
        if rows0 and abs(cur["n"][0] / rows0 - 1) > q["rows_change"]:
            alerts.append(f"cantidad de clientes cambió {cur['n'][0] / rows0 - 1:+.0%} contra el mes anterior")
    broken = sorted(set(broken) | set(fe.derivadas_rotas(broken)))   # derivadas de las rotas (trx_total, ctrx_quarter...)
    if broken:
        alerts.append(f"{len(broken)} variables rotas o apagadas (se anulan): {', '.join(broken[:10])}")
    return broken, alerts


# --------------------------------------------------------------------------- #
# 3-4. etiquetas por presencia y frames
# --------------------------------------------------------------------------- #
def labels(ctx: Ctx) -> pl.DataFrame:
    keys = pl.scan_parquet(str(ctx.data / "**" / "*.parquet"), hive_partitioning=True).select(ID, MONTH).collect()
    return build_labels(keys.with_columns(pl.col(MONTH).cast(pl.Int32)), ID, MONTH)


def set_frame_labels(ctx: Ctx, m: int, lab: pl.DataFrame) -> None:
    f = ctx.frames / f"{m}.parquet"
    fr = pl.read_parquet(f).drop(TARGET)
    fr = fr.join(lab.filter(pl.col(MONTH) == m).select(ID, TARGET), on=ID, how="left")
    fr.select([ID, TARGET] + [c for c in fr.columns if c not in (ID, TARGET)]).write_parquet(f, compression="zstd")


def build_frame(ctx: Ctx, m: int, broken: dict, lab: pl.DataFrame) -> None:
    fr = fe.build_frame(ctx.data, m, broken, rank=False).drop(TARGET)
    fr = fr.join(lab.filter(pl.col(MONTH) == m).select(ID, TARGET), on=ID, how="left")
    fr.select([ID, TARGET] + [c for c in fr.columns if c not in (ID, TARGET)]).write_parquet(ctx.frames / f"{m}.parquet",
                                                                                              compression="zstd")


def read_broken(ctx: Ctx) -> dict[int, list[str]]:
    f = ctx.state / "broken.json"
    return {int(k): v for k, v in json.loads(f.read_text()).items()} if f.exists() else {}


def save_broken(ctx: Ctx, b: dict) -> None:
    (ctx.state / "broken.json").write_text(json.dumps({str(k): v for k, v in sorted(b.items())}, indent=1))


# --------------------------------------------------------------------------- #
# 5. modelos
# --------------------------------------------------------------------------- #
def score_month(ctx: Ctx, name: str, m: int, deadline: float) -> dict | None:
    """Entrena el modelo `name` con la ventana móvil y puntúa M. Con muchas semillas guarda el avance
    semilla por semilla (state/scores/<modelo>/fold_M.npz) y devuelve None si se pasó del tiempo."""
    out = ctx.scores / name
    out.mkdir(parents=True, exist_ok=True)
    if (out / f"fold_{m}.parquet").exists():          # ya puntuado (p. ej. calentamiento reutilizado): no se repite
        return {"modelo": name, "segundos": 0.0, "train": [], "inter": [], "variables": None, "reutilizado": True}
    v = {**model_variant(ctx, name), "_ck": str(out / f"fold_{m}"), "_deadline": deadline}
    rotas = read_broken(ctx).get(m, [])
    if v.get("_modelos"):
        v["_solo_cargar"] = True     # producción no entrena: si faltan modelos, error claro
        if rotas and ctx.cfg.get("adapt", {}).get("arrastrar_rotas", False):
            # modelo congelado: las rotas del mes se completan con el valor del cliente en m-1 en vez de NA
            # (estrés ampliado 2019, 20 semillas: +5 a +28 M/mes contra NA en los 5 escenarios)
            v["arrastrar"] = {"vars": sorted(rotas), "meses": [m]}
    else:
        if v.get("train_fijo"):   # respaldo: modelos propios de ESTE mes (dependen de qué variables están rotas en M)
            v["_mdir"] = str(out / f"modelos_{m}")
    if not v.get("_modelos") and rotas and ctx.cfg.get("adapt", {}).get("drop_broken", True):
        v["drop_broken_T"] = True   # adaptación: reentrenar sin las variables rotas del mes (ni sus lags / historia)
    t0 = time.perf_counter()
    store = bt.store_for(ctx.bt, v) if v.get("arrastrar") else ctx.store()   # arrastre m-1: store con transformación
    df, meta = bt.run_fold(ctx.bt, v, m, store)
    if df is None:
        log(f"  pausa: {name} en {m}, {meta['seeds_done']}/{meta['seeds_total']} semillas")
        return None
    df.write_parquet(out / f"fold_{m}.parquet")
    if v.get("_modelos") and meta.get("order"):   # nombres de las variables del modelo (importancia en el panel)
        vf = Path(v["_modelos"]) / "variables.json"
        if not vf.exists():
            vf.write_text(json.dumps(meta["order"]))
    return {"modelo": name, "segundos": round(time.perf_counter() - t0, 1), "train": meta["train"], "inter": meta["inter"],
            "variables": meta["features"], "sin_rotas": len(rotas)}


def model_variant(ctx: Ctx, name: str) -> dict:
    """Modelo del catálogo (congelado: train_fijo + carpeta de modelos) o retador con reentrenamiento mensual."""
    v = dict(ctx.cfg["models"][name])
    cat = ctx.cfg["catalogo"]
    if v.pop("reentrena", False):
        v.pop("solo_contingencia", None)
        v.pop("omitir_en_contingencia", None)
        if v.pop("ventana_catalogo", False):   # respaldo: misma ventana larga del catálogo, reentrenado en el mes sin las rotas
            v.update(train_fijo=cat["train"], inter_fijo=cat.get("inter", []))
        return v
    return {**v, "train_fijo": cat["train"], "inter_fijo": cat.get("inter", []), "_modelos": str(ctx.modelos / name)}


def catalog_models(ctx: Ctx) -> list[str]:
    return [n for n, v in ctx.cfg["models"].items() if not v.get("reentrena")]


def entrenar(ctx: Ctx, deadline: float) -> bool:
    """PIPELINE DE ENTRENAMIENTO (offline, sin límite de tiempo): entrena cada modelo del catálogo una sola vez con
    los meses de catalogo.train (sólo 2019) y guarda los boosters (state/modelos/<modelo>/*.txt) + meta.json.
    Reanudable semilla por semilla. Producción después sólo los carga."""
    cat = ctx.cfg["catalogo"]
    T = cat["mes_referencia"]   # mes donde se puntúa al terminar (control): el siguiente al último de entrenamiento
    for name in catalog_models(ctx):
        d = ctx.modelos / name
        if (d / "meta.json").exists():
            continue
        d.mkdir(parents=True, exist_ok=True)
        if time.time() > deadline:
            log(f"pausa antes de entrenar '{name}' (volver a correr)")
            return False
        v = {**model_variant(ctx, name), "_ck": str(d / "entrenamiento"), "_deadline": deadline}
        t0 = time.perf_counter()
        df, meta = bt.run_fold(ctx.bt, v, T, ctx.store())
        if df is None:
            log(f"  pausa: entrenando '{name}', {meta['seeds_done']}/{meta['seeds_total']} semillas")
            return False
        if meta.get("order"):
            (d / "variables.json").write_text(json.dumps(meta["order"]))
        (d / "meta.json").write_text(json.dumps({
            "modelo": name, "config": ctx.cfg["models"][name], "train": meta["train"], "inter": meta["inter"],
            "variables": meta["features"], "semillas": ctx.cfg["train"]["seeds"][:v.get("seeds", 3)],
            "params": ctx.cfg["train"]["params"], "rounds": ctx.cfg["train"]["rounds"],
            "entrenado": time.strftime("%Y-%m-%d %H:%M"), "segundos": round(time.perf_counter() - t0, 1)}, indent=1))
        log(f"modelo '{name}' entrenado con {meta['train']} + {meta['inter']}: {meta['features']} variables "
            f"({time.perf_counter() - t0:.0f} s)")
    log("catálogo de modelos completo")
    return True


def build_ensemble(ctx: Ctx, m: int) -> None:
    """Ensamble = promedio de los rankings (0-1) de los modelos elegidos; p_base = promedio de sus probabilidades."""
    ens = ctx.cfg.get("ensamble")
    if not ens:
        return
    parts = []
    for name in ens["modelos"]:
        d = pl.read_parquet(ctx.scores / name / f"fold_{m}.parquet").sort(ID)
        parts.append(d)
    ids = parts[0][ID]
    r = np.mean([pl.Series(score_of(d)).rank("average").to_numpy() / d.height for d in parts], axis=0)
    p = np.mean([d["p_base"].to_numpy() for d in parts], axis=0)
    out = ctx.scores / "ensamble"
    out.mkdir(parents=True, exist_ok=True)
    pl.DataFrame({ID: ids, "y": parts[0]["y"], "p_base": p, "r_ens": r}).write_parquet(out / f"fold_{m}.parquet")


def score_of(df: pl.DataFrame) -> np.ndarray:
    cols = [c for c in df.columns if c.startswith("r_") and c != "r_timing"]
    return np.mean([df[c].to_numpy() for c in cols], axis=0)


def calibrate(p: np.ndarray, beta: float) -> np.ndarray:
    return p / (p + (1 - p) / beta)


def choose_k(df: pl.DataFrame, b: dict, beta: float) -> tuple[int, int]:
    pc = calibrate(df["p_base"].to_numpy(), beta)
    k0 = int((pc > b["prob_threshold"]).sum())
    lo, hi = b["k_range"]
    if b.get("k_frac"):   # K = fracción fija de la cartera (no depende de la escala de las probabilidades)
        return k0, int(min(max(round(b["k_frac"] * df.height), lo), hi))
    return k0, int(min(max(round(b["k0_mult"] * k0), lo), hi))


# --------------------------------------------------------------------------- #
# 6. salida
# --------------------------------------------------------------------------- #
def contingencia_activa(ctx: Ctx, m: int) -> tuple[bool, float | None]:
    """¿Las variables rotas del mes justifican entregar el respaldo? (peso en la importancia del campeón o cantidad)."""
    ad = ctx.cfg.get("adapt", {})
    rotas = read_broken(ctx).get(m, [])
    if not rotas:
        return False, 0.0
    if "umbral_peso" in ad:
        peso = broken_weight(ctx, rotas)
        return peso >= ad["umbral_peso"], peso
    return len(rotas) > ad.get("max_rotas", 10), None


def delivered_model(ctx: Ctx, m: int) -> tuple[str, str | None]:
    """Qué se entrega en M. Regla de contingencia: si el mes trae muchas variables rotas, los modelos congelados
    las ven en NA y su ranking se degrada; se entrega el retador que reentrena sin ellas (si está configurado)."""
    champ = ctx.cfg["champion"]
    ad = ctx.cfg.get("adapt", {})
    alt = ad.get("respaldo_rotas")
    rotas = read_broken(ctx).get(m, [])
    if not alt or not rotas or not (ctx.scores / alt / f"fold_{m}.parquet").exists():
        return champ, None
    if "umbral_peso" in ad:   # criterio por PESO de las variables rotas en el modelo (prueba de estrés 2019)
        peso = broken_weight(ctx, rotas)
        if peso >= ad["umbral_peso"]:
            return alt, (f"contingencia: las {len(rotas)} variables rotas pesan {peso:.0%} de la importancia del catálogo "
                         f"(umbral {ad['umbral_peso']:.0%}); se entrega '{alt}' (reentrenado sin ellas) en lugar de '{champ}'")
        return champ, None
    lim = ad.get("max_rotas", 10)
    if len(rotas) > lim:
        return alt, (f"contingencia: {len(rotas)} variables rotas (> {lim}); se entrega '{alt}' (reentrenado sin ellas) "
                     f"en lugar de '{champ}'")
    return champ, None


_IMP_CACHE: dict = {}


def broken_weight(ctx: Ctx, rotas: list[str]) -> float:
    """Fracción de la importancia (gain) de los modelos del ensamble que depende de `rotas` (valor, lags, deltas y forma
    de 6 meses de esas variables)."""
    import lightgbm as lgb
    key = str(ctx.modelos)
    if key not in _IMP_CACHE:
        imp: dict[str, float] = {}
        mods = (ctx.cfg.get("ensamble") or {}).get("modelos") or [ctx.cfg["champion"]]
        for name in mods:
            d = ctx.modelos / name
            vf = d / "variables.json"
            if not vf.exists():
                continue
            names = json.loads(vf.read_text())
            tot = np.zeros(len(names))
            for f in d.glob("*_*.txt"):
                g = lgb.Booster(model_file=str(f)).feature_importance("gain")
                tot[:len(g)] += g[:len(names)]
            tot = tot / tot.sum() / len(mods) if tot.sum() else tot
            for nme, t in zip(names, tot):
                b_ = nme
                if b_.startswith("h6_"):
                    b_ = b_[3:]
                    for st in ("_media", "_desvio", "_pendiente", "_ult_menos_max", "_meses_cero"):
                        if b_.endswith(st):
                            b_ = b_[:-len(st)]
                b_ = b_.split("_lag")[0].split("_delta")[0]
                imp[b_] = imp.get(b_, 0.0) + float(t)
        _IMP_CACHE[key] = imp
    return float(sum(_IMP_CACHE[key].get(v, 0.0) for v in rotas))



def urgencia(df: pl.DataFrame, pos: np.ndarray, k: int, frac: float = 0.2) -> np.ndarray | None:
    """'inminente' para el `frac` de la lista con mayor riesgo del miembro baja12 (cualquier baja cercana), 'normal' para
    el resto de la lista, '' fuera de ella. Validado en 202003-202004: entre los inminentes se van al mes siguiente
    11-15 % (contra 1-3 % del resto de la lista) y a dos meses 14-15 % (contra ~3 %)."""
    col = "r_baja1" if "r_baja1" in df.columns else ("r_baja12" if "r_baja12" in df.columns else None)
    if col is None:
        return None
    r = df[col].to_numpy()
    env = pos <= k
    if not env.any():
        return np.full(len(r), "", dtype=object)
    cut = np.quantile(r[env], 1 - frac)
    return np.where(env & (r >= cut), "inminente", np.where(env, "normal", "")).astype(object)

def write_output(ctx: Ctx, m: int) -> dict:
    b, beta = ctx.cfg["business"], ctx.cfg["train"]["undersample"]
    champ, aviso = delivered_model(ctx, m)
    df = pl.read_parquet(ctx.scores / champ / f"fold_{m}.parquet")
    k0, k = choose_k(df, b, beta)
    respaldo = None
    hf = ctx.state / "history.parquet"
    if hf.exists() and not b.get("k_frac"):   # K de respaldo: si K0 se desploma o se dispara contra los 3 meses previos (mes roto, shock)
        h = pl.read_parquet(hf).filter(pl.col("foto_mes") < m).sort("foto_mes").tail(3)
        if h.height >= 2 and h["K0"].drop_nulls().len() >= 2:
            k0_ref = float(h["K0"].median())
            lim = b.get("k0_jump", 2.0)
            if not (k0_ref / lim <= k0 <= k0_ref * lim):
                frac = float((h["K"] / h["clientes"]).median())
                k_fb = int(min(max(round(frac * df.height), b["k_range"][0]), b["k_range"][1]))
                respaldo = f"K0={k0:,} fuera de rango contra la mediana de los 3 meses previos ({k0_ref:,.0f}): se usa K de respaldo {k_fb:,} (en vez de {k:,})"
                k = k_fb
    s = score_of(df)
    order = np.argsort(-s, kind="stable")
    # probabilidad calibrada del miembro base, reasignada en el orden del ensamble (monótona con el ranking)
    pc = np.sort(calibrate(df["p_base"].to_numpy(), beta))[::-1]
    prob = np.empty(len(s))
    prob[order] = pc
    pos = np.empty(len(s), dtype=np.int64)
    pos[order] = np.arange(1, len(s) + 1)
    out = pl.DataFrame({ID: df[ID], "probabilidad": prob.round(6), "enviar": (pos <= k).astype(np.int8),
                        "posicion": pos})
    out = out.with_columns(
        (pl.col("probabilidad") * b["gain"] - (1 - pl.col("probabilidad")) * b["cost"]).round(0).alias("ganancia_esperada"),
        pl.when(pl.col("posicion") <= k).then(pl.lit("enviar"))
          .when(pl.col("posicion") <= 2 * k).then(pl.lit("vigilar")).otherwise(pl.lit("resto")).alias("segmento"))
    urg = urgencia(df, pos, k, b.get("urgentes_frac", 0.2))
    if urg is not None:   # los primeros a llamar: más riesgo de irse ya (el mes que viene) y también a dos meses
        out = out.with_columns(pl.Series("urgencia", urg))
    hc = score_history_cols(ctx, m)
    if hc is not None:
        out = out.join(hc, on=ID, how="left").with_columns(
            (pl.col("riesgo_pct_mes_anterior") - (1 - (pl.col("posicion") - 1) / out.height)).round(4).mul(-1)
              .alias("cambio_riesgo_pct"),
            pl.col("meses_en_top_6m").fill_null(0), pl.col("meses_contactado_6m").fill_null(0))
    hist_rows = score_history_rows(ctx, m, k, model=champ)
    if ctx.cfg.get("perfiles_salida", True):
        try:
            out = out.join(profile_cols(ctx, m), on=ID, how="left")
        except Exception as e:   # los perfiles son informativos: nunca frenan la salida
            log(f"  perfiles no disponibles en {m}: {e}")
    extra = [c for c in ctx.cfg.get("output_extra", []) if c]
    if extra:
        raw = pl.read_parquet(ctx.data / f"{MONTH}={m}" / "*.parquet", columns=[ID] + extra)
        out = out.join(raw, on=ID, how="left")
    out = out.sort("posicion")
    f = ctx.output / f"churn_{m}.csv"
    out.write_csv(f)
    append_parquet(ctx.state / HIST_F, hist_rows, [MONTH, ID])
    if aviso:
        respaldo = (respaldo + " | " if respaldo else "") + aviso
    return {"K0": k0, "K": k, "clientes": out.height, "archivo": str(f), "respaldo": respaldo, "entregado": champ}


HIST_F = "puntajes_historicos.parquet"


def score_history_rows(ctx: Ctx, m: int, k: int, enviar: np.ndarray | None = None, model: str | None = None) -> pl.DataFrame:
    """Fila por cliente del modelo entregado en M: percentil de riesgo (1 = más riesgo), posición y si se envió."""
    df = pl.read_parquet(ctx.scores / (model or ctx.cfg["champion"]) / f"fold_{m}.parquet", columns=None)
    s = score_of(df)
    o = np.argsort(-s, kind="stable")
    pos = np.empty(len(s), dtype=np.int32)
    pos[o] = np.arange(1, len(s) + 1)
    pct = (1 - (pos - 1) / len(s)).astype(np.float32)
    env = (pos <= k).astype(np.int8) if enviar is None else enviar.astype(np.int8)
    return pl.DataFrame({MONTH: np.full(len(s), m, dtype=np.int32), ID: df[ID], "riesgo_pct": pct, "posicion": pos,
                         "enviar": env, "K": np.full(len(s), k, dtype=np.int32)})


def score_history_cols(ctx: Ctx, m: int) -> pl.DataFrame | None:
    """Resumen de la trayectoria de riesgo del cliente en los 6 meses anteriores a M (sólo meses ya puntuados)."""
    f = ctx.state / HIST_F
    if not f.exists():
        return None
    h = pl.read_parquet(f).filter((pl.col(MONTH) < m) & (pl.col(MONTH) >= add_months(m, -6)))
    if h.height == 0:
        return None
    m1 = add_months(m, -1)
    last = h.filter(pl.col(MONTH) == m1).select(ID, pl.col("riesgo_pct").alias("riesgo_pct_mes_anterior"),
                                               pl.col("posicion").alias("posicion_mes_anterior"))
    agg = h.group_by(ID).agg((pl.col("posicion") <= pl.col("K")).sum().cast(pl.Int8).alias("meses_en_top_6m"),
                             pl.col("enviar").sum().cast(pl.Int8).alias("meses_contactado_6m"),
                             pl.col("riesgo_pct").max().round(4).alias("riesgo_pct_max_6m"))
    return agg.join(last, on=ID, how="left")


def profile_cols(ctx: Ctx, m: int) -> pl.DataFrame:
    """Perfil k-means del cliente (ajustado en M-4..M-2) con su tasa de BAJA+2 de entrenamiento y las 2
    dimensiones más bajas: ayuda a elegir la acción comercial, no cambia a quién se envía."""
    from . import extras as ex
    train = [add_months(m, -k) for k in (4, 3, 2)]
    pf = ex.ProfileFeats(ctx.store(), train, k=ctx.cfg.get("perfiles_k", 8))
    sc = pf.scores(m)
    X = sc.select(ex.DIM_NAMES).fill_null(0.5).to_numpy()
    lab = pf._assign(X)
    desc = []
    for j in range(pf.k):
        low = np.argsort(pf.C[j])[:2]
        desc.append("bajo en " + " y ".join(ex.DIM_NAMES[i] for i in low))
    return pl.DataFrame({ID: sc[ID], "perfil": lab.astype(np.int16), "perfil_tasa_b2": pf.rate[lab].round(4),
                         "perfil_desc": [desc[j] for j in lab]})


SEG_GRID = np.linspace(0.005, 0.15, 59)


def segment_of(ctx: Ctx, m: int, ids: pl.Series) -> np.ndarray:
    raw = pl.read_parquet(ctx.data / f"{MONTH}={m}" / "*.parquet", columns=[ID, "mpayroll", "ctrx_quarter"])
    d = pl.DataFrame({ID: ids}).join(raw, on=ID, how="left")
    sal = (d["mpayroll"].fill_null(0) > 0).to_numpy()
    act = d["ctrx_quarter"].fill_null(0).to_numpy()
    return sal.astype(int) * 3 + np.where(act <= 10, 0, np.where(act <= 50, 1, 2))


def _champ_month(ctx: Ctx, m: int) -> dict | None:
    """Puntajes del campeón de un mes ya etiquetado: y, probabilidad sobre el ranking, segmento, curva."""
    f = ctx.scores / ctx.cfg["champion"] / f"fold_{m}.parquet"
    if not f.exists() or not (ctx.frames / f"{m}.parquet").exists():
        return None
    beta = ctx.cfg["train"]["undersample"]
    fr = pl.read_parquet(ctx.frames / f"{m}.parquet", columns=[ID, TARGET])
    df = pl.read_parquet(f).drop("y").join(fr, on=ID, how="left")
    if df[TARGET].null_count() == df.height:
        return None
    y = (df[TARGET] == "BAJA+2").fill_null(False).to_numpy()
    s = score_of(df)
    o = np.argsort(-s, kind="stable")
    pc = calibrate(df["p_base"].to_numpy(), beta)
    prob = np.empty(len(s))
    prob[o] = np.sort(pc)[::-1]
    return {"y": y, "prob": prob, "pc": pc, "seg": segment_of(ctx, m, df[ID]), "o": o, "df": df}


def shadow_policies(ctx: Ctx, m_eval: int) -> dict:
    """Políticas en sombra para el campeón: no deciden el envío, se miden para ver si conviene cambiar la regla."""
    b = ctx.cfg["business"]
    G, C = b["gain"], b["cost"]
    cur = _champ_month(ctx, m_eval)
    if cur is None:
        return {}
    y = cur["y"]
    cv = np.cumsum(np.where(y[cur["o"]], G, -C))
    lo, hi = b["k_range"]
    kr = lambda pc, mult: int(min(max(round(mult * (pc > b["prob_threshold"]).sum()), lo), hi))
    out = {f"sombra_k{int(mu * 100)}": float(cv[kr(cur["pc"], mu) - 1] / 1e6) for mu in (1.0, 1.25, 1.5)}
    n = len(y)
    for fr_ in (0.03, 0.035, 0.04):   # K = fracción fija de la cartera
        out[f"sombra_frac{int(fr_ * 1000)}"] = float(cv[int(min(max(round(fr_ * n), lo), hi)) - 1] / 1e6)
    # corrección por la tasa de BAJA+1 observada en M-1 contra los meses de entrenamiento
    def rate(mm):
        f = ctx.frames / f"{mm}.parquet"
        if not f.exists():
            return None
        t = pl.read_parquet(f, columns=[TARGET])[TARGET]
        return float((t == "BAJA+1").sum() / len(t)) if t.null_count() < len(t) else None
    tr = [rate(add_months(m_eval, -k)) for k in (2, 3, 4)]
    ob = rate(add_months(m_eval, -1))
    if ob is not None and all(x is not None for x in tr):
        r = ob / np.mean(tr)
        pa = cur["pc"] * r / (cur["pc"] * r + 1 - cur["pc"])
        out["sombra_prior"] = float(cv[kr(pa, b["k0_mult"]) - 1] / 1e6)
        out["sombra_prior_r"] = round(float(r), 3)
        # K = 3,5 % modulado por la tasa de BAJA+1 reciente: 3,5 % · √r acotado a [2,6 %, 3,8 %] (propuesta de revisión
        # externa; 2019 no tiene shocks para elegirla, por eso queda en sombra y no decide el envío)
        kf = min(max(0.035 * float(np.sqrt(r)), 0.026), 0.038)
        out["sombra_tasa_b1"] = float(cv[int(min(max(round(kf * n), lo), hi)) - 1] / 1e6)
        out["sombra_tasa_b1_frac"] = round(kf, 4)
    # umbral por segmento (sueldo x actividad), aprendido sólo con meses anteriores ya etiquetados
    prev = [mm for mm in sorted(int(p.stem.split("_")[1]) for p in (ctx.scores / ctx.cfg["champion"]).glob("fold_*.parquet"))
            if mm < m_eval]
    tabs = []
    for mm in prev[-6:]:
        d = _champ_month(ctx, mm)
        if d is None:
            continue
        tabs.append({k: np.array([((d["y"] & (d["seg"] == k) & (d["prob"] > t)).sum() * G -
                                   ((~d["y"]) & (d["seg"] == k) & (d["prob"] > t)).sum() * C) for t in SEG_GRID])
                     for k in range(6)})
    if len(tabs) >= 2:
        send = np.zeros(len(y), bool)
        for k in range(6):
            t = SEG_GRID[np.argmax(sum(tb[k] for tb in tabs))]
            send |= (cur["seg"] == k) & (cur["prob"] > t)
        out["sombra_segmento"] = float((y[send].sum() * G - (~y[send]).sum() * C) / 1e6)
        out["sombra_segmento_K"] = int(send.sum())
    return out


# --------------------------------------------------------------------------- #
# 7. evaluación real (M-2) y temprana (M-1)
# --------------------------------------------------------------------------- #
def evaluate(ctx: Ctx, m_eval: int, hist: pl.DataFrame | None) -> pl.DataFrame:
    b, beta = ctx.cfg["business"], ctx.cfg["train"]["undersample"]
    G, C = b["gain"], b["cost"]
    fr = pl.read_parquet(ctx.frames / f"{m_eval}.parquet", columns=[ID, TARGET])
    rows = []
    for name in list(ctx.cfg["models"]) + (["ensamble"] if ctx.cfg.get("ensamble") else []):
        f = ctx.scores / name / f"fold_{m_eval}.parquet"
        if not f.exists():
            continue
        df = pl.read_parquet(f).drop("y").join(fr, on=ID, how="left")
        y = (df[TARGET] == "BAJA+2").fill_null(False).to_numpy()
        y1 = (df[TARGET] == "BAJA+1").fill_null(False).to_numpy()
        s = score_of(df)
        o = np.argsort(-s, kind="stable")
        cv = np.cumsum(np.where(y[o], G, -C))
        k0, k = choose_k(df, b, beta)
        r = pl.Series(s).rank().to_numpy()
        n1 = y.sum()
        auc = float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))) if 0 < n1 < len(y) else None
        rows.append(dict(foto_mes=m_eval, modelo=name, campeon=name == ctx.cfg["champion"], clientes=len(y), bajas2=int(n1),
                         K=k, ganancia=float(cv[k - 1] / 1e6), ganancia_optima=float(cv.max() / 1e6),
                         K_optimo=int(cv.argmax() + 1), ganancia_meseta=meseta_value(cv, b.get("meseta")),
                         ganancia_10k=float(cv[min(9999, len(cv) - 1)] / 1e6),
                         bajas2_enviadas=int(y[o][:k].sum()), bajas1_enviadas=int(y1[o][:k].sum()),
                         precision=float(y[o][:k].mean()), recall=float(y[o][:k].sum() / max(n1, 1)), auc=auc))
    if rows:
        try:
            sh = shadow_policies(ctx, m_eval)
        except Exception as e:
            log(f"  políticas en sombra no disponibles en {m_eval}: {e}")
            sh = {}
        for r_ in rows:
            if r_["campeon"]:
                r_.update(sh)
    return pl.DataFrame(rows) if rows else pl.DataFrame()


# --------------------------------------------------------------------------- #
# 8. monitoreo: drift y alertas
# --------------------------------------------------------------------------- #
def psi(a: np.ndarray, b_: np.ndarray, bins: int = 10) -> float:
    a, b_ = a[~np.isnan(a)], b_[~np.isnan(b_)]
    if len(a) < 100 or len(b_) < 100:
        return float("nan")
    qs = np.unique(np.quantile(a, np.linspace(0, 1, bins + 1)[1:-1]))
    pa = np.bincount(np.searchsorted(qs, a, side="right"), minlength=len(qs) + 1) / len(a) + 1e-4
    pb = np.bincount(np.searchsorted(qs, b_, side="right"), minlength=len(qs) + 1) / len(b_) + 1e-4
    return float(((pb - pa) * np.log(pb / pa)).sum())


def drift(ctx: Ctx, m: int) -> tuple[dict, pl.DataFrame]:
    store = ctx.store()
    L = add_months(m, -2)
    train = [add_months(L, -i) for i in range(3)]
    cols = [c for c in store.base_cols(m) if c not in bt.DOMAIN]
    tr = pl.concat([store.get(t).select(cols).sample(min(40000, store.get(t).height), seed=t) for t in train if store.has(t)])
    te = store.get(m).select(cols).sample(min(60000, store.get(m).height), seed=m)
    rows = [(c, psi(tr[c].cast(pl.Float64).to_numpy(), te[c].cast(pl.Float64).to_numpy())) for c in cols]
    D = pl.DataFrame(rows, schema=["var", "psi"], orient="row").with_columns(pl.lit(m).alias(MONTH))
    # drift del puntaje del campeón contra el mes anterior
    sc = {}
    for mm in (m, add_months(m, -1)):
        f = ctx.scores / ctx.cfg["champion"] / f"fold_{mm}.parquet"
        if f.exists():
            sc[mm] = calibrate(pl.read_parquet(f, columns=["p_base"])["p_base"].to_numpy(), ctx.cfg["train"]["undersample"])
    s_psi = psi(sc[add_months(m, -1)], sc[m]) if len(sc) == 2 else float("nan")
    q = ctx.cfg["quality"]
    summary = {"vars_drift": int((D["psi"] > q["psi_alert"]).sum()), "psi_mediana": float(D["psi"].median()),
               "psi_puntaje": s_psi, "top_drift": ", ".join(D.drop_nans("psi").sort("psi", descending=True)["var"].head(5).to_list())}
    return summary, D


def build_alerts(ctx: Ctx, row: dict, results: pl.DataFrame) -> list[str]:
    q, b = ctx.cfg["quality"], ctx.cfg["business"]
    al = list(row.get("_alertas", []))
    if row.get("vars_drift", 0) > q["max_vars_drift"]:
        al.append(f"drift: {row['vars_drift']} variables con PSI > {q['psi_alert']} (top: {row.get('top_drift')})")
    if row.get("psi_puntaje", 0) == row.get("psi_puntaje", 0) and row.get("psi_puntaje", 0) > q["psi_score_alert"]:
        al.append(f"la distribución de probabilidades cambió (PSI {row['psi_puntaje']:.2f} contra el mes anterior)")
    if row.get("K") in tuple(b["k_range"]):
        al.append(f"K tocó el límite del rango ({row['K']:,}): revisar k_range")
    if row.get("segundos_total", 0) > q["max_seconds"]:
        al.append(f"el ciclo tardó {row['segundos_total']:.0f} s (límite {q['max_seconds']} s)")
    lf = ctx.state / "labels.parquet"
    if lf.exists():   # tasa de salidas (BAJA+1 del mes anterior) contra la mediana de los 6 meses previos
        lab = pl.read_parquet(lf)   # la BAJA+1 de t se conoce si llegó t+1: tasa = BAJA+1 / clientes del mes
        t = lab.group_by(MONTH).agg(((pl.col(TARGET) == "BAJA+1").fill_null(False).sum() / pl.len()).alias("t")).sort(MONTH)
        t = t.filter(pl.col(MONTH) < row["foto_mes"])
        if t.height >= 4:
            ult, ref = t["t"][-1], t["t"][-7:-1].median()
            if ref and ult < q.get("exit_drop", 0.5) * ref:
                al.append(f"las salidas de clientes cayeron a {ult:.2%} (mediana previa {ref:.2%}): la cantidad de bajas "
                          "puede estar frenada por algo externo; revisar K y leer con cuidado la evaluación de los próximos meses")
    if results.height:
        champ = ctx.cfg["champion"]
        last = results.filter(pl.col("foto_mes") == results["foto_mes"].max())
        best = last.sort("ganancia", descending=True).row(0, named=True)
        if best["modelo"] != champ:
            al.append(f"en {best['foto_mes']} el retador '{best['modelo']}' ganó más que el campeón")
        ch = results.filter(pl.col("modelo") == champ).sort("foto_mes")
        if ch.height >= 3:
            ref = ch["ganancia"][:-1].median()
            if ch["ganancia"][-1] < q["gain_drop"] * ref:
                al.append(f"la ganancia real del campeón cayó a {ch['ganancia'][-1]:.0f} M (mediana previa {ref:.0f} M)")
            eff = ch["ganancia"][-1] / max(ch["ganancia_optima"][-1], 1e-9)
            if eff < q["min_efficiency"]:
                al.append(f"eficiencia real {eff:.0%} de la ganancia óptima en {ch['foto_mes'][-1]}")
    return al


# --------------------------------------------------------------------------- #
# procesamiento de un mes (por etapas, reanudable)
# --------------------------------------------------------------------------- #
def process(ctx: Ctx, m: int, src: Path | None, deadline: float, quiet_history: bool = False) -> bool:
    runf = ctx.state / f"run_{m}.json"
    st = json.loads(runf.read_text()) if runf.exists() else {"mes": m, "etapas": {}, "alertas": [], "modelos": []}
    t_start = time.perf_counter()

    def done(stage, secs, **kw):
        st["etapas"][stage] = round(secs, 1)
        st.update(kw)
        runf.write_text(json.dumps(st, indent=1, default=str))

    for stage in STAGES:
        if stage in st["etapas"]:
            continue
        if stage == "modelos":
            pass   # el tiempo se controla modelo por modelo
        elif time.time() > deadline:
            log(f"pausa en {m} antes de '{stage}' (volver a correr para seguir)")
            return False
        t0 = time.perf_counter()
        if stage == "leer":
            ms = [x for x in ctx.months() if x < m]
            ref = pl.read_parquet(ctx.data / f"{MONTH}={ms[-1]}" / "*.parquet", n_rows=1).columns if ms else None
            if src is not None:
                df, al = read_month_csv(src, m, ref)
                write_month(ctx, df.with_columns(pl.lit(m, pl.Int32).alias(MONTH)), m)
                st["alertas"] += al
            done(stage, time.perf_counter() - t0, filas=int(pl.scan_parquet(ctx.data / f"{MONTH}={m}" / "*.parquet").select(pl.len()).collect().item()))
        elif stage == "calidad":
            df = pl.read_parquet(ctx.data / f"{MONTH}={m}" / "*.parquet")
            cur = month_stats(df, m)
            qf = ctx.state / "quality_stats.parquet"
            past = pl.read_parquet(qf).filter(pl.col(MONTH) < m) if qf.exists() else None
            broken, al = detect_broken(cur, past, ctx.cfg["quality"])
            append_parquet(qf, cur, [MONTH, "var"])
            b = read_broken(ctx)
            b[m] = broken
            save_broken(ctx, b)
            st["alertas"] += al
            done(stage, time.perf_counter() - t0, rotas=len(broken))
        elif stage == "etiquetas":
            lab = labels(ctx)
            lab.write_parquet(ctx.state / "labels.parquet")
            for mm in (add_months(m, -1), add_months(m, -2)):
                if (ctx.frames / f"{mm}.parquet").exists():
                    set_frame_labels(ctx, mm, lab)
            done(stage, time.perf_counter() - t0)
        elif stage == "variables":
            build_frame(ctx, m, read_broken(ctx), pl.read_parquet(ctx.state / "labels.parquet"))
            done(stage, time.perf_counter() - t0)
        elif stage == "modelos":
            for name in ctx.cfg["models"]:
                if any(x["modelo"] == name for x in st["modelos"]):
                    continue
                if ctx.cfg["models"][name].get("solo_contingencia") and not contingencia_activa(ctx, m)[0]:
                    continue   # el respaldo sólo se entrena el mes en que la contingencia se activa (ahorra tiempo)
                if ctx.cfg["models"][name].get("omitir_en_contingencia") and contingencia_activa(ctx, m)[0]:
                    continue   # retador caro: no corre el mes de contingencia, para que el respaldo entre en 15 minutos
                if time.time() > deadline:
                    log(f"pausa en {m} antes del modelo '{name}'")
                    return False
                info = score_month(ctx, name, m, deadline)
                if info is None:
                    return False
                st["modelos"].append(info)
                runf.write_text(json.dumps(st, indent=1, default=str))
                log(f"  {m} · {name}: {info['segundos']} s, {info['variables']} variables")
            build_ensemble(ctx, m)
            nr = max([x.get("sin_rotas") or 0 for x in st["modelos"]] + [0])
            ree = [x["modelo"] for x in st["modelos"] if ctx.cfg["models"].get(x["modelo"], {}).get("reentrena")]
            if nr and ree:
                st["alertas"].append(f"adaptación: {', '.join(ree)} se entrenó sin las {nr} variables rotas del mes")
                if ctx.cfg.get("adapt", {}).get("arrastrar_rotas", False):
                    st["alertas"].append(f"adaptación: en los modelos congelados las {nr} variables rotas se completaron con "
                                         f"el valor de cada cliente en el mes anterior")
            done(stage, sum(x["segundos"] for x in st["modelos"]))
        elif stage == "salida":
            if quiet_history:
                k = write_output_like(ctx, m)
            else:
                k = write_output(ctx, m)
            if k.get("respaldo"):
                st["alertas"].append(k["respaldo"])
            done(stage, time.perf_counter() - t0, **{x: k[x] for x in ("K0", "K", "clientes")},
                 entregado=k.get("entregado", ctx.cfg["champion"]))
        elif stage == "evaluacion":
            res = evaluate(ctx, add_months(m, -2), None)
            if res.height:
                append_parquet(ctx.state / "results.parquet", res, ["foto_mes", "modelo"])
            done(stage, time.perf_counter() - t0, evaluado=add_months(m, -2) if res.height else None)
        elif stage == "monitoreo":
            summ, D = drift(ctx, m)
            append_parquet(ctx.state / "drift.parquet", D, [MONTH, "var"])
            done(stage, time.perf_counter() - t0, **summ)
    # fila de historial
    tot = sum(st["etapas"].values())
    row = {"foto_mes": m, "procesado": time.strftime("%Y-%m-%d %H:%M"), "segundos_total": round(tot, 1),
           **{f"t_{k}": v for k, v in st["etapas"].items()},
           **{k: st.get(k) for k in ("filas", "rotas", "entregado", "K0", "K", "clientes", "evaluado", "vars_drift", "psi_mediana",
                                     "psi_puntaje", "top_drift")},
           **{f"t_modelo_{x['modelo']}": x["segundos"] for x in st["modelos"]}, "_alertas": st["alertas"]}
    rf = ctx.state / "results.parquet"
    al = build_alerts(ctx, row, pl.read_parquet(rf) if rf.exists() else pl.DataFrame())
    row.pop("_alertas")
    row["alertas"] = " | ".join(al)
    row["fase"] = "calentamiento" if quiet_history else "produccion"
    append_parquet(ctx.state / "history.parquet", pl.DataFrame([row]), ["foto_mes"])
    for a in al:
        log(f"  ALERTA {m}: {a}")
    try:   # tablas del panel + reporte del mes (informativo: nunca frena el ciclo)
        from . import panel_data
        t0 = time.perf_counter()
        T = panel_data.build_all(ctx)
        panel_data.build_report(ctx, m, T)
        log(f"  panel y reporte actualizados ({time.perf_counter() - t0:.0f} s)")
    except Exception as e:
        log(f"  no se pudo actualizar el panel: {e.__class__.__name__}: {e}")
    return True


def actualizar(ctx: Ctx, deadline: float, reentrena: bool = False) -> bool:
    """Completa lo que falta en meses ya procesados (p. ej. un modelo nuevo del catálogo): puntajes, ensamble,
    evaluación real y tablas del panel. No toca output/ ni el registro."""
    hf = ctx.state / "history.parquet"
    if not hf.exists():
        log("no hay meses procesados")
        return True
    months = sorted(pl.read_parquet(hf)["foto_mes"].to_list())
    names = [n for n, v in ctx.cfg["models"].items() if reentrena or not v.get("reentrena")]
    for m in months:
        for name in names:
            if ctx.cfg["models"][name].get("solo_contingencia") and not contingencia_activa(ctx, m)[0]:
                continue
            if not (ctx.scores / name / f"fold_{m}.parquet").exists():
                if time.time() > deadline:
                    log("pausa (volver a correr)")
                    return False
                info = score_month(ctx, name, m, deadline)
                if info is None:
                    return False
                log(f"  {m} · {name}: puntuado ({info['segundos']} s)")
        if ctx.cfg.get("ensamble"):
            build_ensemble(ctx, m)
    latest = max(ctx.months())
    for m in months:
        if add_months(m, 2) <= latest:
            res = evaluate(ctx, m, None)
            if res.height:
                append_parquet(ctx.state / "results.parquet", res, ["foto_mes", "modelo"])
    for name in catalog_models(ctx):   # nombres de variables de modelos entrenados antes de guardarlos
        vf = ctx.modelos / name / "variables.json"
        if (ctx.modelos / name / "meta.json").exists() and not vf.exists():
            _, meta = bt.run_fold(ctx.bt, {**model_variant(ctx, name), "_solo_orden": True}, ctx.cfg["catalogo"]["mes_referencia"],
                                  ctx.store())
            vf.write_text(json.dumps(meta["order"]))
    from . import panel_data
    T = panel_data.build_all(ctx, verbose=True)
    for m in months:
        panel_data.build_report(ctx, m, T)
    log("panel actualizado")
    return True


def write_output_like(ctx: Ctx, m: int) -> dict:
    """En el calentamiento no se escribe output/ (no son meses de producción), pero se registra el K."""
    df = pl.read_parquet(ctx.scores / ctx.cfg["champion"] / f"fold_{m}.parquet")
    k0, k = choose_k(df, ctx.cfg["business"], ctx.cfg["train"]["undersample"])
    append_parquet(ctx.state / HIST_F, score_history_rows(ctx, m, k), [MONTH, ID])
    return {"K0": k0, "K": k, "clientes": df.height}


# --------------------------------------------------------------------------- #
# init: historia 2019 + calentamiento
# --------------------------------------------------------------------------- #
def init(ctx: Ctx, deadline: float) -> bool:
    c = ctx.cfg["init"]
    src = Path(c["source_parquet"])
    hist = [m for m in sorted(int(p.name.split("=")[1]) for p in src.glob(f"{MONTH}=*")) if c["first"] <= m <= c["last"]]
    reg = ctx.registry()
    # 1. meses de historia: sin clase, calidad online, etiquetas por presencia, frames
    for m in hist:
        if str(m) in reg["procesados"]:
            continue
        if time.time() > deadline:
            log("pausa en la carga de historia (volver a correr init)")
            return False
        t0 = time.perf_counter()
        df = pl.read_parquet(src / f"{MONTH}={m}" / "*.parquet")
        df = df.drop([x for x in (TARGET,) if x in df.columns]).with_columns(pl.lit(m, pl.Int32).alias(MONTH))
        write_month(ctx, df.select([ID, MONTH] + [x for x in df.columns if x not in (ID, MONTH)]), m)
        cur = month_stats(df, m)
        qf = ctx.state / "quality_stats.parquet"
        past = pl.read_parquet(qf).filter(pl.col(MONTH) < m) if qf.exists() else None
        broken, _ = detect_broken(cur, past, ctx.cfg["quality"])
        append_parquet(qf, cur, [MONTH, "var"])
        b = read_broken(ctx)
        b[m] = broken
        save_broken(ctx, b)
        reg["procesados"][str(m)] = {"fase": "historia", "segundos": round(time.perf_counter() - t0, 1)}
        ctx.save_registry(reg)
        log(f"historia {m}: {df.height:,} clientes, {len(broken)} variables rotas")
    if not (ctx.state / "frames_ok.json").exists():
        lab = labels(ctx)
        lab.write_parquet(ctx.state / "labels.parquet")
        b = read_broken(ctx)
        for m in hist:
            if not (ctx.frames / f"{m}.parquet").exists():
                if time.time() > deadline:
                    log("pausa armando frames (volver a correr init)")
                    return False
                build_frame(ctx, m, b, lab)
        (ctx.state / "frames_ok.json").write_text("{}")
        log("frames de historia listos")
    # 2. variables clave para la historia de 6 meses: AUC univariado SÓLO con meses etiquetados de la historia
    if not (ctx.eda / "auc_univariado.csv").exists():
        key_vars_2019(ctx, [m for m in hist if add_months(m, 2) <= c["last"]])
    # 3. pipeline de entrenamiento: catálogo de modelos congelados (sólo con meses de 2019)
    if not entrenar(ctx, deadline):
        return False
    # 4. calentamiento: se puntúan los meses [warm_from, last] como si el pipeline hubiera estado corriendo
    for m in [x for x in hist if x >= c["warm_from"]]:
        key = f"{m}w"
        if key in reg["procesados"]:
            continue
        ok = process(ctx, m, None, deadline, quiet_history=True)
        if not ok:
            return False
        reg = ctx.registry()
        reg["procesados"][key] = {"fase": "calentamiento"}
        ctx.save_registry(reg)
    log("init completo")
    return True


def key_vars_2019(ctx: Ctx, months: list[int]) -> None:
    store = ctx.store()
    rows = []
    for m in months:
        fr = store.get(m)
        u = np.random.default_rng(m).random(fr.height)
        keep = (fr[TARGET] != "CONTINUA").fill_null(False).to_numpy() | (u < 0.2)
        rows.append(fr.filter(pl.Series(keep)))
    S = pl.concat(rows, how="diagonal_relaxed")
    y = (S[TARGET] == "BAJA+2").to_numpy()
    out = []
    for c in [x for x in S.columns if x not in (ID, TARGET)]:
        x = S[c].cast(pl.Float64).to_numpy()
        ok = ~np.isnan(x)
        if ok.sum() < 100 or y[ok].sum() < 20:
            continue
        r = pl.Series(x[ok]).rank().to_numpy()
        yy = y[ok]
        n1 = yy.sum()
        a = (r[yy].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(yy) - n1))
        out.append((c, float(a), abs(float(a) - 0.5)))
    pl.DataFrame(out, schema=["var", "auc", "fuerza"], orient="row").sort("fuerza", descending=True) \
      .write_csv(ctx.eda / "auc_univariado.csv")
    log(f"variables clave calculadas con {months[0]}-{months[-1]}")


# --------------------------------------------------------------------------- #
# run: procesa los archivos nuevos de input/
# --------------------------------------------------------------------------- #
def run(ctx: Ctx, deadline: float, force: bool = False, quiet: bool = False, only: int | None = None) -> None:
    reg = ctx.registry()
    files = sorted(ctx.input.glob("*.csv"))
    pending = []
    for f in files:
        try:
            m = int(f.stem)
        except ValueError:
            log(f"se ignora {f.name}: el nombre debe ser <yyyymm>.csv")
            continue
        if only is not None and m != only:
            continue
        if str(m) in reg["procesados"] and reg["procesados"][str(m)].get("fase") == "produccion" and not force:
            continue
        pending.append((m, f))
    if not pending:
        if not quiet:
            log("no hay archivos nuevos en input/")
        return
    for m, f in pending:
        last = max(int(k.rstrip("w")) for k in reg["procesados"])
        if m != add_months(last, 1) and str(m) not in reg["procesados"]:
            log(f"ATENCIÓN: {f.name} no es el mes siguiente a {last}; se procesa igual")
        log(f"procesando {f.name}")
        t0 = time.perf_counter()
        t_copia = max(f.stat().st_mtime, f.stat().st_ctime) if not force else time.time()   # Windows: copy conserva la fecha de modificación; ctime = creación de la copia
        #   # cuándo se copió el archivo a input/ (la consigna mide desde ahí)
        if not process(ctx, m, f, deadline):
            return
        hf = ctx.state / "history.parquet"
        h = pl.read_parquet(hf).with_columns(
            pl.when(pl.col("foto_mes") == m).then(pl.lit(round(time.time() - t_copia, 1))).otherwise(
                pl.col("segundos_desde_copia") if "segundos_desde_copia" in pl.read_parquet_schema(hf) else None
            ).alias("segundos_desde_copia"))
        h.write_parquet(hf)
        reg = ctx.registry()
        reg["procesados"][str(m)] = {"fase": "produccion", "archivo": f.name, "fin": time.strftime("%Y-%m-%d %H:%M:%S"),
                                     "segundos": round(time.perf_counter() - t0, 1)}
        if ctx.cfg.get("entrada", {}).get("mover_procesados", True):   # el CSV procesado sale de input/ (respaldo aparte)
            bk = ctx.input.parent / "input_procesados"
            bk.mkdir(exist_ok=True)
            dst = bk / f.name if not (bk / f.name).exists() else bk / f"{f.stem}_{time.strftime('%Y%m%d%H%M%S')}{f.suffix}"
            try:
                import shutil
                shutil.move(str(f), str(dst))
                reg["procesados"][str(m)]["respaldo"] = str(dst.relative_to(ctx.input.parent))
            except OSError as e:
                log(f"no se pudo mover {f.name} a input_procesados/ ({e}); queda en input/ y no se reprocesa")
        ctx.save_registry(reg)
        h = pl.read_parquet(ctx.state / "history.parquet").filter(pl.col("foto_mes") == m).row(0, named=True)
        log(f"{m} listo: K={h['K']:,}, {h['segundos_total']:.0f} s de proceso, {h['segundos_desde_copia']:.0f} s desde la copia "
            f"-> output/churn_{m}.csv")


def watch(ctx: Ctx, every: int) -> None:
    """Queda mirando input/ y procesa cada archivo nuevo apenas aparece (Ctrl+C para salir)."""
    log(f"mirando {ctx.input} cada {every} s (Ctrl+C para salir)")
    while True:
        try:
            run(ctx, 1e18, quiet=True)
            time.sleep(every)
        except KeyboardInterrupt:
            log("fin")
            return


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Pipeline productivo de churn (BAJA+2)")
    ap.add_argument("cmd", choices=["init", "entrenar", "run", "watch", "status", "panel"])
    ap.add_argument("--every", type=int, default=15, help="watch: segundos entre revisiones de input/")
    ap.add_argument("config")
    ap.add_argument("--max-seconds", type=float, default=1e9, help="cortar entre etapas pasado este tiempo (para entornos con límite)")
    ap.add_argument("--seeds", type=int, help="pisar la cantidad de semillas de todos los modelos (pruebas rápidas)")
    ap.add_argument("--threads", type=int, help="pisar la cantidad de hilos de LightGBM")
    ap.add_argument("--force", action="store_true", help="reprocesar meses ya procesados (usar junto con --mes)")
    ap.add_argument("--mes", type=int, help="procesar sólo este mes")
    a = ap.parse_args()
    ctx = Ctx(a.config, a.seeds, a.threads)
    deadline = time.time() + a.max_seconds
    if a.cmd == "init":
        init(ctx, deadline)
    elif a.cmd == "entrenar":
        entrenar(ctx, deadline)
    elif a.cmd == "panel":   # completa puntajes/evaluaciones que falten y reconstruye las tablas del panel
        if entrenar(ctx, deadline):
            actualizar(ctx, deadline)
    elif a.cmd == "run":
        if a.force and a.mes is None:
            sys.exit("--force requiere --mes <yyyymm> (para no reprocesar todo por error)")
        run(ctx, deadline, a.force, only=a.mes)
    elif a.cmd == "watch":
        watch(ctx, a.every)
    else:
        for k, v in ctx.registry()["procesados"].items():
            print(k, v)


if __name__ == "__main__":
    main()
