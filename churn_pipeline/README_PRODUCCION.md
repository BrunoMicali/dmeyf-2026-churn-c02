# Pipeline productivo de churn (BAJA+2)

## Estado actual (diciembre 2026, después de la corrida en la nube)

- **Modelo entregado: `divf`.** Es H1 más las variables de fechas, con árboles grandes: 127 hojas, lr 0,03, min_data 300, ff 0,5 y bf 0,8. Tiene dos miembros, **base y baja12**: sacar baja1 suma 10-15 M/mes.
- **Catálogo:** se entrena una sola vez con todo 2019, con BAJA+2 de 201903-201910 y BAJA+1 de 201911. Usa 10 semillas y después queda congelado. La ventana larga está confirmada: la ventana creciente le gana a la móvil de 3 meses por +12,5 M en 4 meses, con 20/20 semillas a favor.
- **K = 3,5 % de la cartera.** La meseta se mide entre 2,5 % y 4,5 %.
- **Variables rotas del mes:**
  - En los modelos congelados se completan con el valor del cliente en el mes anterior (`adapt.arrastrar_rotas`), en vez de dejarlas en NA. Dejarlas en NA es siempre lo peor: pierde entre 3 y 32 M/mes.
  - Si las rotas pesan ≥ 10 % de la importancia del modelo, se entrega `respaldo_divf`: se reentrena en el mes, sin las rotas, con la ventana del catálogo y 5 semillas.
- **Descartado con 20 semillas (folds 201907-201910):** Optuna, normalización (escala o z), ratios, cierres, historia del puntaje, descartes de BAJA+1/BAJA+3, miembro BAJA+3, calibraciones y eliminación de grupos de variables. El algoritmo genético no se corre, porque ningún bloque resta. El detalle está en `exp19/experimentos.md` y en `../resultados_nube/`.
- **Ensayo completo:** `windows\instalar.bat`, después `windows\preparar_inputs.bat` y después `windows\prueba_completa_2020.bat`. Arma la historia 2019, entrena el catálogo y procesa 202001-202006 de a uno, midiendo el tiempo de cada mes (límite 15 min). En 202006 se activa la contingencia.

Lo que sigue describe la versión 2, sobre la que se construyó esta.

## Versión 2: dos pipelines (entrenamiento offline + producción)

| | Entrenamiento (`python -m churn.prod entrenar`, `windows\prod_entrenar.bat`) | Producción (`run` / `watch`) |
|---|---|---|
| Cuándo | una vez (o cuando se decide reentrenar) | cada `input/<yyyymm>.csv` |
| Datos | sólo 2019: BAJA+2 de 201903-201910 + BAJA+1 de 201911 | el CSV crudo + la historia guardada |
| Hace | entrena el catálogo (campeón H1, perfiles, balance, BAJA+3; 10 semillas) y guarda `state/modelos/<modelo>/*.txt` + `meta.json` | calidad, etiquetas, variables, **carga** los modelos y puntúa, ensamble (promedio de rankings), K = 3,5 % de la cartera, salida, evaluación de M-2, drift y alertas |
| Tiempo | ~1 h en 2 núcleos, minutos en la notebook | ~3,5 min por mes en la VM de 2 núcleos |

- **Retador `reentrena`:** el pipeline v1 (reentrena H1 cada mes con los 3 últimos meses, sin las variables rotas del mes).
- **Contingencia:** si un mes trae más de `adapt.max_rotas` (10) variables rotas, los modelos congelados las verían en NA, así que se entrega `reentrena`. Pasa en 202006, con 47 variables rotas.
- **Alertas nuevas:** caída de la tasa de salidas (< 50 % de la mediana de 6 meses; marca abril 2020, cuarentena) y modelo entregado distinto del campeón.
- **Prueba 201912-202004** (`config/prod3.yaml`, ganancia real, M): ensamble 850,2 · balance 856,8 · BAJA+3 849,1 · campeón congelado 848,0 · perfiles 839,2 · reentrena 817,2. La versión 1 (H1 reentrenado, 1,25·K0) daba 789,0, así que la v2 suma **+61 M** y llega al 93 % del óptimo (910,7).
- **Tableros:**
  - `windows\tablero_comercial.bat`: a quién contactar, cómo se priorizan, la lista para descargar, cómo salió cada campaña y dónde rinde.
  - `windows\tablero_tecnico.bat`: semáforo de 11 indicadores con umbrales, alertas, rendimiento, modelos y degradación, datos, K y calibración, y operación.
  - `windows\prod_panel.bat`: panel completo de análisis, con 18 vistas.
