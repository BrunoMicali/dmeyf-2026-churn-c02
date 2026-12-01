"""Etapa 3 — Target, split temporal, selección de variables, optimización y entrenamiento."""
from __future__ import annotations

import logging
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
import yaml

from .core import Context, step
from .utils import add_months, auc, best_k, clip_k, feature_cols

log = logging.getLogger("churn")

DEFAULT_PARAMS = {
    "objective": "binary", "learning_rate": 0.05, "num_leaves": 63,
    "min_data_in_leaf": 200, "feature_fraction": 0.5, "bagging_fraction": 0.8,
    "bagging_freq": 1, "lambda_l1": 0.0, "lambda_l2": 0.0, "max_bin": 31,
}
FIXED = {"objective": "binary", "verbosity": -1, "num_threads": -1, "force_row_wise": True}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _biz(ctx):
    b = ctx.cfg["business"]
    return b["gain"], b["cost"]


def _k_range(ctx):
    """[k_min, k_max] de envíos permitidos por el reglamento (o None)."""
    return ctx.cfg["business"].get("k_range")


DEFAULT_MEMBERS = [
    {"name": "base",   "positive": ["BAJA+2"],           "intermediate": False},
    {"name": "baja12", "positive": ["BAJA+1", "BAJA+2"], "intermediate": True},
    {"name": "baja1",  "positive": ["BAJA+1"],           "intermediate": True},
]


def _members(ctx: Context) -> list[dict]:
    """Miembros del ensamble. Si el paso `members` está apagado: un único modelo con
    los positivos de `target.positive_train` (comportamiento anterior)."""
    if ctx.artifacts.get("members"):
        return ctx.artifacts["members"]
    pos = ctx.cfg["train"]["target"].get("positive_train", ["BAJA+1", "BAJA+2"])
    return [{"name": "main", "positive": pos, "intermediate": False}]


def _features(ctx: Context) -> list[str]:
    if ctx.artifacts.get("selected_features"):
        return ctx.artifacts["selected_features"]
    f = ctx.cfg["run"].get("params_file")
    if ctx.cfg["run"].get("use_saved_features") and f and Path(f).exists():
        saved = yaml.safe_load(Path(f).read_text()).get("features")
        if saved:
            missing = set(saved) - set(ctx.df.columns)
            if missing:
                raise ValueError(f"Faltan {len(missing)} features guardadas, ej: {sorted(missing)[:5]}")
            return saved
    return feature_cols(ctx.df, ctx.cfg)


def _matrix(ctx: Context, months: list[int], undersample: bool, feats: list[str] | None = None):
    m = ctx.cfg["data"]["month_col"]
    df = ctx.df.filter(pl.col(m).is_in(months))
    us = ctx.artifacts.get("undersampling")
    if undersample and us:
        rng = np.random.default_rng(us["seed"])
        keep = (df["target"].to_numpy() == 1) | (rng.random(df.height) < us["ratio"])
        df = df.filter(pl.Series(keep))
    feats = feats or _features(ctx)
    X = df.select(feats).to_numpy().astype(np.float32, copy=False)
    return X, df["target"].to_numpy(), df["target_eval"].to_numpy(), df, feats


def _seeds(ctx: Context) -> list[int]:
    s = ctx.artifacts.get("seeds")
    return s if s else [ctx.cfg["run"].get("seed", 102191)]


def _params(ctx: Context) -> tuple[dict, int]:
    if "best_params" in ctx.artifacts:
        return ctx.artifacts["best_params"], ctx.artifacts["best_rounds"]
    f = ctx.cfg["run"].get("params_file")
    if f and Path(f).exists():
        saved = yaml.safe_load(Path(f).read_text()) or {}
        if "params" in saved:
            log.info(f"[params] usando hiperparámetros guardados en {f}")
            return saved["params"], saved["rounds"]
    log.info("[params] usando DEFAULT_PARAMS")
    return DEFAULT_PARAMS, 500


