# Modelo base de churn bancario (DMEyF 2026): especificación para iniciar un proyecto nuevo

Documento para lectura por un LLM. Describe el mejor modelo obtenido en la competencia 01 (C01) de DMEyF 2026 (UBA) y su implementación en la carpeta `modelo para competencia n2` (Escritorio del usuario). Usuario: Bruno Micali Dejter. Idioma de trabajo: español rioplatense.
Usar este documento como punto de partida. Antes de cambiar el modelo, leer las secciones 7 (evidencia), 9 (riesgos) y 10 (reglas de trabajo).

## 1. Problema
- Datos: un CSV con una fila por cliente y mes (`numero_de_cliente`, `foto_mes` AAAAMM, ~153 variables del banco). En C01 fueron 202103-202108, con ~163-165 mil clientes por mes.
- Objetivo: lista de clientes que serán BAJA+2 en el último mes del archivo (mes_pred).
- Clase (`clase_ternaria`), calculada solo con los meses <= mes de corte:
  - BAJA+1: el cliente no está en m+1.
  - BAJA+2: está en m+1 y no está en m+2.
  - CONTINUA: está en m+1 y en m+2.
  - Vacía cuando el futuro necesario no está en el archivo.
- Estructura temporal: L = mes_pred - 2 es el último mes con BAJA+2 conocida. mes_pred - 1 (el mes "intermedio") solo tiene BAJA+1.
- Ganancia (C01): +1.072.500 por cada BAJA+2 incluida en la lista y -27.500 por cada otro cliente incluido. La probabilidad de equilibrio es 0,025. Se entregan K ids, uno por línea y sin encabezado; en C01 la cátedra pedía K entre 8.000 y 15.000.
- Tasa base de BAJA+2: 0,53-0,70 % por mes, entre 870 y 1.139 positivos.

## 2. El modelo (definición exacta)
puntaje = 0,8 x E + 0,2 x M + 0,25 x (M - N) x deudor

- **E**: nuestro ensamble. Para cada semilla se promedian los rangos de sus 3 miembros; después se promedia sobre semillas.
- **M**: modelo de Emanuel Valdez completo, como promedio de rangos sobre semillas.
- **N**: el mismo modelo de Emanuel con el especialista de deudores apagado.
- **deudor**: `internet` >= 1 en mes_pred.
- Todos los términos son promedios de rangos en [0, 1] y no se re-rankean antes de combinarse.

Corte: K = round(1,5 x K0), donde K0 es la cantidad de clientes con probabilidad calibrada del miembro base de E mayor a 0,025. K se acota al rango del reglamento.

### 2.1 E: nuestro ensamble
- Variables: 461 columnas (SQL en DuckDB, un mes por vez; los lags se toman con JOIN contra m-1 y m-2):
  - las crudas del banco;
  - 13 de dominio: `tiene_visa`, `tiene_master`, `tarjetas_en_cierre`, `sin_payroll`, `consumo_total_tc`, `saldo_total_tc`, `limite_total_tc`, `uso_limite_tc`, `trx_total`, `transf_neto`, `rentab_por_producto`, `antiguedad_sobre_edad`, `payroll_perdido`;
  - deltas a 1 y 2 meses (x - lag) de todas las numéricas, salvo edad, antigüedad y fechas;
  - 4 proporciones: caja/saldo, saldo/límite TC, saldo TC/límite TC, payroll/saldo.
- Variables excluidas:
  - fechas de calendario: `Visa_fultimo_cierre`, `Master_fultimo_cierre`, `Visa_Fvencimiento`, `Master_Fvencimiento`, `Visa_fechaalta`, `Master_fechaalta`;
  - `n_meses_visto`.
- Miembros (LightGBM binario):

  | Miembro | Positivo | Meses de entrenamiento |
  |---|---|---|
  | base | BAJA+2 | los 3 últimos con BAJA+2 conocida (L-2..L) |
  | baja12_r | BAJA+1 o BAJA+2 | L-2..L + mes intermedio (ahí solo cuenta la BAJA+1) |
  | baja1_r | BAJA+1 | L-2..L + mes intermedio |