- **Tablas del panel:** Cada mes, la etapa de monitoreo arma tablas chicas en `state/panel/` y el reporte `state/reportes/reporte_<M>.md`; `python -m churn.prod panel <config>` (o `windows\prod_actualizar_panel.bat`) las reconstruye y completa lo que falte. Hay 18 vistas: decisiones y reporte, resultados reales, errores, retadores, comparación con un modelo simple, ensamble, degradación, variables, calibración, políticas en sombra, K, simulador de K, segmentos y perfiles, seguimiento de clientes, señales tempranas, datos, operación y salida. Cada vista trae una guía de lectura ("Cómo leerlo").
- **Configuración v1:** `config/prod_v1_reentrena.yaml`. Experimentos: `exp19/experimentos.md`, `exp20/estrategias.md`.


Cada mes llega un archivo `input/<yyyymm>.csv` sin clase. El pipeline lo procesa una sola vez y genera dos cosas:
- `output/churn_<yyyymm>.csv`: a quién contactar, con la probabilidad de cada cliente.
- El panel de seguimiento acumulativo: resultados reales, campeón contra retadores, calidad de datos, drift y tiempos.

## Uso rápido (Windows)

| Paso | Qué hace | Comando |
|---|---|---|
| 1, una vez | Instala las librerías | `windows\instalar.bat` |
| 2, una vez | Carga la historia 201901–201912 y hace el calentamiento | `windows\prod_init.bat` |
| 3 | Procesa los archivos nuevos de `..\prod\input\` | `windows\prod_run.bat` |
| 3, alternativa | Se queda mirando `input\` y procesa cada archivo apenas se copia | `windows\prod_vigilar.bat` |
| 4 | Abre el panel en el navegador | `windows\prod_panel.bat` |
| Prueba | Arma los archivos simulados 202001–202006 en `..\prod\input_simulado\` | `windows\preparar_inputs.bat` |

Fuera de Windows es lo mismo: `python -m churn.prod init|run|watch|status config/prod.yaml` y
`streamlit run dashboard/prod_app.py -- --config config/prod.yaml`.

## Qué hace con cada mes M

1. **Leer y validar.** Controla el nombre del archivo, el `foto_mes`, los clientes duplicados y que las columnas coincidan con el mes anterior. Si el archivo trae `clase_ternaria`, la descarta.
2. **Calidad "online".** Anula en el mes las variables rotas (constantes) o apagadas (casi todo ceros o nulos cuando antes no lo eran). La comparación es solo contra meses anteriores.
3. **Etiquetas por presencia.** Con M llegan la BAJA+1 de M−1 y la BAJA+2 de M−2. El pipeline las calcula a partir de qué clientes siguen apareciendo, sin usar ninguna clase externa.
4. **Variables.** Arma las del mes y las del dominio, y suma lag 1, lag 2 y sus deltas. El campeón agrega además la forma de los últimos 6 meses de 30 variables clave: media, desvío, pendiente, último menos máximo y meses en cero.
5. **Modelos.** Reentrena los tres modelos con una ventana móvil:
   - entrenamiento con M−4..M−2, los últimos meses con BAJA+2 conocida;
   - mes intermedio M−1, del que solo se usa la BAJA+1;
   - todas las bajas y el 10 % de los que continúan, con 10 semillas.
6. **Salida.** Se entrega solo el campeón. Se contacta a los K primeros, con K = 1,5 × K0, donde K0 es la cantidad de clientes con probabilidad mayor a 2,5 % (el punto de equilibrio entre costo y ganancia).
   - **K de respaldo:** si K0 cae a menos de la mitad o sube a más del doble de la mediana de los 3 meses previos (mes roto, shock), se usa la fracción de clientes contactada esos meses y se dispara una alerta.
7. **Evaluación real.** Mide cómo le fue a cada modelo en M−2 (ganancia real, óptima, precisión, BAJA+1 enviadas, AUC).
8. **Monitoreo.** Calcula el PSI de las variables contra el entrenamiento y el PSI de las probabilidades contra el mes anterior, y dispara alertas.

Cada etapa queda guardada en `state/run_<M>.json`: si algo se corta, al volver a correr retoma desde donde quedó.
`state/registry.json` impide procesar dos veces el mismo mes. Para reprocesar uno a propósito: `--force --mes <yyyymm>`.

## Archivo de salida `output/churn_<M>.csv`

| Campo | Contenido |
|---|---|
| `numero_de_cliente`, `probabilidad`, `enviar` | Obligatorios. Probabilidad calibrada de BAJA+2; `enviar` = 1 para los K primeros. |
| `posicion` | Ranking del cliente: sirve para cortar en otro K sin recalcular. |
| `ganancia_esperada` | p·ganancia − (1−p)·costo. |
| `segmento` | `enviar` (top K), `vigilar` (K a 2K) o `resto`. |
| `urgencia` | `inminente`: contactado con riesgo muy alto de irse el mes que viene, para quien el estímulo puede llegar tarde. Conviene priorizar el canal más rápido. |
| `perfil`, `perfil_tasa_b2`, `perfil_desc` | Perfil k-means del cliente (7 dimensiones: transaccional, vínculo, ahorro, crédito, riesgo, canales, trayectoria), ajustado en M-4..M-2, con su tasa histórica de BAJA+2 y sus dos dimensiones más bajas. Orienta la acción comercial; no cambia a quién se envía. |
| `cliente_antiguedad`, `cliente_edad`, `mcuentas_saldo`, `ctrx_quarter`, `cpayroll_trx` | Contexto para el área comercial. |

## Modelos y por qué

Se definieron solo con datos de 201901–201912, como pide la consigna. Se usaron los folds 201907–201910 con 10 semillas; el detalle está en `scripts/valida_2019.py` y `state/validacion_2019.md`.

| Modelo | Qué es | Ganancia media 2019 (K 6–10 mil) |
|---|---|---|
| `retador_base` (E0) | LightGBM con las variables del mes | 202,8 M |
| `retador_ensamble` (E6) | Ensamble de 3 objetivos (BAJA+2; BAJA+1 o BAJA+2; BAJA+1) con lags y deltas | 223,2 M |
| **`campeon` (H1)** | **E6 más la forma de la serie de 6 meses** | **224,4 M** |

- **Lags y deltas:** son el cambio que más pesa, +21 M en los 4 folds. El ensamble y la forma de 6 meses suman poco, pero la forma le gana al ensamble en los 4 folds.
- **Hiperparámetros:** son los de C01.
- **Regla de K:** quedó entre el 90 % y el 98 % de la ganancia óptima de cada mes.

### Ajustes tras los experimentos de 2019 (`exp19/experimentos.md`)

| Cambio | Evidencia en 2019 | Estado |
|---|---|---|
| K = **1,25** × K0 (antes 1,5) | gana los 4 folds; elegido dejando un fold afuera | aplicado |
| Mes con variables rotas: reentrenar sin ellas (`adapt.drop_broken`) | 201910 (14 rotas): +2,7 M meseta, +7,2 M con la regla | aplicado; queda como alerta "adaptación" |
| `retador_perfiles` (H1 + perfiles k-means) | +1,5 M, gana 3 de 4 folds, dentro del ruido | cuarto retador |
| Políticas en sombra: K 1,0/1,25/1,5, prior por BAJA+1 de M-1, umbral por segmento sueldo × actividad | segmento +4,8 M contra el multiplicador elegido, prior inestable | se miden en el panel, no deciden |
| Velocidad, balance activo/pasivo, modelo especial para clientes con sueldo | no mejoran en forma sostenida | descartados |

## Cambiar o agregar un modelo

Todo está en `config/prod.yaml`:
- **Modelos:** `models` define los modelos (mismas opciones que la escalera de experimentos) y `champion` indica cuál se entrega.
- **Promover un retador:** alcanza con cambiar `champion`. No hay que tocar código.
- **Negocio:** la ganancia, el costo, el rango de K y el umbral de probabilidad están en `business`.
- **Alertas:** los umbrales están en `quality`.

El código está separado por responsabilidad: `churn/prod.py` es la orquestación por etapas, `churn/fe_month.py` arma las variables, `churn/backtest.py` entrena y puntúa (lo mismo que se usó en la experimentación) y `dashboard/prod_app.py` es el panel.

## Tiempos

El objetivo es menos de 15 minutos por mes. En la notebook (14 hilos) se esperan unos 2–4 minutos por mes con 10 semillas. El tiempo real queda en el panel (pestaña Operación, columna `segundos_desde_copia`), y hay una alerta si un ciclo pasa de 12 minutos. Si hiciera falta bajar el tiempo, se puede reducir `seeds` en `config/prod.yaml`.

## Prueba 202001–202006 (corrida en la VM de desarrollo, 2 núcleos)

El resultado real de cada mes se conoce 2 meses después. Ganancia real con el K usado, en millones:

| Mes evaluado | Campeón | Retador ensamble | Retador base | Comentario |
|---|---|---|---|---|
| 201911 | 363,9 | 354,5 | 353,3 | |
| 201912 | 265,7 | 268,0 | 247,9 | |
| 202001 | 210,9 | 219,2 | 188,1 | |
| 202002 | −44,8 | −49,6 | −62,3 | Cuarentena: solo 213 BAJA+2 (normalmente ~600). Se dispara la alerta de caída de ganancia. |
| 202003 | 128,3 | 134,2 | 84,8 | |
| 202004 | 177,4 | 170,6 | 153,1 | |

- **Campeón contra los retadores:** el campeón suma más que el retador base en los 6 meses, y casi lo mismo que el ensamble (+5 M en total).
- **Mes roto 202006:** el pipeline detectó 47 variables apagadas y 48 con drift, con PSI 1,43 en las probabilidades. Usó el K de respaldo (6.441 en lugar de 4.000).
- **Tiempos:** en la VM fueron unos 4 minutos de cómputo por mes. En la notebook deberían ser bastante menos.
