# Experimentos con datos de 2019 (contra el campeón H1)

Folds 201907–201910. Métrica principal: ganancia media con K entre 6,000 y 10,000 (millones). 'regla' = ganancia con K = 1,5·K0. Con 4 folds, el p mínimo de la permutación es 0,125; se mira también Δ/ruido (ruido = error estándar entre semillas, combinado).

## A. Variables nuevas (reentrenando)

| modelo | 201907 | 201908 | 201909 | 201910 | media | Δ vs H1 | folds ganados | p_t | Δ/ruido | media regla K |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 (campeón) | 262.9 | 168.2 | 219.5 | 247.0 | **224.4** |  |  |  |  | 235.8 |
| VEL + velocidad de la caída | 265.1 | 166.3 | 219.0 | 245.8 | **224.1** | -0.35 | 1/4 | 0.725 | -0.4 | 235.6 |
| BAL + balance activos/pasivos | 262.5 | 168.8 | 221.2 | 249.1 | **225.4** | +1.00 | 3/4 | 0.173 | 1.1 | 237.1 |
| PERF + perfiles (dimensiones + k-means) | 267.6 | 169.2 | 219.4 | 247.6 | **225.9** | +1.54 | 3/4 | 0.247 | 1.7 | 238.6 |

## A2. Reentrenar sin las variables rotas del mes a predecir

H1 anula la variable sólo en el mes roto (el modelo la vio llena al entrenar); ROTAS la saca de todos los meses.

| mes | variables rotas | H1 meseta | ROTAS meseta | Δ | H1 regla K | ROTAS regla K |
|---|---|---|---|---|---|---|
| 201910 | 14 | 247.0 | 249.7 | +2.7 | 254.2 | 261.4 |

## B. Especialista para clientes con sueldo

Entrenado sólo con clientes que cobran sueldo (todas sus bajas + 30 % de CONTINUA, con historia, velocidad y balance). (a) promedia su probabilidad con la de H1 para esos clientes; (b) sólo reordena dentro del segmento.

| mes | BAJA+2 con sueldo | capturadas H1 | capturadas (a) | capturadas (b) | H1 meseta | (a) meseta | (b) meseta |
|---|---|---|---|---|---|---|---|
| 201907 | 66 | 9 | 7 | 8 | 262.9 | 262.1 | 261.4 |
| 201908 | 55 | 4 | 6 | 7 | 168.2 | 169.0 | 169.6 |
| 201909 | 65 | 11 | 11 | 13 | 219.5 | 220.9 | 222.2 |
| 201910 | 60 | 13 | 14 | 15 | 247.0 | 247.5 | 248.4 |

Δ media (a): +0.45 M (3/4 folds) · (b): +0.98 M (3/4 folds).

## C1. Multiplicador de K (K = mult × K0), puntajes de H1

| mult | 201907 | 201908 | 201909 | 201910 | media |
|---|---|---|---|---|---|
| 1.0 | 282.2 | 182.6 | 238.4 | 266.3 | **242.4** |
| 1.25 | 285.1 | 190.2 | 238.0 | 260.8 | **243.5** |
| 1.5 | 279.2 | 183.1 | 226.7 | 254.2 | **235.8** |
| 1.75 | 274.4 | 183.7 | 210.9 | 246.5 | **228.9** |
| 2.0 | 258.7 | 171.2 | 197.3 | 233.4 | **215.1** |
| elegido en los otros 3 folds (0.8, 0.8, 1.15, 1.25) | 276.1 | 182.6 | 238.6 | 260.8 | **239.5** |
| óptimo (oráculo) | 287.5 | 192.4 | 244.4 | 275.6 | 250.0 |

## C2. Corregir la probabilidad por la tasa de bajas observada

r = tasa de BAJA+1 del mes intermedio / tasa media de los meses de entrenamiento; p' = p·r / (p·r + 1 − p).

| mes | tasa B+1 entren. | tasa B+1 M-1 | r | K regla | K corregido | gan. regla | gan. corregida | Δ |
|---|---|---|---|---|---|---|---|---|
| 201907 | 0.5423% | 0.5180% | 0.96 | 6,326 | 5,961 | 279.2 | 280.5 | +1.2 |
| 201908 | 0.5292% | 0.4582% | 0.87 | 5,862 | 4,952 | 183.1 | 190.5 | +7.4 |
| 201909 | 0.4769% | 0.5001% | 1.05 | 7,518 | 7,983 | 226.7 | 219.4 | -7.3 |
| 201910 | 0.4921% | 0.4107% | 0.83 | 7,196 | 5,778 | 254.2 | 263.5 | +9.3 |

Δ media: +2.67 M.

## C3. Umbral de probabilidad por segmento (sueldo × actividad), aprendido en los otros 3 folds

