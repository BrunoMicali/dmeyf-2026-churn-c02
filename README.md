# DMEyF 2026 · Competencia 2: pipeline de churn en producción

Pipeline mensual que, para cada `input/<yyyymm>.csv` sin clase, escribe `output/churn_<yyyymm>.csv` con `numero_de_cliente`, `probabilidad` y `enviar` (a quién mandar el estímulo de retención). Cada mes corre en menos de 15 minutos. Los modelos y las estrategias se eligieron **solo con 2019**. 202001–202006 se procesan como ejecución mensual simulada.

## Versión final

| | |
|---|---|
| Modelo | `divf`: LightGBM con historia del cliente (lags 1–2, forma de 6 meses), fechas relativas, mora y eventos "pasó a cero". Usa 127 hojas, lr 0,03, min_data 300 y 10 semillas. |
| Ensamble | miembros `base` (BAJA+2) y `baja12` (BAJA+1 ∪ BAJA+2); sacar `baja1` suma 10–15 M/mes |
| Entrenamiento | catálogo congelado, entrenado una vez con 2019 (BAJA+2 de 201903–201910 + BAJA+1 de 201911): ventana larga |
| Decisión | K = 3,5 % de la cartera del mes |
| Variables rotas | se completan con el valor del cliente en el mes anterior; si pesan ≥ 10 % de la importancia, se entrega un respaldo reentrenado sin ellas |
| Monitoreo | ganancia real a mes vencido (M−2), drift (PSI), calidad de datos, degradación, políticas en sombra, tablero comercial y técnico |

Resultado con 20 semillas (meseta, M$): 2019 (201907–201910) divf 1.054 · H1 1.020 · base simple 930. 2020 (201911–202004) divf 1.271 · H1 1.204 · base simple 1.090.

## Cómo correrlo (Windows, con [uv](https://docs.astral.sh/uv/))

```
cd churn_pipeline
windows\instalar.bat              # instala uv y el entorno (uv.lock)
windows\preparar_inputs.bat       # arma los CSV mensuales simulados
windows\prueba_completa_2020.bat  # historia 2019 + catálogo, luego 202001..202006 de a uno
```

Para la ejecución mensual corré `uv run --frozen python -m churn.prod run config\prod.yaml`, o `prod watch` para que vigile `input/`. Los datos (`data/`) no están en el repositorio. Ver `churn_pipeline/README_PRODUCCION.md`.

## Estructura

| Carpeta | Qué hay |
|---|---|
| `churn_pipeline/` | **código final**: `churn/` (backtest, features, producción), `config/` (prod.yaml y configs de experimentos), `dashboard/` (tableros Streamlit), `scripts/`, `nube/` (corrida en Google Cloud), `windows/` (lanzadores) |
| `churn_pipeline/*.md` | README de producción, informe para el auditor, anexo de la base de datos |
| `exp19/` | bitácora de experimentos (`experimentos.md`) y calidad de variables por mes |
| `resultados_nube/` | resultados de la corrida en Google Cloud (7 etapas, ~40 h): variantes, Optuna, distribución de 20 semillas, estrés de variables rotas, eliminación por grupos |
| `exp19e2/`, `exp20/`, `exp_spw/`, `ladder_c02/`, `backtest_c02*/` | experimentos intermedios (tablas y resúmenes) |
| `eda_c02/`, `quality_c02/`, `consistencia_c02/`, `seasonality_c02/` | análisis exploratorio, calidad y estacionalidad |
| `prod/`, `prod2/`, `prod3/`, `prod_val/` | estado de las corridas de prueba del pipeline (registros, reportes, variables rotas) sin datos ni modelos |
| `pipeline/`, `correr.py`, `config.py`, `README_competencia01.md` | pipeline de la competencia 1 que sirvió de punto de partida |
| `regimen_c02.md`, `informe_revision_completa_DMEyF_C01.md`, `MODELO_BASE_PARA_IA.md` | notas de diseño y revisión de la competencia 1 |

Las rutas de las configs son relativas a `churn_pipeline/` (por ejemplo `../exp19`, `../produccion`). Por eso el repositorio mantiene esta estructura.

## Reglas de trabajo

- Toda selección (modelo, variables, K, umbrales) se hizo con folds 201907–201910. Para cada fold se entrena con meses hasta T−2 más la BAJA+1 de T−1.
- Una variante se adopta si gana ≥ 1,5 M/mes en ≥ 3 de 4 folds. El rendimiento se mide como distribución de ganancias de 20 semillas, comparando pareado por semilla.
- Ganancia = 1.072.500 por BAJA+2 contactada − 27.500 por contacto.
