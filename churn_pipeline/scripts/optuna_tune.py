"""Optuna para los hiperparámetros de LightGBM (reanudable, por tandas cortas).

Uso:
  python scripts/optuna_tune.py config/c02_ladder.yaml --variant E6 --folds 202010,202012,202102 --max-seconds 140
  (repetir hasta completar --trials; al final escribe ../optuna_c02_best.yaml)

- Se ajusta con el miembro base (BAJA+2), 1 semilla y las mismas variables que la variante.
- Objetivo: ganancia media con K en `ladder_meseta`, promediada en los folds de ajuste.
- Las matrices de cada fold se arman una vez y quedan en disco (cache/), así cada prueba sólo entrena.
- Las demás folds de desarrollo quedan como control limpio (no se usan para elegir).
- La primera prueba es la configuración actual (C01), para que el estudio arranque desde ahí.
"""
import argparse
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import optuna
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn import backtest as bt  # noqa: E402
from churn import fe_month as fe  # noqa: E402
from churn.utils import add_months  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--variant", default="E6")
ap.add_argument("--folds", default="202010,202012,202102")
ap.add_argument("--trials", type=int, default=40)
ap.add_argument("--max-seconds", type=float, default=140)
ap.add_argument("--study", help="nombre del estudio (por defecto lgbm_<variante>)")
ap.add_argument("--db", help="archivo SQLite del estudio (por defecto ../optuna_c02.db; en la VM usar uno local, p. ej. ~/optuna_c02.db)")
a = ap.parse_args()
t0 = time.perf_counter()
cfg = bt.load_cfg(a.config)
v = cfg["variants"][a.variant]
folds = [int(x) for x in a.folds.split(",")]
root = Path(cfg["out"]).parent
cache = root / "optuna_cache"
cache.mkdir(parents=True, exist_ok=True)
G, C = cfg["business"]["gain"], cfg["business"]["cost"]
k0, k1 = cfg.get("ladder_meseta", [8000, 12000])
seed = cfg["seeds"][0]


def build(T):
    """Matriz de entrenamiento (miembro base) y del mes T, con las variables de la variante."""
    store = bt.store_for(cfg, v)
    ratio, lags = cfg["undersample"], tuple(v.get("lags", [1, 2]))
    L, need = add_months(T, -2), max(lags, default=0)
    train = [t for t in [add_months(L, -i) for i in range(v["n_train"])][::-1] if store.has(t) and store.has(add_months(t, -need))]
    inter = [add_months(T, -1)]
    base_cols = store.base_cols(T)
    if not v.get("dominio", True):
        base_cols = [c for c in base_cols if c not in bt.DOMAIN]
    lag_cols = [c for c in base_cols if c not in fe.STATIC]
    order = fe.feature_order(base_cols, lag_cols, lags)
    extra = None
    if v.get("hist6"):                       # forma de la serie de 6 meses (modelo campeón H1)
        hs = bt.HistShape(store, bt.key_vars(cfg, v["hist6"].get("vars", 30)), v["hist6"].get("n", 6))
        extra, order = hs, order + hs.cols()
    U = bt.train_union(store, train, inter, seed, ratio, lag_cols, lags, order, (), None, extra)
    X, y = bt.member_matrix(U, ["BAJA+2"], False, ratio, "base")
    fr = store.get(T)
    XTdf = fe.with_history(fr, T, store, lag_cols, lags)
    XTdf = extra(XTdf, T) if extra is not None else XTdf
    XT = XTdf.select(order).to_numpy().astype(np.float32)
    yT = (fr[fe.TARGET] == "BAJA+2").fill_null(False).to_numpy().astype(np.int8)
    np.save(cache / f"X_{T}.npy", X)
    np.save(cache / f"y_{T}.npy", y)
    np.save(cache / f"XT_{T}.npy", XT)
    np.save(cache / f"yT_{T}.npy", yT)


for T in folds:
    if not (cache / f"yT_{T}.npy").exists():
        if time.perf_counter() - t0 > a.max_seconds:
            print("[pausa] volvé a correr el mismo comando para continuar")
            sys.exit(0)
        build(T)
        print(f"  matrices {T} listas ({time.perf_counter() - t0:.0f}s)", flush=True)