def _save_params_file(ctx: Context, **updates) -> None:
    """Actualiza params_file sin pisar lo que no se cambia (params, rounds, features)."""
    f = ctx.cfg["run"].get("params_file")
    if not f:
        return
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    data = yaml.safe_load(f.read_text()) if f.exists() else {}
    data.update(updates)
    f.write_text(yaml.safe_dump(data))
    (ctx.run_dir / f.name).write_text(yaml.safe_dump(data))


def _member_matrix(ctx: Context, months: list[int], inter: list[int], positive: list[str],
                   feats: list[str], sample_seed: int):
    """Matriz de entrenamiento de un miembro. En los meses `inter` sólo BAJA+1 es positivo.
    El muestreo cambia con la semilla (como el hash de id+mes+semilla del modelo base)."""
    d = ctx.cfg["data"]
    m, tc = d["month_col"], d["target_col"]
    df = ctx.df.filter(pl.col(m).is_in(list(months) + list(inter)))
    pos_inter = [c for c in positive if c == "BAJA+1"]
    y = pl.when(pl.col(m).is_in(inter)).then(pl.col(tc).is_in(pos_inter)).otherwise(pl.col(tc).is_in(positive))
    df = df.with_columns(y.fill_null(False).cast(pl.Int8).alias("_y"))
    us = ctx.artifacts.get("undersampling")
    if us:
        rng = np.random.default_rng(us["seed"] + sample_seed)
        keep = (df["_y"].to_numpy() == 1) | (rng.random(df.height) < us["ratio"])
        df = df.filter(pl.Series(keep))
    return df.select(feats).to_numpy().astype(np.float32, copy=False), df["_y"].to_numpy()


def _rank01(x: np.ndarray) -> np.ndarray:
    return pl.Series(x).rank("average").to_numpy() / len(x)


def _fit_predict(ctx: Context, train_months: list[int], inter_months: list[int],
                 pred_months: list[int], feats: list[str], params: dict, rounds: int):
    """Entrena cada miembro con cada semilla y puntúa `pred_months`.
    Devuelve (puntaje en [0,1], [(miembro, semilla, modelo)], dataframe de los meses puntuados)."""
    m = ctx.cfg["data"]["month_col"]
    dfp = ctx.df.filter(pl.col(m).is_in(pred_months))
    Xp = dfp.select(feats).to_numpy().astype(np.float32, copy=False)
    mems, models, per_seed = _members(ctx), [], []
    for s in _seeds(ctx):
        ranks = []
        for mem in mems:
            X, y = _member_matrix(ctx, train_months, inter_months if mem.get("intermediate") else [],
                                  mem["positive"], feats, s)
            mdl = lgb.train({**params, **FIXED, "seed": s}, lgb.Dataset(X, label=y), num_boost_round=rounds)
            ranks.append(_rank01(mdl.predict(Xp)))
            models.append((mem["name"], s, mdl))
            log.info(f"[fit] seed={s} miembro={mem['name']} filas={len(y):,} positivos={int(y.sum()):,}")
        per_seed.append(np.mean(ranks, axis=0))
    return np.mean(per_seed, axis=0), models, dfp


# --------------------------------------------------------------------------- #
# pasos
# --------------------------------------------------------------------------- #
@step("train", "target")
def target(ctx: Context, p: dict) -> Context:
    """target      = positivos para entrenar (por defecto BAJA+1 y BAJA+2)
       target_eval = positivos para medir ganancia (BAJA+2)"""
    tc = ctx.cfg["data"]["target_col"]
    pos_train = p.get("positive_train", ["BAJA+1", "BAJA+2"])
    pos_eval = p.get("positive_eval", ["BAJA+2"])
    ctx.df = ctx.df.with_columns(
        pl.col(tc).is_in(pos_train).fill_null(False).cast(pl.Int8).alias("target"),
        pl.col(tc).is_in(pos_eval).fill_null(False).cast(pl.Int8).alias("target_eval"))
    return ctx


SPLIT_KEYS = ("train", "valid", "test", "final_train", "predict", "inter_eval", "inter_final")
HISTORY_KEYS = ("train", "valid", "final_train", "inter_eval", "inter_final")