| mes | K global | gan. global | envíos por segmento | gan. por segmento | Δ | umbrales aprendidos |
|---|---|---|---|---|---|---|
| 201907 | 6,326 | 279.2 | 4,582 | 284.3 | +5.1 | sin0:0.030, sin1:0.022, sin2:0.015, con3:0.015, con4:0.027, con5:0.007 |
| 201908 | 5,862 | 183.1 | 3,518 | 181.6 | -1.5 | sin0:0.030, sin1:0.030, sin2:0.017, con3:0.015, con4:0.027, con5:0.007 |
| 201909 | 7,518 | 226.7 | 5,853 | 242.7 | +16.1 | sin0:0.027, sin1:0.022, sin2:0.012, con3:0.017, con4:0.027, con5:0.010 |
| 201910 | 7,196 | 254.2 | 5,469 | 268.7 | +14.5 | sin0:0.027, sin1:0.022, sin2:0.015, con3:0.015, con4:0.105, con5:0.010 |

Δ media contra la regla global 1,5·K0: +8.52 M · contra el multiplicador global elegido en los otros 3 folds: +4.80 M (lo justo: separa 'cortar por segmento' de 'cortar más arriba').

## Perfiles k-means (ajustados con los meses de entrenamiento de 201910)

Centro de cada perfil en cada dimensión (percentil medio 0–1) y su tasa de BAJA+2 en entrenamiento.

| perfil | tasa B+2 | transaccional | vinculo | ahorro | credito | riesgo | canales | trayectoria |
|---|---|---|---|---|---|---|---|---|
| 7 | 1.724% | 0.24 | 0.32 | 0.32 | 0.35 | 0.46 | 0.38 | 0.45 |
| 2 | 1.418% | 0.32 | 0.32 | 0.35 | 0.90 | 0.02 | 0.45 | 0.46 |
| 6 | 0.474% | 0.41 | 0.46 | 0.40 | 0.63 | 0.48 | 0.45 | 0.45 |
| 4 | 0.239% | 0.46 | 0.48 | 0.49 | 0.35 | 0.47 | 0.48 | 0.32 |
| 1 | 0.132% | 0.43 | 0.45 | 0.59 | 0.39 | 0.47 | 0.45 | 0.68 |
| 3 | 0.118% | 0.67 | 0.62 | 0.59 | 0.59 | 0.47 | 0.59 | 0.27 |
| 0 | 0.062% | 0.64 | 0.58 | 0.52 | 0.40 | 0.47 | 0.56 | 0.57 |
| 5 | 0.048% | 0.71 | 0.64 | 0.65 | 0.62 | 0.47 | 0.60 | 0.72 |

## Puntaje histórico y punto ciego del +3 (12/11/2026)

Puntuador S0 (3 miembros, sin lags) desde 201903 para tener puntajes fuera de muestra; `score_lag` = puntaje de S0 en M-k, `score_delta{k}` = lag1 − lag k. Script: `scripts/exp_puntaje.py`.

| variante | folds | Δ meseta | Δ regla 1,25 | Δ óptimo | folds ganados | Δ/ruido |
|---|---|---|---|---|---|---|
| B3 (miembro BAJA+3) | 201907-201910 | +1,73 | +1,10 | +3,51 | 4/4 | 4,4 |
| SL1 (lag 1) | 201908-201910 | +1,46 | +0,04 | +2,38 | 3/3 | 2,7 |
| SL13 (lags 1 y 3 + delta) | 201910 | +2,73 | +2,23 | −0,11 | 1/1 | 3,5 |
| SL137 (lags 1, 3, 7 + deltas), prueba 2020 | 202002-202004 | −0,33 | +0,87 | −0,29 | 2/3 | — |
| B3, prueba 2020 | 202002-202004 | −1,35 | +2,20 | −1,93 | 1/3 | — |

Lag 7 no se puede medir con 2019 (el mes de entrenamiento T−4 necesita el puntaje de T−11). Ninguna variante se confirma en 2020: H1 sigue de campeón y B3 queda como retador.

## Contraste completo en 2020 (201911-202004, resultado conocido) y transformaciones (12/11/2026)

Δ promedio por mes contra el campeón H1 (prod2), mismas 10 semillas. `scripts/exp_puntaje.py ../exp20 <variantes> ../prod2/state/frames`.

| variante | 2019 Δ meseta (ganados) | 2020 Δ meseta | 2020 Δ regla 1,25 | 2020 ganados |
|---|---|---|---|---|
| BAL (balance activo/pasivo) | +1,0 (3/4) | +1,22 | +3,04 | 5/6 |
| B3 (miembro BAJA+3) | +1,7 (4/4) | +0,43 | +6,60 | 3/6 |
| SL13 (lags 1 y 3 del puntaje) | +2,7 (1/1) | −0,03 | +2,79 | 3/6 |
| VEL (velocidad) | −0,35 (1/4) | −0,12 | +1,71 | 3/6 |
| FIJO (modelo congelado, entrenado una vez con 2019) | — | −0,60 | −0,85 | 1/6 |
| FIJO + percentil mensual de montos | — | −7,30 | −11,63 | 0/6 |