- Muestreo: se conservan todos los positivos de cada miembro y el 10 % del resto. El muestreo es determinístico: `hash(id*1000 + mes + semilla) % 10000 < 1000`.
- Nunca se entrena con un mes sin historia (sin mes anterior en el archivo).
- Hiperparámetros: lr 0,01703; num_leaves 29; min_data_in_leaf 95; feature_fraction 0,1702; bagging_fraction 0,5914; bagging_freq 1; lambda_l1 0,0284; lambda_l2 0,0053; max_bin 63; 275 rondas.
- 20 semillas (20260920 + i). Probabilidad calibrada del miembro base: p / (p + (1 - p) / 0,1).

### 2.2 M y N: modelo de Emanuel Valdez
Su código, sin cambios: https://github.com/emavaldez/primeracompetencia, commit ec1fa75, archivo `tips_ale_bolano_fe.py`, md5 dc9451325f8b1ce28ef8cd225783663c.

- **Variables:**
  - 14 montos llevados a percentil por mes con cero fijo; a las fechas de cierre se les resta la moda del mes;
  - lags y deltas a 1 y 2 meses;
  - razones y ventana de 3 meses (ratiolag1, ratioavg3, avg3, min3, max3, ratiomax3);
  - el FE histórico de la cátedra (tendencia y promedio de 3 meses);
  - sin historia del resumen de tarjetas.
- **Modelo general:** LightGBM multiclase con los 3 últimos meses con clase.
  - CONTINUA submuestreada al 20 %; BAJA+1 con peso 0,5.
  - lr 0,027; 31 hojas; min_data_in_leaf 200; feature_fraction 0,5; 500 rondas.
  - Puntaje: P(BAJA+1) + P(BAJA+2).
  - `internet` en 0 en los meses previos al último, así que su efecto se aprende solo del último mes.
- **Especialista de deudores** (`internet` >= 1):
  - binario, entrenado solo con el último mes con clase;
  - variables elegidas con canaritos (unas 20 de 1.160);
  - se combina con el general en el segmento: el nivel lo da el máximo de los dos y el orden la suma de sus logits.
- **Segunda etapa:**
  - un LightGBM chico (4 hojas, 100 rondas, 25 variables fijas) que reordena la franja de puestos 8.000-30.000 entre los no deudores;
  - se entrena con L-1 y L puntuados por un modelo que no vio esos meses.
- **Adaptación nuestra:**
  - se cargan solo los meses crudos de L-6 a L para entrenar y de mes_pred-2 a mes_pred para puntuar;
  - montos en float32 para caber en 16 GB;
  - 10 semillas: 800029, 800083, 800119, 800131, 800209, 800221, 800333, 800357, 800419, 800441.

## 3. Implementación (carpeta `modelo para competencia n2`)
| Archivo | Rol |
|---|---|
| `config.py` | todos los parámetros (rutas, ganancia, K_RANGO, meses, semillas, pesos) |
| `correr.py` | orquestador reanudable. `python correr.py` = entrega; `--validar AAAAMM` = backtest; `--rapido` = prueba de humo; `--semillas-ensamble N`; `--semillas-emanuel N`; `--pasos a,b` |
| `pipeline/datos.py` | CSV -> `base.parquet` con la clase calculada solo con meses <= corte |
| `pipeline/diagnostico.py` | barrido de régimen (tasa de BAJA+2 por segmento y mes, z de dos proporciones), PSI por variable y evaluación del backtest |
| `pipeline/variables.py` | variables de E |
| `pipeline/ensamble.py` | entrena y puntúa E; guarda `ensamble.npz` (ids, puntaje, prob_base) |
| `pipeline/emanuel.py` + `emanuel_codigo/` | M y N; guarda `emanuel.npz` |
| `pipeline/mezcla.py` | puntaje final, K y `entrega_<mes>_k<K>.csv`; además `ranking_<mes>.csv` y `mezcla.json` |
| `README.md`, `informe_revision_completa_DMEyF_C01.md` | uso y evidencia completa |

