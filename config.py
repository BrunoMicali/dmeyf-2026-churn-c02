"""Configuración del modelo para la competencia 02 (DMEyF 2026). Todo lo ajustable vive acá.

Variables de entorno (opcionales):
  DMEYF_CSV       ruta del CSV crudo (por defecto ../competencia_02_crudo.csv, al lado de esta carpeta)
  DMEYF_MES_PRED  mes a puntuar, AAAAMM (por defecto, el último mes del CSV)
  DMEYF_SALIDA    carpeta de resultados (por defecto ./salida)
  DMEYF_MEM       memoria máxima de DuckDB, ej. "6GB" (por defecto, la mitad de la RAM)

Los valores por defecto son los del mejor modelo de la competencia 01 (ver README.md, sección "Por qué así").
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CSV = Path(os.environ.get("DMEYF_CSV", RAIZ.parent / "competencia_02_crudo.csv"))
MES_PRED = int(os.environ["DMEYF_MES_PRED"]) if os.environ.get("DMEYF_MES_PRED") else None
SALIDA_BASE = Path(os.environ.get("DMEYF_SALIDA", RAIZ / "salida"))
HILOS = os.cpu_count() or 2

ID, MES, CLASE = "numero_de_cliente", "foto_mes", "clase_ternaria"

# ---------------------------------------------------------------- ganancia y corte
GAN_TP, GAN_FP = 1_072_500, -27_500            # CONFIRMAR con el reglamento de la competencia 02
UMBRAL = -GAN_FP / (GAN_TP - GAN_FP)           # 0,025: probabilidad a partir de la cual un cliente paga
FACTOR_K0 = 1.5                                # K = FACTOR_K0 x (clientes con probabilidad calibrada > UMBRAL)
K_RANGO = (8000, 15000)                        # límites que pidió la cátedra en C01; CONFIRMAR para C02 (None = sin límite)
K_MESETA = (9500, 12500)                       # rango de K de la "meseta" que se reporta al validar

# ---------------------------------------------------------------- 1) nuestro ensamble (3 miembros LightGBM)
N_MESES_ENTRENA = 3            # últimos meses con BAJA+2 conocida que se usan para entrenar (C01: 202104-202106).
                               # Nunca se entrena con un mes sin historia (sin lags): en C01 sacar 202103 sumó 14-16 M.
SUBMUESTREO = 0.10             # fracción de negativos que se conserva al entrenar
SEMILLAS_ENSAMBLE = 20
SEED = 20260920
PARAMS = dict(learning_rate=0.017031748531061913, num_leaves=29, min_data_in_leaf=95,
              feature_fraction=0.1702213997668515, bagging_fraction=0.5913901829470188,
              lambda_l1=0.028392651796770644, lambda_l2=0.005298447955846476)   # Optuna "honesto", prueba 62 (C01)
RONDAS = 275
LGB_BASE = dict(objective="binary", metric="None", verbosity=-1, max_bin=63, feature_pre_filter=False,
                bagging_freq=1, force_row_wise=True, deterministic=True)
# Variables que identifican el mes calendario (cambian de valor cada foto_mes) y no generalizan.
EXCLUIR = ["Visa_fultimo_cierre", "Master_fultimo_cierre", "Visa_Fvencimiento", "Master_Fvencimiento",
           "Visa_fechaalta", "Master_fechaalta",
           "n_meses_visto"]   # cuenta meses desde el inicio del archivo: con más historia (C02) deriva; en C01 no movía la ganancia
# Bloque "prop": dónde está el dinero (4 proporciones), calculado sobre las variables ya construidas.
PROP = {"caja_sobre_saldo": '"mcaja_ahorro" / nullif(abs("mcuentas_saldo"), 0)',
        "saldo_sobre_limite_tc": '"mcuentas_saldo" / nullif("limite_total_tc", 0)',
        "saldo_tc_sobre_limite": '"saldo_total_tc" / nullif("limite_total_tc", 0)',
        "payroll_sobre_saldo": '"mpayroll" / nullif(abs("mcuentas_saldo"), 0)'}

# ---------------------------------------------------------------- 2) modelo de Emanuel Valdez (completo y sin especialista)
SEMILLAS_EMANUEL = [800029, 800083, 800119, 800131, 800209, 800221, 800333, 800357, 800419, 800441]
EMANUEL_MESES_ATRAS = 6        # meses crudos antes del último mes con clase que se cargan para sus variables (lags 1-2)

# ---------------------------------------------------------------- 3) mezcla final
PESO_EMANUEL = 0.20            # puntaje = 0,8 x ensamble + 0,2 x Emanuel (promedios de rangos)
LAMBDA_ESPECIALISTA = 0.25     # + 0,25 x [Emanuel - Emanuel sin especialista], solo en deudores (internet >= 1)
SEGMENTO_DEUDORES = ("internet", 1)