def meseta(y, s):
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")] == 1, G, -C))
    return cv[k0 - 1:k1].mean() / 1e6


def objective(trial):
    p = dict(
        objective="binary", verbosity=-1, force_row_wise=True, num_threads=cfg.get("threads", 2), seed=seed,
        max_bin=63, bagging_freq=1,
        learning_rate=trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
        num_leaves=trial.suggest_int("num_leaves", 8, 256, log=True),
        min_data_in_leaf=trial.suggest_int("min_data_in_leaf", 20, 2000, log=True),
        feature_fraction=trial.suggest_float("feature_fraction", 0.05, 0.9),
        bagging_fraction=trial.suggest_float("bagging_fraction", 0.3, 1.0),
        lambda_l1=trial.suggest_float("lambda_l1", 1e-3, 10, log=True),
        lambda_l2=trial.suggest_float("lambda_l2", 1e-3, 10, log=True),
    )
    rounds = trial.suggest_int("rounds", 100, 1200, log=True)
    vals = []
    for i, T in enumerate(folds):
        X, y = np.load(cache / f"X_{T}.npy"), np.load(cache / f"y_{T}.npy")
        mdl = lgb.train(p, lgb.Dataset(X, label=y), num_boost_round=rounds)
        del X
        XT = np.load(cache / f"XT_{T}.npy", mmap_mode="r")
        s = np.concatenate([mdl.predict(np.asarray(XT[j:j + 40_000])) for j in range(0, XT.shape[0], 40_000)])
        vals.append(meseta(np.load(cache / f"yT_{T}.npy"), s))
        trial.report(float(np.mean(vals)), i)
        if trial.should_prune():
            raise optuna.TrialPruned()
    trial.set_user_attr("por_fold", [round(x, 2) for x in vals])
    return float(np.mean(vals))


db = Path(a.db).expanduser() if a.db else root / "optuna_c02.db"
storage = f"sqlite:///{db.as_posix()}"
study = optuna.create_study(study_name=a.study or f"lgbm_{a.variant}", storage=storage, direction="maximize", load_if_exists=True,
                            sampler=optuna.samplers.TPESampler(seed=20261110, n_startup_trials=10),
                            pruner=optuna.pruners.MedianPruner(n_startup_trials=8, n_warmup_steps=0))
optuna.logging.set_verbosity(optuna.logging.WARNING)
# cada tanda es un proceso nuevo: semilla distinta por tanda, si no el muestreo aleatorio inicial se repite
study.sampler = optuna.samplers.TPESampler(seed=20261110 + len(study.trials), n_startup_trials=10)
if len(study.trials) == 0:
    P = cfg["params"]
    study.enqueue_trial(dict(learning_rate=P["learning_rate"], num_leaves=P["num_leaves"], min_data_in_leaf=P["min_data_in_leaf"],
                             feature_fraction=P["feature_fraction"], bagging_fraction=P["bagging_fraction"],
                             lambda_l1=P["lambda_l1"], lambda_l2=P["lambda_l2"], rounds=cfg.get("rounds", 275)))

while True:
    done = [t for t in study.trials if t.state.is_finished()]
    if len(done) >= a.trials:
        break
    if time.perf_counter() - t0 > a.max_seconds:
        print(f"[pausa] {len(done)}/{a.trials} pruebas; mejor hasta ahora {study.best_value:.1f} M" if done else "[pausa]")
        sys.exit(0)
    study.optimize(objective, n_trials=1)
    t = study.trials[-1]
    print(f"  prueba {t.number}: {t.state.name} {t.value if t.value is not None else ''} ({time.perf_counter() - t0:.0f}s)", flush=True)

best = study.best_trial
first = study.trials[0]
out = {"variant": a.variant, "folds_ajuste": folds, "pruebas": len(study.trials),
       "meseta_C01": first.value, "meseta_mejor": best.value, "por_fold_mejor": best.user_attrs.get("por_fold"),
       "params": {k: v_ for k, v_ in best.params.items() if k != "rounds"}, "rounds": best.params["rounds"]}
(root / f"optuna_{study.study_name}_best.yaml").write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False), encoding="utf-8")
print(yaml.safe_dump(out, allow_unicode=True, sort_keys=False))