@step("train", "split", requires=["train.target"])
def split(ctx: Context, p: dict) -> Context:
    """Define los meses de cada rol.
      train / valid   : entrenamiento y validación (Optuna). test: holdout de `evaluate`.
      final_train     : meses para el modelo final. predict: mes a predecir.
      inter_eval / inter_final : mes intermedio (sólo BAJA+1 conocida) que usan los miembros
                        con `intermediate: true`, para `evaluate` y para `final`.
    require_history: descarta de entrenamiento los meses sin el mes anterior en los datos
    (sus lags/deltas/ventanas quedarían vacíos)."""
    m = ctx.cfg["data"]["month_col"]
    have = set(ctx.df[m].unique().to_list())
    sp = {k: list(p.get(k, [])) for k in SPLIT_KEYS}
    for k, months in sp.items():
        miss = set(months) - have
        if miss:
            raise ValueError(f"split.{k}: meses inexistentes en los datos {sorted(miss)}")
    for a, b in (("inter_eval", "train"), ("inter_eval", "valid"), ("inter_final", "final_train")):
        both = set(sp[a]) & set(sp[b])
        if both:
            raise ValueError(f"split: {sorted(both)} está en '{a}' y en '{b}'")

    dropped = {}
    if p.get("require_history", True):
        for k in HISTORY_KEYS:
            keep = [x for x in sp[k] if add_months(x, -1) in have]
            if len(keep) != len(sp[k]):
                dropped[k] = sorted(set(sp[k]) - set(keep))
            sp[k] = keep
        if dropped:
            log.info(f"[split] meses sin historia, excluidos del entrenamiento: {dropped}")
    ctx.metrics["months_without_history_dropped"] = sum(len(v) for v in dropped.values())
    ctx.artifacts["split"] = sp
    return ctx


@step("train", "members", requires=["train.target"])
def members(ctx: Context, p: dict) -> Context:
    """Ensamble de miembros LightGBM binarios con distinto positivo y meses.
    - positive    : clases que cuentan como 1.
    - intermediate: suma el mes intermedio; ahí sólo cuenta BAJA+1 (la BAJA+2 aún no se conoce).
    Cada miembro entrena con TODOS sus positivos y una muestra del resto (undersampling).
    El puntaje es el promedio de rangos entre miembros (por semilla) y luego entre semillas."""
    lst = p.get("list") or DEFAULT_MEMBERS
    for mem in lst:
        if "name" not in mem or not mem.get("positive"):
            raise ValueError(f"members.list: cada miembro necesita 'name' y 'positive' ({mem})")
    ctx.artifacts["members"] = lst
    return ctx


@step("train", "undersampling", requires=["train.target"])
def undersampling(ctx: Context, p: dict) -> Context:
    """Conserva todos los positivos y una fracción `ratio` del resto. Sólo en entrenamiento."""
    ctx.artifacts["undersampling"] = {"ratio": p.get("ratio", 0.1), "seed": p.get("seed", 1)}
    return ctx


@step("train", "semillerio")
def semillerio(ctx: Context, p: dict) -> Context:
    rng = np.random.default_rng(p.get("base_seed", 102191))
    ctx.artifacts["seeds"] = rng.integers(1, 10**6, p.get("n", 10)).tolist()
    return ctx