Transformaciones y regularización (2019, 201907-201910):

| variante | Δ meseta | Δ regla 1,25 | Δ óptimo | ganados | Δ/ruido |
|---|---|---|---|---|---|
| IPC (montos en pesos constantes) | −3,38 | −8,15 | −3,39 | 0/4 | −8,1 |
| RANKM (montos en percentil mensual) | −4,38 | −4,92 | −6,21 | 0/4 | −9,0 |
| REG (min_data 400, L1 1, L2 20, 20 hojas, min_gain 0,5) | −11,21 | −14,93 | −15,17 | 0/4 | −28,6 |

Las tres pierden en los 4 folds con mucha diferencia: se descartan sin pasar a 2020. Las transformaciones monótonas (log, estandarizar, winsorizar) no cambian los cortes de un árbol, por eso no se prueban.

## Ventana de entrenamiento de 6 meses (W6) y estrategias sin entrenar (12/11/2026)

W6 = H1 con n_train 6. 2019 (sólo 201909-201910 tienen 5-6 meses previos): Δ meseta −0,23, gana 1/2 (no concluyente).
2020 (201911-202004): Δ meseta +1,84, gana 6/6, Δ regla 1,25 +5,14, Δ óptimo +2,06.

Estrategias sin entrenar: ver `exp20/estrategias.md`. Con K = 3,5 % fijo de la cartera, total 2020:
H1 1.170,0 · H1+PERF+BAL+B3 1.183,2 · W6 1.197,5 · W6+PERF+BAL+B3 1.187,6 (óptimo 1.267,8).

## Prueba de estrés de variables rotas (14/11/2026, sólo 2019)

Folds 201909 y 201910, 5 semillas. Se anulan k = 15, 30 y 50 variables en el mes T: las más fuertes por AUC univariado
de 2019 (`imp`) o elegidas al azar (`azar`). Se comparan tres modelos:
- **congelado:** H1 entrenado normalmente, que ve esas variables en NA.
- **reentrena:** H1 reentrenado sin esas variables.
- **robusto:** H1 sin las variables rotas antes de T, entrenado con 20 % de variables anuladas al azar por mes.

Script: `scripts/estres_eval.py`. Ganancia real con K = 3,5 %. El peso es la fracción de la importancia del campeón.

| escenario | T | peso | sin romper | congelado | robusto | reentrena | reentrena − congelado |
|---|---|---|---|---|---|---|---|
| azar15 | 201910 | 8 % | 267,7 | 267,7 | 271,0 | 269,9 | +2,2 |
| azar30 | 201910 | 15 % | 267,7 | 266,6 | 268,8 | 264,4 | −2,2 |
| azar30 | 201909 | 21 % | 240,1 | 228,0 | 221,4 | 239,0 | +11,0 |
| azar15 | 201909 | 24 % | 240,1 | 233,5 | 226,9 | 236,8 | +3,3 |
| azar50 | 201910 | 24 % | 267,7 | 264,4 | 261,1 | 266,6 | +2,2 |
| azar50 | 201909 | 31 % | 240,1 | 223,6 | 221,4 | 230,2 | +6,6 |
| imp15 | 201909 | 50 % | 240,1 | 197,2 | 206,0 | 231,3 | +34,1 |
| imp15 | 201910 | 50 % | 267,7 | 232,5 | 230,3 | 242,4 | +9,9 |
| imp30 | 201909 | 62 % | 240,1 | 184,0 | 186,2 | 224,7 | +40,7 |
| imp30 | 201910 | 62 % | 267,7 | 225,9 | 221,5 | 228,1 | +2,2 |
| imp50 | 201909 | 74 % | 240,1 | 169,7 | 164,2 | 218,1 | +48,4 |
| imp50 | 201910 | 74 % | 267,7 | 202,8 | 202,8 | 238,0 | +35,2 |

Conclusiones:
- Reentrenar sin las variables rotas gana en 11 de 12 escenarios. La ganancia depende del **peso** de las variables rotas, no de cuántas son.
- El robusto (enmascarado al azar) no protege: queda igual o peor que el congelado. Se descarta.
- La regla de contingencia pasa de "más de 10 variables rotas" a **"peso ≥ 15 % de la importancia del ensamble"** (`adapt.umbral_peso`).
  - 202006 (47 rotas, 19 % de peso): activa.
  - 202002 (0,3 %) y 201910 (~4 %): no activan.

## Estado de las tarjetas cerca del corte (tabulación, sin entrenar)

