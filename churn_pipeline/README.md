# Pipeline modular de churn bancario (DMEyF)

Python + Polars + LightGBM. Cada proceso es un **paso con switch** (`enabled`) en un YAML.

## Estructura
```
churn/
  core.py      Context, registro de pasos (@step), switches, validación de dependencias, caché, runner
  ingest.py    CSV/CSV.GZ → Parquet zstd particionado por foto_mes (+ append de meses)
  quality.py   schema_check · nulls_report · broken_vars · constant_cols · drift_psi
  features.py  inflation (rank|ipc) · ratios · lags · deltas · rolling · trend
  train.py     target · split · undersampling · semillerio · canaritos · optuna · evaluate · final
  monthly.py   Pipeline 2: append → re-etiquetado → ganancia real → recalibración → predicción → alertas
  utils.py     ganancia, k óptimo, PSI, AUC
config/
  exp.yaml       perfil experimentación (todo encendido + Optuna)
  monthly.yaml   perfil mensual (< 15 min: sin Optuna ni canaritos, reusa params y features)
run.py           CLI del Pipeline 1
scripts/make_synthetic.py   datos de prueba con la forma del dataset de la cátedra
scripts/simulate_months.py  simula la llegada mensual para probar el Pipeline 2
```

## Uso
```bash
pip install -r requirements.txt

# 0. Convertir el archivo recibido a Parquet (una vez)
python -m churn.ingest data/raw/competencia_02.csv.gz data/parquet

# 1. Pipeline 1: buscar el mejor modelo
python run.py --config config/exp.yaml --list                       # estado de los switches
python run.py --config config/exp.yaml --stages quality             # sólo calidad / EDA
python run.py --config config/exp.yaml                              # todo
python run.py --config config/exp.yaml features.trend.enabled=false train.optuna.trials=100

# 2. Pipeline 2: llega un mes nuevo
python -m churn.monthly data/raw/mes_202109.csv --config config/monthly.yaml
```

## Cómo funcionan los switches
- Los pasos corren en el orden del YAML; `enabled: false` los saltea.
- Dependencias declaradas (`deltas` requiere `lags`, etc.): un config incoherente falla **antes** de correr.
- Caché por etapa (quality, features) con hash de datos + config: si sólo cambiás `train`, no se recalculan features.
- `artifacts/best_params.yaml` lo escribe Optuna (params, rounds, features elegidas) y lo lee el perfil mensual.

## Reglas del modelo (según la evidencia de C01)
- **Meses sin historia:** `train.split.require_history: true` excluye de train/valid/final_train los meses sin el mes anterior en los datos (sus lags y ventanas quedarían vacíos). Se loguea qué meses se descartan.
- **Ensamble por miembros** (`train.members`): `base` (positivo BAJA+2), `baja12` (BAJA+1 o BAJA+2) y `baja1` (BAJA+1). Cada uno conserva todos sus positivos y una muestra del resto (`undersampling`, que cambia con la semilla). El puntaje es el promedio de rangos entre miembros por semilla y luego entre semillas. Apagado: un único modelo.
- **Mes intermedio:** los miembros con `intermediate: true` suman `split.inter_eval` / `split.inter_final` (el mes anterior al de test / predict), donde sólo cuenta la BAJA+1. En Pipeline 2 se completan solos (M-3 y M-1).
- **Canaritos con votación:** `seeds` repeticiones con ruido nuevo; se conserva la variable que supera al canarito en al menos `min_votes` de ellas. La lista se guarda en `artifacts/best_params.yaml` aunque Optuna esté apagado.
- **Negocio:** `business.gain` / `cost` (C01: +1.072.500 / −27.500, equilibrio 0,025) y `business.k_range` (8.000–15.000). El rango acota el k óptimo de `evaluate`, el objetivo de Optuna y el K final. Genera además `entrega_k<K>.csv` (ids, uno por línea, sin encabezado).
- Optuna y canaritos usan un único modelo con `target.positive_train`; los hiperparámetros se comparten entre miembros.

## Salidas por corrida (`runs/<timestamp>/`)
`config.yaml`, `metrics.json`, `timings.json`, reportes de calidad (`quality_*.csv`), `canaritos_importance.csv`,
`optuna_trials.csv`, `feature_importance.csv`, `scores.parquet`, `envios.csv`, `entrega_k<K>.csv`, `models/`.

Pipeline 2 además escribe `monitoring/history.parquet` (una fila por mes: datos, modelo, ganancia real, tiempos, alertas)
y `monitoring/predictions/<mes>.parquet` (para medir la ganancia real dos meses después). Es la fuente del dashboard.

## Antes de usarlo con los datos reales
- `business.gain` / `cost` / `k_range`: están los de C01; confirmar en el reglamento de la competencia nueva. Con datos de prueba chicos usar `business.k_range=null`.
- `train.split`: ajustar meses del dataset de la competencia (incluidos `inter_eval` e `inter_final`).
- `features.inflation.prefixes` y `features.ratios.pairs`: revisar contra el diccionario de datos.
- Medir tiempos del perfil mensual con el dataset real; si se pasa, bajar `semillerio.n`, `train_window`, o apagar `trend`/`rolling`.

## Análisis C02 (backtest, estacionalidad, régimen, panel)

- `python -m churn.ingest <csv.gz> ../data/parquet_c02` → Parquet por mes. `scripts/profile_months.py` → `quality_c02/`.
- `python -m churn.backtest frames|run|report config/c02_backtest.yaml --variant n3` (una fold por llamada con `--max-seconds 1`).
  `config/c02_pre.yaml` = prepandemia; `config/c02_b.yaml` = frames que además anulan variables "apagadas" (`zero_jumps.csv`).
  Una variante puede llevar `fases: [4, 3, 2]` (fase del calendario mod p como feature).
- `scripts/seasonality.py PARQUET QUALITY OUT` → ciclos de 2/3/4/6 meses. `scripts/regimen.py QUALITY OUT.md` → pre vs post pandemia.
- Panel: `pip install streamlit plotly pandas pyarrow` y `streamlit run dashboard/app.py -- --root ..`
  (lee `monitoring/history.parquet`, `quality_*`, `backtest_*`, `seasonality_*`, `regimen_*.md`).
