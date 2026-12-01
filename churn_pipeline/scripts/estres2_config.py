"""Prueba de estrés v2 con DIVF (sólo 2019): genera config/c19_estres2.yaml.
CONG = DIVF congelado con ventana larga (todos los meses desde 201903 hasta T-2 + BAJA+1 de T-1), como el catálogo.
RE_L = mismo DIVF y misma ventana, reentrenado sin las variables rotas (respaldo opción a).
RE3  = DIVF con ventana móvil de 3 meses sin las variables rotas (respaldo opción b).
Escenarios: rotura en T (azar15, azar30, imp15, imp30, imp50), rotura en T-1 (prev15, prev30: sólo CONG, en T no hay
rotas) y drift en T sin rotura (ctrx ×0,5; top5 ×0,5: CONG y RE_L tratándolas como rotas)."""
import random
from pathlib import Path
import polars as pl, yaml
from churn.backtest import DOMAIN
from churn.utils import add_months

base = yaml.safe_load(Path("config/c19_sl.yaml").read_text())
cfg = {k: v for k, v in base.items() if k != "variants"}
cfg["out"] = "../exp19e2"
DIVF = {"n_train": 3, "seeds": 5, "members": ["base", "baja12", "baja1"], "lags": [1, 2], "dominio": False,
        "hist6": {"n": 6, "vars": 30}, "fechas": True,
        "params": {"num_leaves": 127, "learning_rate": 0.03, "min_data_in_leaf": 300, "feature_fraction": 0.5, "bagging_fraction": 0.8}}
fr = pl.read_parquet("../prod_val/state/frames/201910.parquet", n_rows=1)
cols = [c for c in fr.columns if c not in ("numero_de_cliente", "clase_ternaria", "foto_mes", "cliente_edad", "cliente_antiguedad")
        and c not in DOMAIN and "_lag" not in c and "_delta" not in c]
imp = [v for v in pl.read_csv("../prod_val/state/eda/auc_univariado.csv")["var"].to_list() if v in cols]
V = {}
for T in (201909, 201910):
    L = add_months(T, -2)
    tr, m = [], 201903
    while m <= L:
        tr.append(m); m = add_months(m, 1)
    long = {**DIVF, "train_fijo": tr, "inter_fijo": [add_months(T, -1)]}
    V[f"CONG_{T}"] = {**long, "_modelos": f"../exp19e2/modelos/DIVF_{T}"}
    V[f"RE3_{T}"] = {**DIVF}
    sets = {"azar15": random.Random(15000 + T).sample(cols, 15), "azar30": random.Random(30000 + T).sample(cols, 30),
            "imp15": imp[:15], "imp30": imp[:30], "imp50": imp[:50]}
    for sc, rv in sets.items():
        rom = {"vars": rv, "meses": [T]}
        V[f"CONG_{sc}_{T}"] = {**V[f"CONG_{T}"], "romper": rom}
        V[f"REL_{sc}_{T}"] = {**long, "romper": rom, "drop": sorted(rv)}
        V[f"RE3_{sc}_{T}"] = {**DIVF, "romper": rom, "drop": sorted(rv)}
    for k in (15, 30):
        V[f"CONG_prev{k}_{T}"] = {**V[f"CONG_{T}"], "romper": {"vars": imp[:k], "meses": [add_months(T, -1)]}}
    for sc, vs in (("ctrx", ["ctrx_quarter"]), ("top5", imp[:5])):
        esc = {"vars": vs, "meses": [T], "factor": 0.5}
        V[f"CONG_drift{sc}_{T}"] = {**V[f"CONG_{T}"], "escalar": esc}
        V[f"REL_drift{sc}_{T}"] = {**long, "escalar": esc, "drop": vs}
cfg["variants"] = V
Path("config/c19_estres2.yaml").write_text("# generado por scripts/estres2_config.py\n" + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
print(len(V), "variantes")