@step("train", "canaritos", requires=["train.split"])
def canaritos(ctx: Context, p: dict) -> Context:
    """Selección por canaritos con votación entre semillas.

    En cada semilla se agregan `n` columnas de ruido nuevas y se entrena un LightGBM rápido.
    Una variable recibe un voto si su importancia (gain) supera al canarito de referencia
    (`cut`: max | median). Se conservan las que obtienen al menos `min_votes` (fracción)
    de los votos."""
    sp = ctx.artifacts["split"]
    X, y, _, _, feats = _matrix(ctx, sp["train"], undersample=True, feats=feature_cols(ctx.df, ctx.cfg))
    n, n_seeds = p.get("n", 20), p.get("seeds", 5)
    min_votes = p.get("min_votes", 0.5)
    rng = np.random.default_rng(p.get("seed", 7))
    nf = len(feats)
    Xc = np.empty((X.shape[0], nf + n), dtype=np.float32)   # se reserva una vez
    Xc[:, :nf] = X
    del X
    votes, gains = np.zeros(nf, dtype=int), np.zeros(nf)
    for i in range(n_seeds):
        Xc[:, nf:] = rng.random((Xc.shape[0], n), dtype=np.float32)   # ruido nuevo
        params = {**DEFAULT_PARAMS, **FIXED, "seed": int(rng.integers(1, 10**6)), **p.get("params", {})}
        mdl = lgb.train(params, lgb.Dataset(Xc, label=y), num_boost_round=p.get("rounds", 200))
        imp = mdl.feature_importance("gain")
        canary = imp[nf:]
        thr = canary.max() if p.get("cut", "max") == "max" else np.median(canary)
        votes += imp[:nf] > thr
        gains += imp[:nf]
        log.info(f"[canaritos] semilla {i + 1}/{n_seeds}: {(imp[:nf] > thr).sum()} superan al canarito")

    keep = votes >= np.ceil(min_votes * n_seeds)
    selected = [f for f, k in zip(feats, keep) if k]
    pl.DataFrame({"feature": feats, "votes": votes, "gain_mean": gains / n_seeds, "selected": keep}) \
      .sort(["votes", "gain_mean"], descending=True).write_csv(ctx.run_dir / "canaritos_importance.csv")
    ctx.artifacts["selected_features"] = selected
    ctx.metrics.update({"features_in": nf, "features_selected": len(selected), "canaritos_seeds": n_seeds})
    _save_params_file(ctx, features=selected)   # disponible para el perfil mensual aunque Optuna esté apagado
    log.info(f"[canaritos] {nf} → {len(selected)} features (≥ {int(np.ceil(min_votes * n_seeds))}/{n_seeds} votos)")
    return ctx


