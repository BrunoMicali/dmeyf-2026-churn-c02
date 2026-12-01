"""Etapa 7 de la nube: eliminación hacia atrás por grupos de variables sobre divf (folds 2019).
Genera config/c19_grupos.yaml: G_REF (divf completo) y una variante SIN_<grupo> por bloque; cada bloque saca la
variable con sus lags, deltas e historia de 6 meses (opción `drop` del backtest). Además SIN_FECHAS (sin las fechas
relativas y eventos) y SIN_HIST6 (sin la forma de 6 meses). 20 semillas, miembros del modelo campeón.
Uso: python scripts/grupos_config.py   (desde churn_pipeline/)"""
import copy, re, sys
from pathlib import Path
import polars as pl, yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from churn.backtest import DOMAIN  # noqa: E402

GRUPOS = [  # (nombre, regex sobre el nombre de la variable); cada variable va al primer grupo que la toma
    ("resumen_visa", r"^Visa_"), ("resumen_master", r"^Master_"), ("cajas", r"^ccajas_"),
    ("cajeros_atm", r"atm"), ("homebanking_app", r"homebanking|mobile|^internet$"), ("callcenter", r"callcenter"),
    ("debito_autoservicio", r"tarjeta_debito|autoservicio"),
    ("consumo_tarjetas", r"^ctarjeta_(visa|master)(_transacciones)?$|^mtarjeta_(visa|master)_consumo$"),
    ("cuentas_saldos", r"cuenta_corriente|caja_ahorro|cuentas_saldo|^tcuentas$|^cproductos$|descubierto"),
    ("inversiones", r"plazo_fijo|inversion"), ("prestamos", r"prestamos"), ("seguros", r"seguro|caja_seguridad"),
    ("sueldo", r"payroll"), ("debitos_automaticos", r"debitos_automaticos"), ("pagos", r"pagodeservicios|pagomiscuentas"),
    ("descuentos", r"descuentos"), ("comisiones", r"comisiones"), ("rentabilidad", r"rentabilidad|margen"),
    ("forex", r"forex"), ("transferencias", r"transferencias"), ("cheques", r"cheques"),
    ("actividad", r"^active_quarter$|^ctrx_quarter$"), ("perfil", r"^cliente_"),
]
base = yaml.safe_load(Path("config/c19_nube.yaml").read_text())
cfg = {k: v for k, v in base.items() if k not in ("variants", "divf")}
cfg["out"] = "../exp_grupos"
divf = {**copy.deepcopy(base["variants"]["DIVF"]), "seeds": 20}
cols = [c for c in pl.read_parquet("../prod_val/state/frames/201910.parquet", n_rows=1).columns
        if c not in ("numero_de_cliente", "clase_ternaria", "foto_mes") and c not in DOMAIN]
asig, V = {}, {"G_REF": divf}
for c in cols:
    g = next((n for n, rx in GRUPOS if re.search(rx, c)), None)
    if g:
        asig.setdefault(g, []).append(c)
for g, vs in asig.items():
    V[f"SIN_{g}"] = {**copy.deepcopy(divf), "drop": sorted(set(divf.get("drop", [])) | set(vs))}
V["SIN_FECHAS"] = {**copy.deepcopy(divf), "fechas": False}
V["SIN_HIST6"] = {k: copy.deepcopy(x) for k, x in divf.items() if k != "hist6"}
cfg["variants"] = V
Path("config/c19_grupos.yaml").write_text("# generado por scripts/grupos_config.py\n" + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
sin = [c for c in cols if not any(c in v for v in asig.values())]
print(len(V), "variantes;", ", ".join(f"{g} ({len(v)})" for g, v in asig.items()))
print("sin grupo (quedan siempre):", sin)