Folds 201907–201910, ranking H1, K = 3,5 %.
- Los clientes con todas sus tarjetas en cierre (status 6, 7 o 9) **ya están arriba del ranking**: posición mediana ~400, BAJA+2 15,6 %, BAJA+1 31,5 %.
- Cerca del corte son pocos: 124 en 0,6K–K y 149 en K–2K, sumando los 4 folds. Su tasa de BAJA+2 queda bajo el equilibrio (0,8 % y 1,3 %), porque se van antes (BAJA+1).
- La transición de 0 a cierre en el mes tampoco se separa del resto (1,0 % y 2,3 %, con 96 y 133 casos).
- El modelo ya aprovecha esta señal. Las variables derivadas de estado tienen poco margen y no se entrenan.

## Fechas relativas, eventos "pasó a cero" y diversidad del ensamble (14/11/2026, folds 2019, 10 semillas)

Variantes:
- **FECHAS:** H1 + las 6 variables de "fecha" que excluía el frame. En este dataset ya vienen en días relativos: días en mora, días al vencimiento y días desde el alta de Visa y Master. Se suman mora (alguna, nueva, días máximos y su delta) y 8 eventos "pasó a cero" (sueldo, débitos automáticos, transacciones de tarjetas, pagomiscuentas).
- **ET:** H1 con `extra_trees`.
- **DIV:** H1 con num_leaves 127, learning_rate 0,03, min_data_in_leaf 300, feature_fraction 0,5 y bagging_fraction 0,8.

| variante | Δ meseta | Δ regla 1,25 | Δ óptimo | folds ganados | Δ/ruido | correlación con H1 |
|---|---|---|---|---|---|---|
| FECHAS | +3,30 | +2,29 | +5,58 | 4/4 | 6,9 | 0,998 |
| DIV | +4,03 | +5,76 | +4,77 | 4/4 | 7,1 | 0,962 |
| ET | −5,55 | −4,99 | −4,63 | 0/4 | −13,0 | 0,986 |

Combinaciones (promedio de rankings), con meseta media y ganancia total con K = 3,5 % en 201907–201910:

| combinación | meseta | ganancia con K 3,5 % |
|---|---|---|
| H1 | 224,41 | 977,5 |
| H1+PERF+BAL+B3 (ensamble actual) | 226,38 | 989,6 |
| H1+DIV | 227,13 | 989,6 |
| FECHAS | 227,70 | 997,3 |
| **FECHAS+DIV** | **228,71** | **1.001,7** |
| FECHAS+ET+DIV | 226,60 | 1.007,2 |

Conclusiones:
- FECHAS y DIV son las dos primeras mejoras de más de 3 M por mes que ganan los 4 folds.
- DIV además aporta diversidad real: su correlación con H1 baja a 0,962, contra 0,98–0,99 de los miembros actuales.
- Falta confirmarlas en 2020 antes de reentrenar el catálogo.

## DIVF: fechas + árboles grandes (14/11/2026) y nuevo campeón

DIVF = H1 + FECHAS + parámetros DIV.

**2019** (folds 201907–201910, elección): Δ meseta +6,12, Δ regla +11,03, Δ óptimo +8,79, gana 4/4, Δ/ruido 9,5.

Combinaciones con K = 3,5 % (total de los 4 meses):

| combinación | ganancia |
|---|---|
| **DIVF solo** | **1.017,1** |
| DIVF+DIV | 1.007,2 |
| DIVF+PERF | 1.001,7 |
| DIVF+FECHAS | 1.003,9 |
| DIVF+BAL | 996,2 |
| ensamble anterior | 989,6 |
| H1 | 977,5 |

→ **Se elige DIVF solo.**

**2020** (201911–202004, confirmación, ventana de 3 meses, contra H1):

| variante | Δ meseta | meses ganados |
|---|---|---|
| FECHAS | +2,75 | 4/6 |
| DIV | +5,00 | 6/6 |
| DIVF | +9,96 | 6/6 |

Con K = 3,5 %: DIVF 1.247,0 · FECHAS+DIVF 1.230,5 · ensamble anterior 1.183,2 · H1 1.170,0.

**Catálogo congelado** (prod3, entrenado con 201903–201910 + 201911, evaluado en 201912–202004):

| modelo | ganancia | óptimo |
|---|---|---|
| **divf** | **898,6** | 963,7 |
| ensamble anterior | 850,2 | 910,7 |

- divf gana los 5 meses.
- Diferencia de meseta contra `reentrena`, de 1 a 5 meses después del entrenamiento: +20,0 · +14,6 · +6,1 · +3,8 · +5,4.

**Cambio en `config/prod.yaml`:** campeón = divf solo (sin ensamble). Retadores: campeon (H1), base_simple y reentrena. Contingencia por peso: 202006 = 26 % (activa).

## Estrés v2 con divf y respaldo (exp19e2, scripts/estres2_eval.py)
Folds 201909 y 201910, 5 semillas. CONG = divf congelado (201903..T-2 + inter T-1). REL = opción a: misma ventana larga
reentrenada sin las rotas. RE3 = opción b: divf móvil de 3 meses sin las rotas. Ganancia real (M) con K 3,5 %.
Peso = importancia gain del divf congelado que dependía de las variables rotas (valor, lags, deltas, forma 6 m).

