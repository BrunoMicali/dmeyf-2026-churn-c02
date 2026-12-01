"""Genera config/c19_estres.yaml: prueba de estrés de variables rotas en los folds 2019 (sólo datos 2019).
Escenarios por fold T: romper k = 15, 30, 50 variables en T (las más fuertes por AUC univariado 2019, o al azar).
Modelos: CONG = H1 entrenado normalmente (congelado, se puntúa con las variables en NA),
         RE   = H1 reentrenado sin las variables rotas (lo que hace la contingencia),
         ROB  = H1 robusto (sin variables rotas antes de T + 20 % de variables anuladas al azar al entrenar)."""
import json, random
from pathlib import Path
import polars as pl, yaml
from churn.backtest import DOMAIN
from churn.utils import add_months

base = yaml.safe_load(Path("config/c19_sl.yaml").read_text())
cfg = {k: v for k, v in base.items() if k != "variants"}
cfg["out"] = "../exp19e"
H1 = {"n_train": 3, "seeds": 5, "members": ["base", "baja12", "baja1"], "lags": [1, 2], "dominio": False,
      "hist6": {"n": 6, "vars": 30}}
fr = pl.read_parquet("../prod_val/state/frames/201910.parquet", n_rows=1)
cols = [c for c in fr.columns if c not in ("numero_de_cliente", "clase_ternaria", "foto_mes", "cliente_edad",
                                           "cliente_antiguedad") and c not in DOMAIN and "_lag" not in c and "_delta" not in c]
auc = pl.read_csv("../prod_val/state/eda/auc_univariado.csv")
imp = [v for v in auc["var"].to_list() if v in cols]
broken = json.loads(Path("../prod_val/state/broken.json").read_text())
V = {}
for T in (201909, 201910):
    tr = [add_months(T, -k) for k in (4, 3, 2)]
    pre = sorted({x for m, vs in broken.items() if int(m) < T for x in vs})
    V[f"CONG_{T}"] = {**H1, "train_fijo": tr, "inter_fijo": [add_months(T, -1)], "_modelos": f"../exp19e/modelos/H1_{T}"}
    V[f"ROB_{T}"] = {**H1, "train_fijo": tr, "inter_fijo": [add_months(T, -1)], "_modelos": f"../exp19e/modelos/ROB_{T}",
                     "drop": pre, "robusto_p": 0.2}
    for k in (15, 30, 50):
        for sel in ("imp", "azar"):
            rv = imp[:k] if sel == "imp" else random.Random(1000 * k + T).sample(cols, k)
            sc = f"{sel}{k}_{T}"
            rom = {"vars": rv, "meses": [T]}
            V[f"CONG_{sc}"] = {**V[f"CONG_{T}"], "romper": rom}
            V[f"ROB_{sc}"] = {**V[f"ROB_{T}"], "romper": rom}
            V[f"RE_{sc}"] = {**H1, "romper": rom, "drop": sorted(set(rv))}
cfg["variants"] = V
Path("config/c19_estres.yaml").write_text("# generado por scripts/estres_config.py\n" + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
print(len(V), "variantes; base cols", len(cols), "imp", len(imp), imp[:5])