@step("train", "optuna", requires=["train.split"])
def optuna_search(ctx: Context, p: dict) -> Context:
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    sp, (gain, cost) = ctx.artifacts["split"], _biz(ctx)
    Xtr, ytr, _, _, feats = _matrix(ctx, sp["train"], undersample=True)
    Xva, _, yva_eval, _, _ = _matrix(ctx, sp["valid"], undersample=False, feats=feats)
    dtr = lgb.Dataset(Xtr, label=ytr, free_raw_data=False)
    dva = lgb.Dataset(Xva, label=yva_eval, reference=dtr, free_raw_data=False)

    def feval(preds, data):
        _, g = best_k(data.get_label(), preds, gain, cost, k_range=_k_range(ctx))
        return "ganancia", g, True

    def objective(trial):
        params = {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.15, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 8, 1024, log=True),
            "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 20, 5000, log=True),
            "feature_fraction": trial.suggest_float("feature_fraction", 0.1, 1.0),
            "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
            "bagging_freq": 1,
            "lambda_l1": trial.suggest_float("lambda_l1", 1e-3, 10, log=True),
            "lambda_l2": trial.suggest_float("lambda_l2", 1e-3, 10, log=True),
            "max_bin": 31,
        }
        mdl = lgb.train({**params, **FIXED, "seed": 1, "metric": "None"}, dtr,
                        num_boost_round=p.get("max_rounds", 2000), valid_sets=[dva], feval=feval,
                        callbacks=[lgb.early_stopping(p.get("early_stopping", 100), verbose=False)])
        trial.set_user_attr("rounds", mdl.best_iteration)
        return mdl.best_score["valid_0"]["ganancia"]

    if (p.get("storage") or "").startswith("sqlite:///"):
        Path(p["storage"].removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    study = optuna.create_study(direction="maximize", study_name=p.get("study_name", "churn"),
                                storage=p.get("storage") or None, load_if_exists=True,
                                sampler=optuna.samplers.TPESampler(seed=p.get("seed", 1)))
    study.optimize(objective, n_trials=p.get("trials", 50), timeout=p.get("timeout"))
    best = {**DEFAULT_PARAMS, **study.best_params}
    rounds = study.best_trial.user_attrs["rounds"]
    ctx.artifacts.update(best_params=best, best_rounds=rounds)
    ctx.metrics.update(optuna_best_ganancia=study.best_value, optuna_trials=len(study.trials))
    study.trials_dataframe().to_csv(ctx.run_dir / "optuna_trials.csv", index=False)

    _save_params_file(ctx, params=best, rounds=rounds, features=feats)
    log.info(f"[optuna] mejor ganancia valid = {study.best_value:,.0f}  rounds={rounds}")
    return ctx


@step("train", "evaluate", requires=["train.split"])
def evaluate(ctx: Context, p: dict) -> Context:
    """Entrena con train+valid (+ mes intermedio) y mide en test. Define el k óptimo de envíos,
    restringido a business.k_range."""
    sp, (gain, cost) = ctx.artifacts["split"], _biz(ctx)
    params, rounds = _params(ctx)
    feats = _features(ctx)
    score, models, dfte = _fit_predict(ctx, sp["train"] + sp["valid"], sp["inter_eval"], sp["test"],
                                       feats, params, rounds)
    yte = dfte["target_eval"].to_numpy()
    k, g = best_k(yte, score, gain, cost, smooth=p.get("smooth", 0), k_range=_k_range(ctx))
    ctx.artifacts.update(k_ratio=k / len(yte), eval_score=score)
    ctx.metrics.update(test_ganancia=g, test_k=k, test_auc=auc(yte, score),
                       test_k_ratio=k / len(yte), test_pos=int(yte.sum()))
    imp = np.mean([mdl.feature_importance("gain") for _, _, mdl in models], axis=0)
    pl.DataFrame({"feature": feats, "gain": imp}).sort("gain", descending=True) \
      .write_csv(ctx.run_dir / "feature_importance.csv")
    log.info(f"[evaluate] test ganancia={g:,.0f}  k={k}  auc={ctx.metrics['test_auc']:.4f}")
    return ctx


@step("train", "final", requires=["train.split"])
def final(ctx: Context, p: dict) -> Context:
    """Entrena con final_train (+ mes intermedio) y genera la lista de envíos del mes a predecir.
    K = k fijo, o la proporción óptima de `evaluate` × clientes; siempre dentro de business.k_range."""
    sp = ctx.artifacts["split"]
    params, rounds = _params(ctx)
    feats = _features(ctx)
    score, models, dfp = _fit_predict(ctx, sp["final_train"], sp["inter_final"], sp["predict"],
                                      feats, params, rounds)

    k_raw = p.get("k") or round(ctx.artifacts.get("k_ratio", p.get("k_ratio_default", 0.06)) * len(score))
    k = clip_k(k_raw, _k_range(ctx))
    if k != k_raw:
        log.warning(f"[final] K={k_raw} fuera de k_range {_k_range(ctx)} → se usa {k}")
    idc, m = ctx.cfg["data"]["id_col"], ctx.cfg["data"]["month_col"]
    out = dfp.select(idc, m).with_columns(score=pl.Series(score)) \
             .sort("score", descending=True).with_row_index("rank", offset=1) \
             .with_columns(Predicted=(pl.col("rank") <= k).cast(pl.Int8))
    out.write_parquet(ctx.run_dir / "scores.parquet")
    out.select(idc, "Predicted").write_csv(ctx.run_dir / "envios.csv")
    # formato de entrega de la cátedra: ids, uno por línea, sin encabezado
    out.filter(pl.col("Predicted") == 1).select(idc).write_csv(ctx.run_dir / f"entrega_k{k}.csv", include_header=False)

    mdir = ctx.run_dir / "models"
    mdir.mkdir(exist_ok=True)
    for i, (name, seed, mdl) in enumerate(models):
        mdl.save_model(str(mdir / f"lgbm_{name}_{seed}.txt"))
    (mdir / "meta.yaml").write_text(yaml.safe_dump(
        {"features": feats, "params": params, "rounds": rounds, "k": int(k), "k_raw": int(k_raw),
         "k_ratio": float(k / len(score)), "seeds": _seeds(ctx), "members": _members(ctx),
         "train_months": sp["final_train"], "inter_months": sp["inter_final"]}))
    ctx.metrics.update(final_k=int(k), final_k_raw=int(k_raw), final_rows=len(score), final_models=len(models))
    log.info(f"[final] {len(score):,} clientes, {k} envíos → {ctx.run_dir / 'envios.csv'}")
    return ctx