| escenario | peso medio | CONG | REL | RE3 |
|---|---|---|---|---|
| sin romper | 0 % | 268,2 | — | 263,8 |
| azar15 | 13,7 % | 258,3 | 262,7 | 258,3 |
| azar30 | 17,9 % | 247,8 | 254,4 | 251,7 |
| imp15 | 48,1 % | 218,1 | 256,6 | 248,4 |
| imp30 | 59,1 % | 198,3 | 248,9 | 246,2 |
| imp50 | 73,5 % | 169,2 | 245,1 | 243,4 |
| rotura en T-1 (15 / 30 vars) | 48 / 59 % | 263,2 / 263,2 | — | — |
| drift x0,5 ctrx / top5 | 11 / 33 % | 267,1 / 265,4 | 265,4 / 265,4 | — |

- Respaldo: REL > RE3 en 9/10 roturas (~+5 M/mes) y RE3 sin romper pierde 4,4 M contra el congelado → opción a.
- Umbral: por fold, peso 5,6 % → REL −3,3; 14,3 % → +4,4; 21-22 % → +9 a +12; ≥ 48 % → +37 a +90. Cruce ~9 % → umbral_peso 0,10.
- Roturas en T-1 cuestan ~5 M aun con mucho peso (sólo afectan lags): no justifican contingencia.
- Drift por escala no daña al congelado ni mejora reentrenando: no tratar PSI/drift como rotura.
- Cambio de código: FechaFeats deja `a_cero_*` en NA si la variable del mes es nula (antes un NA contaba como "pasó a cero").
- Producción (config/prod.yaml): respaldo_divf (ventana del catálogo, reentrenado sólo el mes en que se activa), umbral 0,10.

