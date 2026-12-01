"""Núcleo del pipeline: configuración, registro de pasos, switches, caché y runner."""
from __future__ import annotations

import hashlib
import json
import logging
import pickle
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import polars as pl
import yaml

log = logging.getLogger("churn")

STAGES = ["quality", "features", "train"]   # orden de ejecución
CACHEABLE = ["quality", "features"]          # etapas cuya salida se cachea


# --------------------------------------------------------------------------- #
# Contexto que viaja entre pasos
# --------------------------------------------------------------------------- #
@dataclass
class Context:
    cfg: dict
    run_dir: Path
    df: pl.DataFrame | None = None
    artifacts: dict = field(default_factory=dict)   # objetos (listas, modelos, params)
    metrics: dict = field(default_factory=dict)     # números para tracking / dashboard
    timings: dict = field(default_factory=dict)

    def save_json(self, name: str, obj) -> Path:
        p = self.run_dir / name
        p.write_text(json.dumps(obj, indent=2, default=str))
        return p


# --------------------------------------------------------------------------- #
# Registro de pasos
# --------------------------------------------------------------------------- #
STEPS: dict[tuple[str, str], tuple[Callable, list[str]]] = {}


def step(stage: str, name: str, requires: list[str] | None = None):
    """Registra un paso. `requires` = lista de 'stage.name' que deben estar encendidos."""
    def deco(fn: Callable[[Context, dict], Context]):
        STEPS[(stage, name)] = (fn, requires or [])
        return fn
    return deco


# --------------------------------------------------------------------------- #
# Configuración
# --------------------------------------------------------------------------- #
def load_config(path: str | Path, overrides: list[str] | None = None) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    for ov in overrides or []:
        key, _, raw = ov.partition("=")
        node = cfg
        *parents, leaf = key.split(".")
        for k in parents:
            node = node.setdefault(k, {})
        node[leaf] = yaml.safe_load(raw)
    return cfg


def enabled(cfg: dict, stage: str, name: str) -> bool:
    return bool(cfg.get(stage, {}).get(name, {}).get("enabled", False))


def validate(cfg: dict) -> None:
    """Falla antes de correr si un switch encendido depende de uno apagado o inexistente."""
    errors = []
    for stage in STAGES:
        for name, params in (cfg.get(stage) or {}).items():
            if (stage, name) not in STEPS:
                errors.append(f"'{stage}.{name}' está en el config pero no existe como paso")
                continue
            if not params.get("enabled", False):
                continue
            for req in STEPS[(stage, name)][1]:
                s, n = req.split(".")
                if not enabled(cfg, s, n):
                    errors.append(f"'{stage}.{name}' requiere '{req}' encendido")
    if errors:
        raise ValueError("Config inválido:\n  - " + "\n  - ".join(errors))


# --------------------------------------------------------------------------- #
# Caché por etapa
# --------------------------------------------------------------------------- #
def _source_fingerprint(path: str) -> str:
    p = Path(path)
    files = sorted(p.rglob("*.parquet")) if p.is_dir() else [p]
    return "|".join(f"{f}:{f.stat().st_size}:{int(f.stat().st_mtime)}" for f in files)


def stage_key(cfg: dict, stage: str) -> str:
    """Hash de: datos de origen + config de data + config de todas las etapas hasta `stage`."""
    upto = STAGES[: STAGES.index(stage) + 1]
    payload = {
        "src": _source_fingerprint(cfg["data"]["parquet_path"]),
        "data": cfg["data"],
        **{s: cfg.get(s) for s in upto},
    }
    return hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _cache_dir(cfg: dict, stage: str) -> Path:
    return Path(cfg["run"]["cache_dir"]) / f"{stage}_{stage_key(cfg, stage)}"