- Salidas en `salida/<mes>/` (o `salida/validacion_<mes>/`).
- Requisitos: duckdb, lightgbm >= 4.7, pandas, numpy, pyarrow.
- Tiempos medidos en la PC del usuario (i7-13620H, 16 hilos, 15,7 GB): entrega completa ~2 h (Emanuel ~90 min); backtest liviano ~27 min.

## 4. Protocolo de validación
- Backtest fiel = `--validar M`. Corta el archivo en M, recalcula la clase sin futuro, entrena exactamente como en la entrega y mide con la clase real de M (hace falta que M+2 esté en el CSV).
- Métricas:
  - ganancia con el K elegido (la de decisión);
  - meseta = ganancia media para K de 9.500 a 12.500 cada 250;
  - IC95 con bootstrap de Poisson pareado por cliente;
  - aciertos por segmento (deudores y resto).
- Folds que se usaron en C01 (entrenamiento -> validación):

  | Fold | Entrena | Valida | Nota |
  |---|---|---|---|
  | A | 202103-04 | 202106 | fiel |
  | B | 202103-05 | 202106 | "relajado": la clase de 05 necesita 07; vale para comparar modelos entre sí |
  | C | 202103 | 202105 | un mes sin historia; casi no informa: Spearman 0,13 con A |
  | D | solo 202104 | 202106 | fiel |

- Reglas: comparar siempre contra el modelo que realmente se entrega; mirar cada fold por separado; desconfiar de un fold que ordena distinto que los demás.

## 5. Resultados (C01)
- Diferencia de la lista completa contra la entrega de C01 (ensamble con 202103, K fijo 10.750), cada uno con su propio K:

  | Fold | Diferencia (IC95) |
  |---|---|
  | A | +40,7 [+22,6; +63,2] |
  | D | +35,0 [+16,6; +56,5] |
  | B sin 202103 | +53,0 [+35,9; +69,3] |
  | C | +4,0 [-8,6; +17,9] |

- Backtest del pipeline en 202106 (10 semillas de E, 3 de M y N):

  | Lista | Ganancia con K = 12.676 | Meseta | Aciertos |
  |---|---|---|---|
  | Final | 476,4 | 461,6 | 750 |
  | Solo E | 462,1 | - | - |
  | E + 0,2 M sin el término del especialista | 457,7 | - | - |
  | Solo M | 426,9 | - | - |

- Entrega reproducida para 202108:
  - K0 = 8.821, K = 13.232, 1.972 deudores en la lista;
  - 98,9 % de coincidencia con la lista validada a mano;
  - correlación de rangos E 0,9996; M 0,997.
- Sin la clase de 202108 no hay medición de agosto. Según el usuario, el modelo de Emanuel rindió mucho mejor que nuestra entrega original en el leaderboard. No se usan puntajes privados.

## 6. Datos: hallazgos que condicionan el modelo
- **Cambio de régimen en 202106 (bajas en agosto):**
  - clientes con 6 o más préstamos personales: BAJA+2 de ~0,3 % (03-05) a 2,93 %;
  - deudores (`internet` >= 1): de ~2 % a 4,33 %.
  - Ningún segmento bajó. La BAJA+1 de 202107 son las mismas bajas, no es evidencia independiente.
- **Deriva:**
  - fechas de cierre y de inicio de mora (cambian cada mes);
  - aguinaldo en 202106 (mpayroll, PSI 0,21);
  - `internet` alterada en 202107;
  - picos de calendario en Visa_delinquency en 202105 y 202108;
  - ccajas_depositos rota en 202105.
- **Importancia en E:** ctrx_quarter 10 %, payroll 15 % en total, `internet` 0,2 %, préstamos 3,6 %. Por eso E necesita el especialista de M para el segmento que cambió.
- **El K óptimo cambia con el mes:** 13-16 mil en meses como junio y ~9 mil en mayo. Un K fijo deja ganancia sin capturar.