## Métrica oficial: meseta relativa (desde 2026-11-14)
`churn/utils.meseta_value`: ganancia media con K entre 2,5 % y 4,5 % de la cartera del mes (antes 6-10 mil o 8-12 mil
envíos fijos). La usan backtest, prod (ganancia_meseta), panel_data, exp_puntaje, estrategias y estres_eval.
Las configs viejas con cantidades absolutas siguen funcionando (valores >= 1 = envíos). Verificación: DIVF vs H1 en 2019
con la banda relativa = +8,87 M (4/4), igual que el cálculo manual anterior.
Nuevas variables para la etapa en la nube: `cierres` (fultimo_cierre Visa/Master relativo a la moda del mes + "sin
resumen") y `ratios6` (valor / media de 6 meses de las 30 variables clave). Paquete: paquete_nube_listo.zip.

## Peso de los positivos (exp_spw, 2026-11-15)
divf con scale_pos_weight 2 y 4 (con undersample 0,1 → peso efectivo de las bajas 20 y 40, vs 10), 5 semillas, folds 2019.
Δ meseta vs DIVF: SPW2 −0,60 (0/4), SPW4 −0,74 (1/4); K 3,5 %: 252,6 (DIVF) vs 252,1 y 252,1. Dentro del ruido pero sin
ninguna señal a favor: la asimetría ya la toman el undersample y el corte por ganancia (K / umbral 2,5 %). Descartado;
no se agrega a Optuna (los pesos menores se exploran con undersample 0,2-0,3). La "regla 1,25" cae −25/−61 M porque el
peso descalibra las probabilidades (K0 por umbral se infla): con peso ≠ 1 habría que recalibrar con el peso.

## BAJA+1 descartadas como negativos del miembro base (2026-11-16, a correr en la nube)
En 201903-201906 la mitad de las BAJA+1 se ven como BAJA+2 (ctrx_quarter <= 20: 55 % de BAJA+1, 47 % de BAJA+2, 7 % de
CONTINUA; top 2 % del puntaje fuera de muestra S0: 57 % de BAJA+1, 40 % de BAJA+2). Visa_status >= 6 separa (29 % vs 12 %).
Variantes (opción `b1_descartar` de backtest, sólo afecta al miembro base): B1X_TODAS, B1X_INACT (ctrx_quarter <= 20 y
saldo <= 1000, ~48 % de las BAJA+1), B1X_CONF (top 2 % del puntaje S0 fuera de muestra, ~57 %). Etapa 1 de la nube;
la regla ganadora (Δ >= 1,5 M y >= 3/4 folds) se suma a la base de Optuna. Paquete: paquete_nube_parche.zip.

## Calidad de variables mes a mes (2026-11-16)
scripts/calidad_variables.py sobre los datos crudos 201901-202006 → exp19/calidad_variables.md (hallazgos + alertas),
calidad_alertas.csv y calidad_estadisticas.csv. Principales: transferencias_recibidas en 0 (no existía) hasta 201905;
homebanking cambia de escala (201903, 201905, ×10 en 201911); fultimo_cierre con signo invertido en 201904 y 202006;
mfinanciacion_limite con p99 ×120 en 201904; mforex_sell con valor tope sobrerrepresentado desde 201911 (real).

## Distribución por semillas (etapa 5 de la nube)
backtest guarda ahora la ganancia con K 3,5 % por semilla (k35_por_semilla). scripts/distribucion_semillas.py compara
modelos por semilla (total pareado por semilla, IC 90 % bootstrap, P(semilla > ref)) y semillerío.

## Correcciones de calidad (2026-11-16)
- Producción: las derivadas de variables rotas también se dan por rotas (fe_month.derivadas_rotas: trx_total,
  consumo_total_tc, saldo/limite/uso_limite_tc, transf_neto, ratios de saldo y payroll, rentab_por_producto; y
  ctrx_quarter si se rompen >= 2 canales de transacciones). 202006 pasa de 47 a 53 rotas; peso en divf (modelos
  DIVF_201910) 27,6 % → 42,7 %: la contingencia se activa igual (umbral 10 %). broken.json y frames ya generados de
  prod_val/prod2/prod3 no se regeneraron (los experimentos no usan 202006; la corrida nueva de producción sí lo aplica).
- Variantes para la etapa 1 de la nube: CAL_TRF (transferencias recibidas NA antes de 201906), CAL_HB (homebanking en
  percentil del mes), CAL_MFL (mfinanciacion_limite NA en 201904). Se suman a la base las que ganen >= 1 M y >= 3/4 folds.

## Estrés v3: arrastrar m-1 vs NA vs respaldo (exp19e2, scripts en config/c19_estres3.yaml, 2026-11-16)
divf congelado; rotura en T (201909, 201910), 5 semillas, ganancia K 3,5 % (M, media de los 2 folds).
jun20 = las 53 variables rotas reales de 202006 (con derivadas) aplicadas a T. ARR = rotas reemplazadas por el valor
del cliente en m-1; ARRM = sólo las lentas (rentabilidad, comisiones, márgenes, saldo); REL = respaldo (ventana larga
reentrenada sin las rotas); ARR+REL = promedio de rankings.

| escenario | sano | NA | ARR | REL | ARR+REL |
|---|---|---|---|---|---|
| azar15 (peso ~14 %) | 268,2 | 258,3 | 265,4 | 262,7 | 263,8 |
| azar30 (~18 %) | 268,2 | 247,8 | 258,8 | 254,4 | 259,9 |
| imp15 (~48 %) | 268,2 | 218,2 | 246,2 | 256,6 | 257,2 |
| imp30 (~59 %) | 268,2 | 198,4 | 236,8 | 249,0 | 249,5 |
| imp50 (~74 %) | 268,2 | 169,2 | 216,5 | 245,1 | 244,5 |
| jun20 (real 202006, ~43 %) | 268,2 | 236,8 | 256,6 (ARRM 242,4) | 258,3 | 259,9 |

Arrastrar le gana siempre a dejar NA (+7 a +47). Con poco peso arrastrar ≥ respaldo; con mucho peso gana el respaldo.
El promedio ARR+REL es el mejor o casi en todos (media 255,8 vs REL 254,4 vs ARR 246,7). Arrastrar sólo las lentas
(ARRM) es peor que arrastrar todas. Sólo 2 folds: patrón consistente, magnitudes ruidosas.
Propuesta (no implementada): en meses con rotas, el campeón puntúa con arrastre; si el peso >= ~15 % se entrega el
promedio de rankings campeón-con-arrastre + respaldo.
Etapa 1 de la nube: CAL_INTERP (interpolar meses de entrenamiento rotos) y CAL_SINRENT (sin el grupo rentabilidad).
Etapa 6 de la nube (estrés ampliado): 201909-202004 (8 meses), divf congelado 20 semillas, respaldo 10, escenarios
azar30 / imp30 / jun20; NA vs ARR vs REL vs ARR+REL con IC 90 % bootstrap por mes (scripts/estres_ampliado_*.py).
La regla de producción para meses con rotas se decide con ese resultado.

## Regla de la consigna (aclarada en clase, 2026-11-16)
Modelos y estrategias se definen SÓLO con 2019. Los meses de 2020 que ya tenemos (202001-202006) se procesan con el
pipeline como ejecución mensual simulada (puede actualizarse/recalibrarse con cada mes, como haría en producción) y
sus salidas tienen que estar calculadas para la entrega; en clase llegan los 3 meses siguientes (202007-202009).
Cambios: la etapa 4 de la nube (2020) queda informativa; el estrés ampliado (etapa 6) pasa a los folds 2019
(201907-201910, 5 escenarios); la política de actualización se elige en 2019 con DIVF (móvil 3 meses) vs DIVF_EXP
(creciente) vs DIVF_FIJO (congelado en 201903-201905, 1-4 meses después). Decisiones previas tomadas con 2020 a revisar:
congelado vs reentrena (la degradación se midió en 201912-202004) → se re-decide con DIVF_FIJO en 2019.

## Normalización mensual de montos (etapa 1 de la nube, 2026-11-16)
Antecedente (rolling 3 meses): IPC −3,38 (0/4) y RANKM −4,38 (0/4): con ventanas cortas el drift casi no pesa y la
normalización saca información. Se prueba donde el drift sí pesa (congelado) y con dos formas que conservan ceros y
colas: NORM_ESC / FIJO_ESC (x / mediana de |x|≠0 del mes) y NORM_Z / FIJO_Z (z robusto: (x − mediana)/IQR). Comparar
FIJO_* contra DIVF_FIJO (no contra DIVF).

## Historia del puntaje, revisión (2026-11-16)
SL1 (+1,46, 3/3) y SL13 (+2,73, 1 fold) habían salido positivos en 2019 y se descartaron por 2020 (SL13 −0,03,
SL137 −0,33): con la regla "decisiones sólo con 2019" ese descarte no vale. Se re-prueba sobre divf en la etapa 1:
HIST_SC = lags 1-3 del puntaje S0 + deltas + score_media, score_max y score_meses_alto (meses en el 5 % de mayor riesgo),
con NA al comienzo de la historia para poder correr los 4 folds de 2019. Si gana, producción necesita el puntaje
histórico del propio pipeline en el mismo formato (rank medio de los miembros por mes).

## Pesos de los miembros del ensamble (2026-11-16) — hallazgo grande
Recalculado con los puntajes ya corridos (exp19, 10 semillas, folds 2019), meseta por mes contra el promedio de los 3:
sin el miembro baja1 (base + baja12, pesos 1:1) gana en TODOS los modelos y en 4/4 meses:
H1 +12,7 · DIV +11,0 · FECHAS +11,0 · DIVF +11,4 (1.051 vs 1.006 en 4 meses) · ET +9,8 · REG +13,8 M/mes; K 3,5 % igual
(+10 a +15). baja12 solo ≈ +9 a +13; base solo +4; baja1 solo −30. baja1 empuja al top a clientes que se van el mes
próximo (BAJA+1 en T no se cobran). Pesos 1:2 ≈ 1:1 (se queda 1:1, menos selección).
Adoptado: divf con members [base, baja12] en config/prod.yaml (hay que reentrenar el catálogo) y en toda la nube
(DIVF3 = referencia con baja1). Es el efecto más grande encontrado después de divf.

## Criterio de medición (2026-11-17)
Desde ahora el rendimiento se mide con la distribución de ganancias de 20 semillas (meseta y K 3,5 % por semilla,
comparación pareada por semilla, IC 90 %, P(semilla > ref) y semillerío; scripts/distribucion_semillas.py).
Nube: etapa 1 con 20 semillas por variante; respaldo del estrés ampliado y etapa 4 con 20; confirmación con 30;
Optuna sigue con 3 semillas por prueba (sólo búsqueda: la decisión la toma la confirmación).
BFX (bajas que reaparecen hasta T, fuera del entrenamiento) agregada a la etapa 1 de la nube (2026-11-17).

## Revisión externa (Gemini, 2026-11-17) — qué se tomó
- B3 (miembro BAJA+3) pasaba la regla en 2019 (+1,73, 4/4) y se había descartado mirando 2020 → B3M en la etapa 1 sobre divf sin baja1.
- Descomposición con timing (P(B2)=P(B12)·P(B2|baja)) → variante TIMING + scripts/combinaciones_offline.py (mezclas de rankings).
- Ensamble de políticas (móvil/creciente/congelado) → combinaciones_offline.py con las salidas de la etapa 1.
- K modulado por la tasa de BAJA+1 (3,5 %·√r en [2,6 %, 3,8 %]) → política en sombra `sombra_tasa_b1` (2019 no tiene shocks para elegirla; además el sensor llega con un mes de atraso: la caída de abril 2020 se ve recién al predecir 202004).
- Eco de rotas en M+1: las rotas se guardan como NA (no ceros); lags/deltas del mes siguiente quedan NA; medido en estrés v2 (rotura en T−1): ~−5 M. Si se adopta "completar con m−1", guardar el mes imputado para que el mes siguiente use esa historia.
- Riesgo de tiempo del respaldo en Windows: el respaldo es de 5 semillas y 2 miembros (no 20); se mide en la corrida 202006 forzada; si no entra, versión rápida (63 hojas, lr 0,05).
- No se tomó: rescalado automático por potencias de 10 y reflejo de signo (riesgo de borrar cambios reales; las correcciones puntuales van como CAL_*); fultimo_cierre no está en divf.

## Pipeline: uv y chequeo de entrada (2026-11-17)
pyproject.toml + uv.lock (68 paquetes, versiones fijas); windows/*.bat con `uv run --frozen`; instalar.bat instala uv.
read_month_csv: nombres normalizados (espacios/mayúsculas), tipos forzados (no numérico → NA con aviso), archivo vacío,
filas sin cliente, columnas faltantes/nuevas, duplicados, foto_mes. run: el CSV procesado se mueve a input_procesados/.
Ensayo: windows/prueba_completa_2020.bat (init + 202001..202006 de a uno, tiempos y contingencia).
Política en sombra nueva: sombra_tasa_b1.

## Etapa 7 de la nube: eliminación hacia atrás por grupos (2026-11-17)
scripts/grupos_config.py → config/c19_grupos.yaml: G_REF (divf, 20 semillas) + 23 grupos por nombre (todas las
variables asignadas) + SIN_FECHAS + SIN_HIST6; cada grupo sale con lags, deltas e historia (880 → 865 sin actividad,
730 sin hist6). Evaluación: exp_grupos/grupos.md y grupos_distribucion.md. Regla: si ningún grupo resta (sacarlo gana
en 3-4/4 meses por encima del ruido), no se hace selección con algoritmo genético.

## Resultados de la nube (2026-11-29 a 2026-12-01, VM 12 vCPU, ~40 h) — carpeta resultados_nube/
Todo en folds 2019 (201907-201910), meseta del semillerío, Δ por mes contra divf (2 miembros, 20 semillas).
- Etapa 1: ninguna variante pasa la regla (≥ 1,5 M/mes y ≥ 3/4). Mejores: R6 +1,07 (4/4), CR +0,95, B1X_CONF +0,77,
  CAL_TRF +0,62, B3X +0,57. Restan: DIVF3 (con baja1) −11,5 (0/4, confirma sacar baja1), B3M (miembro BAJA+3) −3,4,
  NORM_Z −5,9, NORM_ESC −1,6, CAL_SINRENT −1,3, BFX −0,4. HIST_SC +0,1.
- Política de actualización: DIVF_EXP (ventana creciente) +2,31 (3/4) pasa la regla; DIVF_FIJO (congelado) −3,27 (0/4);
  normalizar al congelado no ayuda (FIJO_ESC −0,66, FIJO_Z −7,1 vs FIJO). Combinación móvil+creciente +1,97 (3/4).
- Timing (descomposición P(B2)=P(B12)·P(B2|baja)): mejor 0,4/0,4/0,2 = +0,75 (4/4); no pasa.
- Optuna (80 pruebas, 3 semillas): mejores con ~35-41 hojas, lr 0,012, 400-700 rondas, min_data ~56, bagging 0,95.
  Confirmación 30 semillas: cada semilla sola mejora (+1 M/mes, IC > 0) pero el semillerío PIERDE (−0,5 a −0,9/mes,
  1/4) → se queda divf (menos diversidad entre semillas = menos ganancia al promediar). Ganador = REF = divf.
- Etapa 5 (20 semillas, semillerío): 2019 divf 1.054,1 · H1 1.020,5 · base simple 930,4; 2020 divf 1.270,8 · H1 1.203,5
  · base simple 1.089,8. divf gana en 10/10 meses; desvío por semilla ~6 M en 4 meses.
- Etapa 6 (estrés, 20 semillas, 4 meses): NA siempre lo peor (−3 a −32 vs respaldo). Respaldo > mes anterior con roturas
  importantes (imp15 −6,9, imp30 −4,1); ARR+REL vs respaldo: +2,5 / −2,2 / +3,6 / +1,1 / +1,1, IC incluyen 0 → no pasa.
  Regla: contingencia = respaldo (peso ≥ 10 %); por debajo del umbral, completar con m−1 en vez de NA.
- Etapa 7 (grupos): ningún bloque resta ≥ 1,5 M/mes (mejores: sin pagos +1,07 4/4, sin débito/autoservicio +0,84 4/4)
  → no se hace algoritmo genético. Bloques clave: préstamos −10,8, cuentas y saldos −7,9, fechas −3,9, seguros −2,4,
  resumen Visa −1,9, historia 6 m −1,6 M/mes.
- Ventana creciente (DIVF_EXP), confirmación con la distribución de 20 semillas (etapa1_distribucion.md, pareado con DIVF):
  +12,5 M por semilla en los 4 folds (IC 90 % +9,8 a +15,4), 20/20 semillas ganan, semillerío 1.063,3 vs 1.054,1.
  A diferencia de Optuna, mejora tanto cada semilla como el semillerío → se adopta "ventana larga". Producción ya la usa:
  el catálogo entrena con todo 2019 (201903-201910 + inter 201911). La VM se borró antes de correr la confirmación con 30
  semillas; no hizo falta. Queda sin medir si reentrenar cada mes de 2020 agregando meses supera al catálogo congelado;
  con 12+ meses y 10 semillas el reentrenamiento tarda ~35 min con 4 núcleos (> 15 min), así que no entra en la corrida mensual.
