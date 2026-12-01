"""Optuna sobre divf (o la variante que se indique), con el mismo backtest que los experimentos.

Uso (en la VM de la nube, 16 núcleos):
  python scripts/optuna_divf.py config/c19_nube.yaml --variant DIVF --trials 80 --seeds 3 --jobs 4 --threads 4
Reanudable: el estudio vive en SQLite (--db); si la VM se corta, se vuelve a lanzar el mismo comando.
Al final (o con --resumen) escribe <out>/optuna_<variante>.md y optuna_<variante>_top.yaml.

- Objetivo: meseta (ganancia media con K entre 2,5 y 4,5 % de la cartera) del ensamble de miembros, promedio de los
  folds de 2019 (201907-201910). 2020 NO se usa para elegir.
- Cada prueba corre los 4 folds en paralelo (--jobs procesos x --threads hilos de LightGBM).
- La primera prueba es la configuración actual de la variante (punto de partida y referencia).
"""
import argparse, copy, json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import optuna
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn import backtest as bt  # noqa: E402
from churn.utils import meseta_value  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("config")
ap.add_argument("--variant", default="DIVF")
ap.add_argument("--folds", default="201907,201908,201909,201910")
ap.add_argument("--trials", type=int, default=80)
ap.add_argument("--seeds", type=int, default=3)
ap.add_argument("--members", default="base,baja12")
ap.add_argument("--jobs", type=int, default=4)
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--db")
ap.add_argument("--max-seconds", type=float, default=1e9, help="para la VM chica: corta entre pruebas")
ap.add_argument("--resumen", action="store_true", help="sólo escribe el resumen")
a = ap.parse_args()

CFG = bt.load_cfg(a.config)
FOLDS = [int(x) for x in a.folds.split(",")]
OUT = Path(CFG["out"])
OUT.mkdir(parents=True, exist_ok=True)
DB = a.db or str(OUT / "optuna.db")
G, C = CFG["business"]["gain"], CFG["business"]["cost"]


def base_variant() -> dict:
    v = copy.deepcopy(CFG["variants"][a.variant])
    v.update(seeds=a.seeds, members=a.members.split(","))
    return v


def run_one(args):
    v, T, threads = args
    cfg = {**CFG, "threads": threads}
    df, meta = bt.run_fold(cfg, v, T, bt.store_for(cfg, v))
    y = df["y"].to_numpy().astype(bool)
    s = np.mean([df[c].to_numpy() for c in df.columns if c.startswith("r_")], 0)
    cv = np.cumsum(np.where(y[np.argsort(-s, kind="stable")], G, -C))
    return T, meseta_value(cv, CFG.get("ladder_meseta")), float(cv[round(0.035 * len(y)) - 1] / 1e6)


def suggest(trial) -> dict:
    v = base_variant()
    lr = trial.suggest_float("learning_rate", 0.01, 0.08, log=True)
    v["rounds"] = trial.suggest_int("rounds", 150, 1000, step=25)
    v["undersample"] = trial.suggest_float("undersample", 0.1, 0.3, step=0.05)
    v["params"] = {**v.get("params", {}),
                   "learning_rate": lr,
                   "num_leaves": trial.suggest_int("num_leaves", 31, 511, log=True),
                   "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 50, 2000, log=True),
                   "feature_fraction": trial.suggest_float("feature_fraction", 0.2, 0.9),
                   "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
                   "lambda_l2": trial.suggest_float("lambda_l2", 1e-3, 50, log=True)}
                   # scale_pos_weight descartado (exp_spw: pesos efectivos 20 y 40 no mejoran a 10); el peso de los
                   # positivos se explora sólo vía undersample 0,1-0,3 (peso efectivo 10 a 3,3)
    return v


def objective(trial):
    v = suggest(trial)
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        res = sorted(ex.map(run_one, [(v, T, a.threads) for T in FOLDS]))
    for T, mes, k35 in res:
        trial.set_user_attr(f"meseta_{T}", round(mes, 2))
        trial.set_user_attr(f"k35_{T}", round(k35, 2))
    trial.set_user_attr("segundos", round(time.perf_counter() - t0))
    val = float(np.mean([r[1] for r in res]))
    print(f"prueba {trial.number}: meseta {val:.2f} ({trial.user_attrs['segundos']} s) {trial.params}", flush=True)
    return val


def resumen(study):
    tr = [t for t in study.trials if t.state == optuna.trial.TrialState.COMPLETE]
    if not tr:
        return
    ref = tr[0]
    top = sorted(tr, key=lambda t: -t.value)[:10]
    L = [f"# Optuna {a.variant} ({len(tr)} pruebas, {a.seeds} semillas, folds {a.folds})", "",
         f"Referencia (prueba 0 = configuración actual): meseta {ref.value:.2f}", "",
         "| # | meseta | Δ ref | folds > ref | lr | rondas | undersample | hojas | min_data | ff | bf | l2 | spw | s |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in top:
        p = t.params
        win = sum(t.user_attrs[f"meseta_{T}"] > ref.user_attrs[f"meseta_{T}"] for T in FOLDS)
        L.append(f"| {t.number} | {t.value:.2f} | {t.value - ref.value:+.2f} | {win}/{len(FOLDS)} | {p['learning_rate']:.4f} | "
                 f"{p['rounds']} | {p['undersample']:.2f} | {p['num_leaves']} | {p['min_data_in_leaf']} | "
                 f"{p['feature_fraction']:.2f} | {p['bagging_fraction']:.2f} | {p['lambda_l2']:.3g} | {p.get('scale_pos_weight', 1):.2f} | {t.user_attrs.get('segundos')} |")
    L += ["", "Atención: con pocas semillas, Δ de 1-2 M está dentro del ruido. Confirmar las 3 mejores con 20-30 semillas."]
    (OUT / f"optuna_{a.variant}.md").write_text("\n".join(L) + "\n")
    tops = {}
    for i, t in enumerate(top[:3], 1):   # variantes listas para confirmar con el backtest normal
        v = suggest(optuna.trial.FixedTrial(t.params))
        v["seeds"], v["members"] = 30, ["base", "baja12"]
        tops[f"OPT{i}"] = v
    (OUT / f"optuna_{a.variant}_top.yaml").write_text(yaml.safe_dump(tops, allow_unicode=True, sort_keys=False))
    print("\n".join(L))


if __name__ == "__main__":
    study = optuna.create_study(study_name=f"divf_{a.variant}", storage=f"sqlite:///{DB}", direction="maximize",
                                load_if_exists=True, sampler=optuna.samplers.TPESampler(seed=20261114, n_startup_trials=15))
    if not a.resumen:
        if not study.trials:
            p = CFG["variants"][a.variant].get("params", {})
            study.enqueue_trial({"learning_rate": p.get("learning_rate", 0.03), "rounds": CFG.get("rounds", 275),
                                 "undersample": CFG["undersample"], "num_leaves": p.get("num_leaves", 127),
                                 "min_data_in_leaf": p.get("min_data_in_leaf", 300), "feature_fraction": p.get("feature_fraction", 0.5),
                                 "bagging_fraction": p.get("bagging_fraction", 0.8), "lambda_l2": CFG["params"].get("lambda_l2", 0.0053)})
        t0 = time.perf_counter()
        while True:
            n = sum(t.state == optuna.trial.TrialState.COMPLETE for t in study.trials)
            if n >= a.trials or time.perf_counter() - t0 > a.max_seconds:
                break
            study.optimize(objective, n_trials=1)
    resumen(study)