## 7. Evidencia de cada decisión
| Decisión | Evidencia (C01) |
|---|---|
| No entrenar con meses sin historia | +13,9 [+7,9; +21,3] en B; +16,1 en junio con dos meses |
| K = 1,5 x K0 | +56 M en total contra K = 10.750 en los folds fieles A, C y D |
| Especialista de deudores | Es la pieza que más pesa en M: sacarlo cuesta 15-26 M en los folds de junio y 10 en mayo |
| 0,25 x (M - N) | Con 0,5: junio +19 a +34, mayo -16,5. Con 0,25: neutro en mayo |
| 20 % de M | +17,0 en B y +10,6 en C sin perder en A ni D |
| No copiar la receta de M sobre las variables de E | Empeora de -21 a -78 en junio. La ventaja de M está en sus variables |
| Capacidad y multiclase en M | Ayudan con historia y meses (+6 a +21) y perjudican con un mes sin historia (C) |
| Lo que no importó | Percentiles solos sobre la receta del curso; FE de la cátedra; historia del resumen de tarjetas; máscara de `internet`; submuestreo 0,1 vs 0,2; sumar Lucía o los ~85 experimentos guardados (como mucho +3 M) |

## 8. Cómo extenderlo (ideas ordenadas por valor esperado)
1. **Especialista propio** sobre las variables de E (último mes, selección por canaritos), para no depender de M.
2. **Variables estacionarias en E** (montos a percentil por mes, razones, ventanas) junto con más capacidad. Es la hipótesis de por qué la receta de M funciona solo con sus variables.
3. **Hiperparámetros:** optimizarlos con backtests que tengan tantos meses como la entrega; los actuales salieron de folds de 1-2 meses.
4. **N_MESES_ENTRENA:** con archivos más largos, probar de 4 a 6 con `--validar`.
5. **Peso del especialista según el régimen:** que λ dependa del z del segmento en el último mes con clase, en lugar de un 0,25 fijo.
6. **Especialistas para otros segmentos:** uno por cada segmento que aparezca en `diagnostico_regimen.csv` con z alto.

## 9. Riesgos y supuestos
- El término del especialista apuesta a que el régimen del último mes con clase continúa. Si se revierte, pierde (en mayo de 2021 costaba -16,5 con λ = 0,5).
- Los pesos 0,2 / 0,25 / 1,5 se eligieron con los mismos folds de C01 sobre una grilla chica. Con pesos vecinos el resultado es estable: promedio junio-mayo de +12 a +15 M por fold.
- El código de M tiene constantes ajustadas con datos de C01:
  - `ROTAS` (ccajas_depositos rota en 202105);
  - `PERCENTIL_CERO_FIJO` (los 14 montos que se llevan a percentil);
  - `VARIABLES_2` (las 25 variables de la segunda etapa).
  - Revisarlas si cambian los datos.
- Memoria: M necesita ~10 GB con la ventana de meses y float32. Con muchos más clientes por mes puede no entrar en 16 GB.
- Reproducibilidad: el muestreo de E depende del `hash` de DuckDB, y el orden de filas está fijado (ordenadas por id y mes).

## 10. Reglas de trabajo con el usuario
- No usar puntajes del leaderboard privado.
- No reemplazar una entrega sin pedido explícito; las listas nuevas son candidatas.
- Pedir permiso antes de abrir https://postmortem-indol.vercel.app/.
- El cómputo pesado corre en la PC del usuario: carpeta Escritorio, cola `competencia_01_pipeline/v2/worker.py` (jobs en `v2/jobs`). En la shell del dispositivo no se pueden borrar archivos.
- Antes de entregar en una competencia nueva:
  - confirmar ganancia y K_RANGO en el reglamento;
  - correr `--validar` sobre el último mes con clase;
  - revisar `diagnostico_regimen.csv`.