def save_cache(ctx: Context, stage: str) -> None:
    d = _cache_dir(ctx.cfg, stage)
    d.mkdir(parents=True, exist_ok=True)
    ctx.df.write_parquet(d / "df.parquet", compression="zstd")
    with open(d / "artifacts.pkl", "wb") as f:
        pickle.dump({"artifacts": ctx.artifacts, "metrics": ctx.metrics}, f)


def load_cache(ctx: Context, stage: str) -> bool:
    d = _cache_dir(ctx.cfg, stage)
    if not (d / "df.parquet").exists():
        return False
    ctx.df = pl.read_parquet(d / "df.parquet")
    with open(d / "artifacts.pkl", "rb") as f:
        saved = pickle.load(f)
    ctx.artifacts.update(saved["artifacts"])
    ctx.metrics.update(saved["metrics"])
    return True


# --------------------------------------------------------------------------- #
# Runner
# --------------------------------------------------------------------------- #
def load_data(cfg: dict) -> pl.DataFrame:
    d = cfg["data"]
    path = Path(d["parquet_path"])
    src = str(path / "**" / "*.parquet") if path.is_dir() else str(path)
    lf = pl.scan_parquet(src, hive_partitioning=path.is_dir())
    months = d.get("months")
    if months:  # sólo los meses que se usan → menos memoria
        lf = lf.filter(pl.col(d["month_col"]).is_in(months))
    return lf.sort([d["id_col"], d["month_col"]]).collect()


def run(cfg: dict, stages: list[str] | None = None) -> Context:
    validate(cfg)
    stages = stages or STAGES
    run_dir = Path(cfg["run"]["output_dir"]) / time.strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    ctx = Context(cfg=cfg, run_dir=run_dir)
    t_total = time.perf_counter()

    # ¿Hay caché de la etapa cacheable más avanzada?
    start = 0
    if cfg["run"].get("use_cache", True):
        for stage in reversed([s for s in CACHEABLE if s in stages]):
            if load_cache(ctx, stage):
                start = stages.index(stage) + 1
                log.info(f"[cache] hit '{stage}' → salto hasta acá")
                break
    if ctx.df is None:
        t = time.perf_counter()
        ctx.df = load_data(cfg)
        ctx.timings["load_data"] = round(time.perf_counter() - t, 2)
        log.info(f"[data] {ctx.df.height:,} filas × {ctx.df.width} cols")

    for stage in stages[start:]:
        for name, params in (cfg.get(stage) or {}).items():
            if not params.get("enabled", False):
                log.info(f"[skip] {stage}.{name}")
                continue
            fn, _ = STEPS[(stage, name)]
            t = time.perf_counter()
            ctx = fn(ctx, params)
            secs = round(time.perf_counter() - t, 2)
            ctx.timings[f"{stage}.{name}"] = secs
            log.info(f"[done] {stage}.{name}  {secs}s  shape={ctx.df.shape}")
        if stage in CACHEABLE and cfg["run"].get("use_cache", True):
            save_cache(ctx, stage)

    ctx.timings["total"] = round(time.perf_counter() - t_total, 2)
    ctx.save_json("metrics.json", ctx.metrics)
    ctx.save_json("timings.json", ctx.timings)
    _track(ctx)
    return ctx


def _track(ctx: Context) -> None:
    """Loguea en MLflow si está instalado y encendido en el config."""
    if not ctx.cfg["run"].get("mlflow", False):
        return
    try:
        import mlflow
    except ImportError:
        log.warning("mlflow no instalado: se omite el tracking")
        return
    flat = {}
    for stage in STAGES:
        for name, params in (ctx.cfg.get(stage) or {}).items():
            for k, v in params.items():
                flat[f"{stage}.{name}.{k}"] = str(v)[:250]
    with mlflow.start_run(run_name=ctx.run_dir.name):
        mlflow.log_params(flat)
        mlflow.log_metrics({k: v for k, v in ctx.metrics.items() if isinstance(v, (int, float))})
        mlflow.log_metrics({f"time.{k}": v for k, v in ctx.timings.items()})
        mlflow.log_artifacts(str(ctx.run_dir))
