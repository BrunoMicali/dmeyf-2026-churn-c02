"""Estrés ampliado (etapa 6 de la nube): genera config/c_estres_amp.yaml.
4 meses de prueba de 2019 (201907-201910; las decisiones no usan 2020), divf congelado con ventana larga (201903..T-2 + BAJA+1 de T-1)
con 20 semillas; 5 escenarios de rotura en T: azar15, azar30, imp15, imp30 y jun20 (las 53 rotas reales de 202006 con derivadas).
Por escenario: NA (rotas vacías, modelo congelado) · ARR (rotas = valor del cliente en m-1, mismo modelo) ·
REL (respaldo: misma ventana reentrenada sin las rotas, 10 semillas). El promedio ARR+REL se calcula en la evaluación."""
import json, random
from pathlib import Path
import sys
import polars as pl, yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.backtest import DOMAIN
from churn.utils import add_months
from churn.fe_month import derivadas_rotas

base = yaml.safe_load(Path("config/c19_nube.yaml").read_text())
cfg = {k: v for k, v in base.items() if k not in ("variants", "divf")}
cfg.update(frames="../prod_val/state/frames", eda="../prod_val/state/eda", broken_json="../prod_val/state/broken.json", out="../exp_estres",
           dev_folds=[201907, 201908, 201909, 201910])   # sólo 2019: las decisiones no usan 2020
DIVF = {"n_train": 3, "members": ["base", "baja12"], "lags": [1, 2], "dominio": False,
        "hist6": {"n": 6, "vars": 30}, "fechas": True,
        "params": {"num_leaves": 127, "learning_rate": 0.03, "min_data_in_leaf": 300, "feature_fraction": 0.5, "bagging_fraction": 0.8}}
fr = pl.read_parquet("../prod_val/state/frames/201910.parquet", n_rows=1)
cols = [c for c in fr.columns if c not in ("numero_de_cliente", "clase_ternaria", "foto_mes", "cliente_edad", "cliente_antiguedad")
        and c not in DOMAIN and "_lag" not in c and "_delta" not in c]
imp = [v for v in pl.read_csv("../prod_val/state/eda/auc_univariado.csv")["var"].to_list() if v in cols]
j = json.loads(Path("../prod2/state/broken.json").read_text())["202006"]
jun = sorted((set(j) | set(derivadas_rotas(j))) & set(fr.columns))
V = {}
for T in cfg["dev_folds"]:
    tr, m = [], 201903
    while m <= add_months(T, -2):
        tr.append(m); m = add_months(m, 1)
    long = {**DIVF, "train_fijo": tr, "inter_fijo": [add_months(T, -1)]}
    V[f"CONG_{T}"] = {**long, "seeds": 20, "_modelos": f"../exp_estres/modelos/DIVF_{T}"}
    for sc, rv in {"azar15": random.Random(15000 + T).sample(cols, 15), "azar30": random.Random(30000 + T).sample(cols, 30),
                   "imp15": imp[:15], "imp30": imp[:30], "jun20": jun}.items():
        rom = {"vars": rv, "meses": [T]}
        V[f"NA_{sc}_{T}"] = {**V[f"CONG_{T}"], "romper": rom}
        V[f"ARR_{sc}_{T}"] = {**V[f"CONG_{T}"], "romper": rom, "arrastrar": rom}
        V[f"REL_{sc}_{T}"] = {**long, "seeds": 20, "romper": rom, "drop": sorted(rv)}
cfg["variants"] = V
Path("config/c_estres_amp.yaml").write_text("# generado por scripts/estres_ampliado_config.py\n" + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
print(len(V), "variantes")
