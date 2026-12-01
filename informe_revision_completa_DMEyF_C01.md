# DMEyF 2026 (UBA) - Competencia 01: revisión completa del trabajo (2026-10-28)

Documento para lectura por un LLM. Autor del trabajo: Bruno (B.) Micali Dejter, con Claude. Idioma: español rioplatense.
Orden: 0 restricciones -> 1 respuestas directas -> 2 problema -> 3 datos -> 4 validación -> 5 KPI y corte K -> 6 modelo propio -> 7 modelos ajenos -> 8 ablaciones de Emanuel -> 9 mejoras probadas -> 10 resultado final (agosto) -> 11 correcciones a afirmaciones previas -> 12 lecciones -> 13 archivos -> 14 pendientes.

Convenciones
- "M" = millones de pesos de ganancia. Ganancia(K) = 1.072.500 x TP - 27.500 x (K - TP), con TP = BAJA+2 dentro de los K primeros. Cada acierto extra a K fijo vale ~1,1 M.
- "Meseta" = ganancia media para K = 9.500 a 12.500 (paso 250).
- IC95 = intervalo del bootstrap de Poisson pareado por cliente (300-400 réplicas) sobre predicciones guardadas. Mide el ruido de muestreo de clientes, no el de semillas.
- Folds (entrenar -> validar): A = clase 202103+202104 -> 202106; B = 202103+202104+202105 -> 202106 ("relajado": la clase de 202105 usa información de 202107); C = 202103 -> 202105; D = solo 202104 -> 202106; B_sin03 = 202104+202105 -> 202106. Los miembros "_r" agregan el mes previo al validado con BAJA+1 conocida cuando no está en el entrenamiento.
- "Ensamble real" = los tres miembros de la entrega: prop (binario BAJA+2), prop_b12r (BAJA+1 o BAJA+2, con mes previo), prop_b1r (BAJA+1, con mes previo); promedio de rangos. "Vigente" = la entrega `entrega_ensamble3prop_50sem_k10750_202108_10750.csv` (50 semillas, K = 10.750).

## 0. Restricciones permanentes
1. No usar puntajes del leaderboard privado (pedido explícito del usuario). La única información de agosto usada es cualitativa y la dio el usuario: "el modelo de Emanuel performó muchísimo mejor que el nuestro".
2. No reemplazar la entrega vigente sin pedido explícito. Todas las listas nuevas son candidatas.
3. No abrir https://postmortem-indol.vercel.app/ sin permiso (se preguntó; sin respuesta).
4. Sin clase de agosto no hay forma de medir agosto: todo se mide en folds con meses etiquetados (hasta 202106).

## 1. Respuestas directas
1. Por qué el modelo de Emanuel rindió mejor en agosto (hipótesis principal, con evidencia de folds):
   - Su especialista de deudores (`internet` >= 1), entrenado con el último mes etiquetado. En agosto ese mes fue junio, cuando la tasa de baja de deudores se duplicó y la de clientes con 6+ préstamos se multiplicó por diez. Sacarlo cuesta 15-26 M en los folds de junio y 10 M en mayo; es la pieza que más pesa.
   - Sus variables (lags y deltas sobre montos llevados a percentil, razones, ventanas, sin historia de resumen de tarjeta) con un modelo de más capacidad y objetivo multiclase. Nuestras variables con su receta no lo alcanzan (399,0 en B contra su 450,0).
   - Entrenó sin 202103 (sin historia). El corte no explica la diferencia (11.250 contra 10.750).
2. Qué falló en nuestro proceso: comparábamos contra un ensamble que no era el entregado; los folds miden cosas distintas y el criterio "ganar en A, B y C" premiaba ruido; descartamos B; los hiperparámetros se optimizaron con uno o dos meses de entrenamiento (modelo chico); entrenamos con marzo; el K quedó corto para un mes como junio; no medimos errores por segmento ni vigilamos tasas por segmento.
3. Mejor resultado alcanzado: lista de agosto = nuestro ensamble reentrenado sin 202103 + 20 % del modelo de Emanuel + 0,25 x efecto de su especialista sobre los deudores, cortada en K = 1,5 x K0 = 13.665. En los folds, con la misma regla de decisión, rinde +40,7 (A), +35,0 (D), +53,0 (B sin marzo) y +4,0 (C) M contra la configuración vigente.
4. Qué no se puede saber con estos datos: si el régimen de junio siguió hasta octubre (la clase de agosto). La parte del especialista es una apuesta a que siguió; la parte "sin marzo" y la regla de K están validadas en todos los folds de junio y no pierden en mayo.

## 2. Problema
- Banco, clientes mensuales 202103-202108 (~163-165 mil por mes). Objetivo: lista de clientes que serán BAJA+2 en 202108 (se van en 202110). Clase conocida hasta 202106 (BAJA+2 de 202106 = se fueron en 202108); 202107 solo tiene BAJA+1.
- Tasa de BAJA+2 de la población: 0,59 % (03), 0,70 % (04), 0,53 % (05), 0,67 % (06). Positivos: 1.098 en 202106, 870 en 202105.
- Un acierto paga 39 veces lo que cuesta un error: conviene una lista larga (umbral de equilibrio de probabilidad = 27.500 / 1.100.000 = 0,025).

## 3. Datos: calidad, deriva y cambios de régimen

### 3.1 Calidad y deriva de variables (PSI de cada mes contra 202104-06)
- Fechas de calendario: Master_fultimo_cierre (PSI 5,4 en 202108), Visa_fultimo_cierre (4,7), Fvencimiento, fechaalta. Identifican el mes. Ya estaban excluidas en nuestro pipeline (config.EXCLUIR). Emanuel les resta la moda del mes.
- Visa_Finiciomora / Master_Finiciomora: deriva fuerte (PSI 0,5-4,7) y no están excluidas en nuestro pipeline (casi todo NA; impacto bajo).
- Montos en 202107-202108: deriva moderada (PSI <= 0,06; mrentabilidad 0,058, mcomisiones 0,051). Aguinaldo en 202106: mpayroll PSI 0,21, cpayroll_trx 0,23.
- 202107 alterado en variables categóricas: internet (PSI 0,017; internet=2 cae de 1.318 en 202106 a 551 y internet=3 de 368 a 5; en 202108 vuelve a 1.062 y 232), Visa_status (0,021), Master_status (0,014). En agosto, los lags/deltas a 1 mes de internet comparan contra un julio roto.
- Visa_delinquency > 0: 0,91 % / 0,87 % / 2,65 % / 0,57 % / 0,60 % / 2,53 % (03 a 08): picos de calendario en 202105 y 202108. El fold C (valida mayo) comparte ese artefacto con agosto.
- ccajas_depositos en 202105 (todos ceros): conocido, ya tratado como NA en las variantes v2.
- Conclusión: no hay roturas nuevas de datos que expliquen agosto. Lo de junio es un cambio en la relación variable -> baja (deriva de concepto), no en las variables.

### 3.2 Cambio de régimen en 202106 (lo más importante de los datos)
Barrido de ~150 variables x segmentos (cuartiles o valores), tasa de BAJA+2 por mes y z del salto de junio contra el promedio 03-05. Ningún segmento bajó; los que más subieron:

| Segmento | 202103 | 202104 | 202105 | 202106 | x junio | z |
|---|---|---|---|---|---|---|
| cprestamos_personales en el cuartil superior | 0,29 % | 0,23 % | 0,29 % | 2,06 % | 7,6 | 30,7 |
| mprestamos_personales en el cuartil superior | 0,16 % | 0,07 % | 0,15 % | 0,99 % | 8,0 | 23,4 |
| internet = 1 | 2,36 % | 2,61 % | 1,80 % | 4,75 % | 2,1 | 11,1 |
| internet >= 1 (deudores) | 2,00 % | 2,27 % | 1,60 % | 4,33 % | 2,2 | - |
| Población | 0,59 % | 0,70 % | 0,53 % | 0,67 % | 1,1 | - |

Por cantidad de préstamos personales:

| Préstamos | BAJA+2 03 / 04 / 05 / 06 | BAJA+1 03 / 04 / 05 / 06 / 07 | Clientes 03 -> 08 |
|---|---|---|---|
| 0 | 0,69 / 0,83 / 0,60 / 0,67 % | 0,76 / 0,71 / 0,85 / 0,62 / 0,71 % | 127.046 -> 130.589 |
| 5 | 0,31 / 0,00 / 0,33 / 0,83 % | 0,16 / 0,23 / 0,00 / 0,17 / 1,21 % | 1.288 -> 1.034 |
| 6 o más | 0,31 / 0,33 / 0,27 / 2,93 % | 0,07 / 0,28 / 0,29 / 0,29 / 2,49 % | 5.465 -> 3.618 |

- En 202106, clientes con 6+ préstamos y deudores: 6,59 % de BAJA+2 (n = 2.033); 6+ préstamos sin marca de deudor: 0,35 % (2.878); deudores sin préstamos: 4,19 % (1.957); resto sin préstamos: 0,61 % (126.570).
- Interpretación: una ola de bajas en 202108 (BAJA+2 de junio = se fueron en agosto) concentrada en clientes muy endeudados; el stock de clientes con 6+ préstamos cae de 4.911 (06) a 3.618 (08).
- Atención: la BAJA+1 de 202107 NO es evidencia independiente (son las mismas bajas de agosto vistas un mes después). No hay ninguna etiqueta posterior que confirme si la ola siguió hasta octubre (la clase de agosto). La única señal de persistencia es cualitativa: la lista de Emanuel, que sube a los deudores, rindió mucho mejor en agosto según el usuario.

## 4. Validación

### 4.1 El ensamble que se comparó no era el de la entrega
- Todas las comparaciones de semanas anteriores (bootstrap, informe Docs) usaron como "nuestro ensamble" {prop_b12r, baja12_r, baja1_r}. La entrega usa {prop, prop_b12r, prop_b1r}. Las predicciones de fold de los miembros reales existen (A y C con 20 semillas por miembro; B y D con 10).

| Ensamble | A | B | C | D |
|---|---|---|---|---|
| Real (entrega) | 431,3 | 420,8 | 253,8 | 447,4 |
| Usado antes por error | 421,6 (-9,5 [-16,9; -1,8]) | 418,3 (-2,1) | 259,3 (+5,9) | 443,4 (-3,7) |
| Miembro prop | 429,4 | 401,8 | 235,5 | 433,8 |
| Miembro prop_b12r | 427,8 | 427,4 | 257,0 | 445,7 |
| Miembro prop_b1r | 405,7 | 411,2 | 263,8 | 434,4 |

### 4.2 Los folds no miden lo mismo
Correlación de Spearman entre folds al ordenar 50 experimentos (un miembro cada uno) que tienen los cuatro folds:

| | A | B | C | D |
|---|---|---|---|---|
| A | 1 | 0,29 | 0,13 | 0,80 |
| B | 0,29 | 1 | 0,22 | 0,43 |
| C | 0,13 | 0,22 | 1 | 0,43 |
| D | 0,80 | 0,43 | 0,43 | 1 |

- Coincidencia de signo de "mejora contra el modelo base": A-D 76 %, A-B 64 %, C-D 70 %, A-C 58 %, B-D 56 %.
- C (un mes de entrenamiento sin historia, valida mayo) casi no informa sobre A. Exigir "que gane en A, B y C" mezclaba una señal útil con una casi aleatoria, y penalizó modelos que necesitan historia (Lucía, Emanuel).
- B se había descartado por "fuga": la clase de 202105 usa información de 202107. Esa relajación es la misma para todos los modelos, así que B sirve para comparaciones relativas. Es el único fold con tres meses etiquetados, el volumen más parecido a la entrega (cuatro meses). Su sesgo: favorece a modelos que aprenden del mes más reciente (gap de un mes en lugar de dos).
- A, B y D validan junio: comparten el cambio de régimen de deudores. C valida mayo, sin ese cambio. Ningún fold puede tener el régimen de junio en el entrenamiento y un mes posterior etiquetado para validar.
- Pesos usados en esta revisión para resumir (juicio, no estimación): A 0,30, D 0,30, B 0,25, C 0,15. Además se reporta siempre cada fold por separado y el escenario "junio vs mayo" con igual peso.

## 5. KPI y corte K

### 5.1 KPI
- Meseta 9.500-12.500 + bootstrap pareado por cliente: adecuado para comparar ordenamientos. Limitaciones: (1) no mide el ruido de semillas (se mitiga promediando 3-20 semillas); (2) no evalúa la elección de K; (3) no muestra dónde se equivoca el modelo.
- AUC no discrimina (0,88-0,91 en todos los modelos); F1 tiene su máximo en K de 1.600 a 4.700 porque trata igual FP y FN: no sirve para elegir K. La ganancia sigue siendo el KPI correcto.
- KPI que faltó: errores por segmento. Con él se habría visto en junio que los deudores fuera del corte se iban más que los no deudores dentro del corte (ver 6.3).

### 5.2 El corte K
K óptimo (ganancia suavizada) del ensamble real: A 14.149, B 15.764, C 9.037, D 13.168. En meses tipo junio (1.098 positivos) el óptimo está entre 13 y 16 mil; en mayo (870 positivos), cerca de 9 mil.

| Regla de corte (ensamble real) | A | B | C | D |
|---|---|---|---|---|
| Fijo 10.750 (lo entregado) | 427,1 | 420,5 | 252,2 | 444,7 |
| Fijo 12.000 | 441,1 | 432,3 | 248,6 | 460,9 |
| Fijo 13.000 | 454,3 | 448,8 | 245,3 | 468,6 |
| 1,5 x K0 | 453,5 | 420,3 | 256,1 | 470,8 |
| Óptimo (referencia, no alcanzable) | 454,0 | 451,9 | 266,2 | 468,0 |

- K0 = clientes con probabilidad calibrada del miembro base > 0,025: A 8.687, B 7.384, C 7.044, D 8.506. Bajas esperadas por el modelo: 989 / 829 / 811 / 969 contra 1.098 / 1.098 / 870 / 1.098 reales (el modelo subestima junio).
- En los folds fieles (A, C, D), 1,5 x K0 suma 56 M respecto de 10.750 (~19 M por fold).
- Para agosto, el pipeline ya calculaba K0 = 9.186 y proponía K = 13.779 (1,5 x K0, archivo salida/resumen_entrega_202108_prop.json). Se entregó 10.750.

## 6. Nuestro modelo (entrega vigente)

### 6.1 Configuración
- Pipeline DuckDB (03_features.py -> 09_experimentos.py -> 18_entrega_prop.py). Variables "todas" + bloque prop (4 proporciones): 462 columnas (crudas, dominio, deltas a 1 y 2 meses d1/d2, promedio móvil m3). Excluye fechas de calendario.
- Tres miembros LightGBM binarios: base (BAJA+2; entrena 202103-202106), baja12_r (BAJA+1 o BAJA+2; 202103-202107, con 202107 solo BAJA+1), baja1_r (BAJA+1; 202103-202107). Submuestreo de negativos 10 %.
- Hiperparámetros (Optuna "honesto", prueba 62): learning_rate 0,0170, num_leaves 29, min_data_in_leaf 95, feature_fraction 0,170, bagging_fraction 0,591, lambda_l1 0,028, lambda_l2 0,005, max_bin 63, 275 rondas. 50 semillas. Promedio de rangos. K = 10.750.

### 6.2 Uso de variables (importancia por ganancia, 5 semillas x 3 miembros; 390 de 462 variables con importancia > 0)
- Top: ctrx_quarter 10,2 %, mcaja_ahorro 6,1 %, mpayroll 4,7 %, mpasivos_margen 4,1 %, cpayroll_trx 3,9 %, sin_payroll 3,6 %, trx_total 2,9 %, mcuentas_saldo 2,7 %, mtarjeta_visa_consumo 2,5 %, payroll_sobre_saldo 2,4 %.
- Por grupos: payroll 15,3 %; Visa_* 8,0 %; Master_* 2,4 %; deltas d1 8,3 % y d2 6,3 %; préstamos personales 3,6 %; internet 0,2 %; rankings mensuales 0 % (no están en el set de la entrega).
- Lectura: el modelo se apoya en la foto del mes y casi ignora las variables del segmento que cambió de régimen (internet, préstamos).

### 6.3 Dónde se equivoca (K = 10.750, fold A, valida junio)
- Clientes con 6+ préstamos: dentro de la lista, 531 con 15,8 % de BAJA+2; justo afuera (puestos 10.750-20.000), 620 con 7,6 %, más del doble que el margen interno de no deudores (~3 %).
- Deudores: el ensamble real mete 1.734 en la lista con 172 aciertos; Emanuel (réplica) 1.675 con 144. En deudores, nuestro orden es mejor; el problema es de nivel (cuántos entran), no de orden.
- Agosto: la entrega vigente tiene 1.557 deudores y 389 clientes con 6+ préstamos; la lista real de Emanuel, 1.892 y 407.

### 6.4 Experimentos guardados (~85, un miembro cada uno)
- Ninguno complementa al ensamble real: la mejor mezcla al 20-50 % suma en promedio +2,9 M (prop_dart 20 %: +7,2 / +8,4 / -7,1 / +3,0 en A / B / C / D). El margen de mejora no estaba en lo que ya se había probado.
- Antecedentes relevantes: "multiclase" (puntaje P(BAJA+2), sin pesos) 415,5 / 391,3 / 246,0 / 423,4 contra prop 429,4 / 401,8 / 235,5 / 433,8; "recencia" (peso doble al último mes) solo en A: 423,5.

## 7. Modelos ajenos contra el ensamble real
Meseta (diferencia contra el ensamble real, IC95). A / B / C; D cuando existe.

| Modelo | A | B | C |
|---|---|---|---|
| Ensamble real | 431,3 | 420,8 | 253,8 |
| Emanuel (réplica, 3 semillas) | 407,3 (-23,6 [-46,3; -1,3]) | 450,0 (+28,9 [+7,5; +47,9]) | 224,2 (-28,4 [-49,9; -6,7]) |
| Lucía (árboles grandes) | 434,0 (+3,4) | 404,0 (-15,9) | 231,4 (-22,0) |
| Marasco | 380,2 (-50,8) | 374,7 (-46,0) | 272,2 (+18,9) |
| Receta del curso (crudo) | 395,3 (-35,6) | 408,7 (-11,6) | 261,5 (+8,3) |
| Ensamble + 20 % Emanuel | 431,9 (+0,9 [-5,5; +8,7]) | 437,8 (+17,0 [+9,5; +25,3]) | 264,3 (+10,6 [+1,9; +18,8]) |
| Ensamble + 30 % Emanuel | 432,7 (+1,9) | 443,2 (+22,3 [+11,6; +34,5]) | 261,7 (+8,1) |
| Ensamble + 50 % Emanuel | 428,1 (-2,8) | 449,5 (+28,5 [+13,9; +45,2]) | 254,1 (+0,5) |
| Ensamble + 20 % Lucía | 441,6 (+10,7 [+4,6; +16,3]) | 423,8 (+3,3) | 249,2 (-4,7) |
| Ensamble + 20 % Marasco | 421,6 (-9,5) | 409,4 (-11,1) | 262,3 (+8,6) |

- D (junio, solo abril): Emanuel 436,0 contra 447,4 del ensamble; ensamble + 20 % Emanuel 453,4 (+6,2); + 30 % 454,9 (+7,9).
- Descomposición de la ventaja de Emanuel en B (K = 10.750): con la misma cantidad de no deudores (9.193), su orden encuentra 525 BAJA+2 y el nuestro 499 (+26 aciertos, ~+29 M). En deudores ordena mejor nuestro ensamble (152 contra 143 con 1.557).

## 8. Ablaciones del modelo de Emanuel (3 semillas; diferencia contra su modelo completo, IC95)
Su modelo completo: B 450,0; A 407,3; D 436,0; C 224,2. Se quita o cambia una pieza por vez.

| Variante | B | A | D | C |
|---|---|---|---|---|
| Sin especialista de deudores | -26,4 [-36,9; -16,1] | -21,6 [-32,1; -10,3] | -15,4 [-25,7; -5,2] | -10,5 [-21,0; -0,7] |
| Con nuestros hiperparámetros (275 rondas, lr 0,017, ff 0,17) | -18,7 [-31,8; -7,2] | -15,8 [-28,6; +0,6] | -21,0 [-35,0; -6,4] | +23,2 [+5,5; +41,5] |
| Binario en vez de multiclase | -9,2 [-18,0; -1,6] | -6,5 [-17,0; +4,6] | -9,8 [-20,4; +1,5] | +14,1 [+3,9; +25,4] |
| Sin variables de ventana y razones | -7,3 [-19,3; +4,1] | +9,1 [-3,0; +21,0] | -14,7 [-27,2; -0,5] | +33,1 [+14,4; +53,0] |
| Sin FE histórico de la cátedra | -5,1 [-11,1; +1,3] | +2,6 [-3,3; +8,4] | 0,0 [-7,3; +7,3] | 0,0 |
| Con historia del resumen de tarjetas (lags/deltas de Visa_*/Master_*) | +1,7 [-8,0; +12,4] | +9,9 [-0,8; +19,7] | -2,3 [-11,4; +8,2] | -1,4 [-11,5; +7,6] |
| Sin enmascarar internet en meses anteriores | +3,5 [-2,5; +9,1] | -0,8 [-6,5; +4,7] | 0,0 (un solo mes) | 0,0 (un solo mes) |
| Submuestreo de CONTINUA 10 % en lugar de 20 % | -3,7 [-12,2; +4,2] | +3,1 [-6,0; +13,3] | -3,3 [-14,8; +7,0] | +5,9 [-5,5; +17,9] |
| Solo dos meses (sin 202103, solo B) | -3,4 [-15,7; +7,4] | - | - | - |

- El especialista de deudores es la pieza que más pesa y ayuda en los cuatro folds, incluso entrenado con abril o mayo (sin ver el salto de junio).
- Capacidad (más rondas, más variables por árbol) y multiclase ayudan cuando hay historia y meses (A, B, D) y perjudican con un mes sin historia (C). Eso explica que nuestra optimización, hecha con folds de uno y dos meses, eligiera un modelo chico.
- La segunda etapa de Emanuel suma ~+5 en B (444,9 -> 450,0; único fold donde actúa).
- Historia del resumen de tarjetas, máscara de internet, tasa de submuestreo y sacar 202103 de su modelo no tienen efecto significativo (segunda tanda).

## 9. Mejoras probadas en esta revisión

### 9.1 Sacar 202103 (sin historia) del entrenamiento
- A -> D (dos meses -> solo abril, misma validación): 431,3 -> 447,4 (+16,1).
- B -> B_sin03 (tres meses -> 04+05): 420,8 -> 434,8 (+13,9 [+7,9; +21,3]). Por miembro: prop 401,8 -> 405,1; prop_b12r 427,4 -> 442,2; prop_b1r 411,2 -> 434,4.
- Ganancia de B_sin03 por K: 10.750: 430,4; 12.000: 448,8; 13.000: 460,9 (Emanuel completo en B a K = 13.000: 459,8); 14.000: 471,9.
- No se puede probar en C (solo tiene marzo).

### 9.2 Agregar el efecto del especialista de Emanuel a nuestro ensamble
- delta = rango(Emanuel completo) - rango(Emanuel sin especialista), solo para deudores (internet >= 1); puntaje = ensamble + lambda x delta.
- Ensamble real + 0,5 x delta: A +27,2 [+16,3; +38,8]; B +33,6 [+22,3; +45,7]; D +18,8 [+9,2; +28,9]; C -16,5 [-24,6; -8,8].
- Con lambda = 1: A +25,4; B +35,0; D +11,5; C -48,4. Con lambda = 2 pierde en todos menos B.
- Depende del régimen: rinde cuando los deudores se van más de lo que espera el modelo (junio) y pierde cuando no (mayo). En agosto el especialista de Emanuel se entrenó con junio.

### 9.3 Combinación (ensamble sin marzo + Emanuel + especialista)
Diferencia contra la configuración vigente en cada fold (en A y C "sin marzo" no aplica: se usa el ensamble con marzo; D ya es sin marzo).

| Candidata | A (con marzo) | D (junio, sin marzo) | B sin marzo | C (mayo) |
|---|---|---|---|---|
| Sin marzo | 0 | 0 | +13,8 [+7,9; +21,5] | 0 |
| Sin marzo + 20 % Emanuel | +0,9 | +6,2 | +30,3 [+20,6; +41,8] | +10,6 [+1,9; +18,8] |
| Sin marzo + 0,25 x delta | +18,3 [+11,1; +26,5] | +13,6 [+7,2; +20,5] | +32,6 | -6,9 [-12,7; -0,8] |
| Sin marzo + 20 % Emanuel + 0,25 x delta | +20,1 [+12,0; +28,8] | +23,9 [+15,4; +32,0] | +46,5 [+35,5; +60,2] | -0,8 [-9,5; +7,8] |
| Sin marzo + 20 % Emanuel + 0,5 x delta | +36,5 [+24,9; +47,8] | +29,8 [+19,3; +42,3] | +54,6 [+39,9; +69,0] | -15,0 [-25,3; -4,9] |

- Con igual peso para el escenario junio (promedio A, D, B) y mayo (C): "+ 20 % Emanuel + 0,25 x delta" = +14,7 por fold; con 0,5 x delta = +12,7; "+ 20 % Emanuel" solo = +11,5. Con los pesos de la sección 4.2: 0,25 -> +24,7; 0,5 -> +31,3.
- Elegida: sin marzo + 20 % Emanuel + 0,25 x delta. Es la única que gana en todos los folds de junio sin perder en mayo.
- Corte para la elegida (D / B sin marzo / C): K 10.750 -> 470 / 473 / 255; K 13.000 -> 480 / 477 / 246; 1,5 x K0 -> 480 / 474 / 256. 1,5 x K0 es el más equilibrado.
- Robustez: con pesos vecinos (Emanuel 10-30 %, lambda 0,15-0,35) el promedio junio-mayo queda entre +12,3 y +14,9 M por fold; sacando una semilla de Emanuel por vez, las diferencias cambian menos de 3 M. Lambda funciona como apuesta a la persistencia del régimen: 0,15 -> junio +23,2 / mayo +6,5; 0,35 -> junio +35,8 / mayo -7,2 (w = 0,2).
- Sumar Lucía al 10 %: A +5,5 [+2,1; +8,7], B sin marzo -0,7, C -1,5. No se incluye.

### 9.3b Regla de decisión completa (cada método con su propio corte)
Ganancia realizada en el fold con la lista que cada método habría entregado; IC95 del bootstrap pareado de la diferencia.

| Fold | Vigente: ensamble con marzo, K 10.750 | Final: sin marzo + 20 % Emanuel + 0,25 delta, K = 1,5 x K0 | Diferencia |
|---|---|---|---|
| A | 427,1 (657 aciertos) | 467,8 con K 13.030 (751 aciertos) | +40,7 [+22,6; +63,2] |
| D | 444,7 (673) | 479,6 con K 12.759 (755) | +35,0 [+16,6; +56,5] |
| B sin marzo | 420,5 (651) | 473,5 con K 10.821 (701) | +53,0 [+35,9; +69,3] |
| C | 252,2 (498) | 256,1 con K 10.566 (497) | +4,0 [-8,6; +17,9] |

- Positiva en los cuatro folds; significativa en los tres que validan junio. En mayo (sin cambio de régimen) empata.
- Advertencia de selección: los pesos (20 %, 0,25) y la regla de K se eligieron mirando estos mismos folds sobre una grilla chica; el sesgo es menor que los efectos medidos, pero existe.

### 9.4 Nuestras variables con la receta de Emanuel (job 057)
Nuestras 462 variables (bloque prop) con su receta: lr 0,027, 31 hojas, min_data_in_leaf 200, feature_fraction 0,5, max_bin 255, 500 rondas, CONTINUA al 20 %, BAJA+1 a peso 0,5. 5 semillas. Diferencia contra el ensamble real (IC95):

| Variante | B | A | D | C |
|---|---|---|---|---|
| Multiclase, puntaje P(BAJA+1)+P(BAJA+2) | 399,0 (-21,1 [-39,5; -4,3]) | 387,5 (-43,1) | 400,9 (-46,1) | 257,7 (+4,3) |
| Binario BAJA+2 | 386,0 (-34,4) | 371,7 (-58,7) | 369,8 (-77,5) | 233,8 (-20,1) |
| Binario BAJA+1/BAJA+2, BAJA+1 a 0,5 | 394,8 (-25,5) | 384,8 (-45,9) | 401,9 (-44,6) | 255,0 (+1,8) |
| Multiclase + mes previo con BAJA+1 (como miembros _r) | 399,0 (-21,1) | 362,3 (-68,3) | 369,4 (-77,1) | 272,6 (+19,5) |
| Ensamble + 25 % multiclase | 415,5 (-5,0) | 423,2 (-7,9) | 436,9 (-10,0) | 257,7 (+4,1) |

- Con nuestras variables, más capacidad y multiclase empeoran. La receta de Emanuel rinde por sus variables (montos a percentil por mes, razones y ventanas, sin historia de resumen de tarjeta), no por sí sola. Hipótesis: nuestras variables crudas derivan entre meses (inflación, aguinaldo) y un modelo grande aprende niveles de cada mes.
- Conclusión práctica: para capturar la ventaja de Emanuel conviene usar su modelo como componente (20 %) y el efecto de su especialista, no copiar su receta sobre nuestras variables.

### 9.5 Lo que no sirvió
- Ajuste de deriva por percentiles de 14 montos + resta de la moda (receta del curso, job 051): A -1,9 [-7,7; +5,3]; B -1,5; C -4,4 [-9,0; -0,3].
- `internet` aprendida solo del último mes en nuestro ensamble (job 052): correlación de rangos 0,9997 con la vigente; casi sin cambio.
- Sumar miembros de los ~85 experimentos guardados: +2,9 M como máximo.

## 10. Resultado final: listas de agosto
Componentes de agosto: ensamble sin 202103 reentrenado (20 semillas por miembro; base 202104-06, _r 202104-07; models_s03); modelo de Emanuel completo y sin especialista (10 semillas cada uno, mismo armado que su repo, en float32); K0 del miembro base sin marzo = 9.110 (bajas esperadas por el modelo: 944) -> K = 1,5 x K0 = 13.665. Puntaje final = 0,8 x rango(ensamble sin marzo) + 0,2 x rango(Emanuel) + 0,25 x [rango(Emanuel) - rango(Emanuel sin especialista)] solo en deudores (internet >= 1 en 202108).

| Lista de agosto | K | Deudores | Clientes con 6+ préstamos | Clientes de la vigente que conserva | Clientes nuevos |
|---|---|---|---|---|---|
| Vigente (entregada) | 10.750 | 1.557 | 389 | 10.750 | 0 |
| Vigente con K = 13.665 | 13.665 | 1.808 | 491 | 10.750 | 2.915 |
| Sin marzo | 13.665 | 1.841 | 517 | 10.581 | 3.084 |
| Sin marzo + 20 % Emanuel | 13.665 | 1.926 | 497 | 10.569 | 3.096 |
| **Final: sin marzo + 20 % Emanuel + 0,25 delta** | **13.665** | **2.019** | **513** | **10.567** | **3.098** |
| Igual con 0,5 delta (apuesta más fuerte al régimen) | 13.665 | 2.175 | 533 | 10.564 | 3.101 |
| Final con K = 10.750 | 10.750 | 1.751 | 427 | 10.180 | 570 |

- Archivo: v2/salida/final_sin_marzo_em20_esp025_k13665.csv (13.665 ids, uno por línea, sin encabezado, sin repetidos, todos presentes en 202108; mismo formato que la entrega). Copia adjunta: lista_final_agosto_sin_marzo_em20_esp025_k13665.csv.
- Estabilidad: con 10 semillas de Emanuel en lugar de 5 cambian 40 clientes (99,7 % de solape).
- Contiene 10.554 de los 11.250 clientes de la lista real de Emanuel (la vigente contenía 9.128).
- Rendimiento esperado según los folds (sección 9.3b): +35 a +53 M en meses tipo junio y +4 M en un mes tipo mayo, contra la entrega vigente. La parte del especialista solo rinde si el régimen de junio siguió en agosto-octubre; la parte "sin marzo" y la regla de K no dependen de eso.
- No reemplaza la entrega vigente: es la candidata recomendada; la decisión es del usuario.

## 11. Correcciones a afirmaciones previas (para no heredar errores)
1. "Nuestro ensamble = 421,6 / 418,3 / 259,3" era otra combinación de miembros. El real es 431,3 / 420,8 / 253,8 (D 447,4). Todas las diferencias publicadas antes contra "nuestro ensamble" (informe Docs, informe v2) están medidas contra la combinación equivocada; la tabla de la sección 7 las reemplaza.
2. "La BAJA+1 de julio confirma que el régimen siguió": falso; son las mismas bajas de agosto que la BAJA+2 de junio.
3. "La ventaja de Emanuel es de deudores": incompleto. En B su ventaja estaba en el orden de los no deudores; en deudores ordena mejor nuestro ensamble. Lo que sí pesa (ablación) es su especialista, que cambia el nivel del segmento.
4. "Descartar B por fuga": exagerado. La relajación es común a todos los modelos; B es el único fold con tres meses etiquetados.
5. "Mantener la entrega vigente es lo más prudente": se apoyaba en folds que no podían ver el cambio de régimen, en el ensamble equivocado y en un K que dejaba plata en junio.
6. "C es el escenario de costo si el régimen se revierte": sigue siendo la mejor aproximación disponible, pero C también mide otra cosa (un mes de entrenamiento sin historia), por eso penaliza capacidad y multiclase.
7. Las candidatas c2-c10 del 27/10 usaban el ensamble con marzo y K = 10.750; quedan superadas por las de la sección 10.

## 12. Lecciones (qué hacer distinto en la próxima competencia)
1. Validar con folds que se parezcan a la entrega en meses de entrenamiento e historia; pesar los folds por representatividad y revisar si ordenan igual (correlación entre folds) antes de exigir que una mejora gane en todos.
2. Optimizar hiperparámetros en folds con tantos meses como la entrega; un modelo chico elegido con uno o dos meses queda corto con cuatro.
3. No entrenar con meses sin historia cuando el modelo depende de lags y deltas.
4. Elegir K con una regla que dependa de las bajas esperadas (1,5 x K0 rindió mejor que cualquier K fijo en los folds fieles), no con el centro de la meseta.
5. Monitorear cada mes la tasa de baja por segmento (barrido de la sección 3.2) y tratar los segmentos que cambian de régimen con un especialista entrenado en el último mes.
6. Medir errores por segmento (dentro y fuera del corte), no solo la ganancia agregada.
7. Comparar siempre contra el ensamble que realmente se entrega.

## 13. Archivos e infraestructura
- PC del usuario (Windows, i7-13620H, 16 hilos, 15,7 GB): Desktop/competencia_01_pipeline. Cola v2/worker.py (jobs en v2/jobs, marcas en v2/done, logs en v2/logs).
- Jobs de esta revisión: 053 y 058 (ablaciones de Emanuel, módulo v2/emanuel/emavar.py), 055 (ensamble sin marzo: fold B_sin03 y agosto en models_s03, salida/S08_score.npy), 056 (Emanuel sin especialista en agosto: v2/salida/E08ne_s*.npy), 056b (K0 de agosto: salida/k0_s03.json), 057 (nuestras variables con la receta de Emanuel: experimentos/preds/emvp_*).
- Predicciones de folds: experimentos/preds/<exp>/<fold>_s<k>.npy (nuestro pipeline); v2/preds/RC_emv_<variante>_<fold>_s<k>.npy y RC_emanuel_* (Emanuel).
- Scripts de análisis en la VM ($HOME/w): common.py (carga, meseta, bootstrap), inv1/inv2 (inventario), blend1, audit1-3, regimen, prestamos, seg1, imp, kcurve, krule, abl, esp, s03, final_eval2, agosto_final.
- Listas finales: v2/salida/final_<candidata>_k<K>.csv.

## 14. Pendientes
1. Medir agosto de verdad: si el sitio de post-mortem publica la clase de 202108, con permiso del usuario se puede evaluar cada lista directamente (hoy no se abrió; restricción 0.3).
2. Especialista propio: entrenar un especialista de deudores con nuestras variables (último mes, selección por canaritos) para no depender del modelo de Emanuel. No se hizo: con nuestras variables, los modelos de más capacidad empeoraron (9.4).
3. Variables estacionarias: probar en nuestro pipeline montos a percentil por mes + razones y ventanas al estilo de Emanuel junto con más capacidad (la hipótesis de 9.4). El ajuste de percentiles solo, con la receta del curso, no rindió (9.5).
4. Optimizar hiperparámetros en folds con tres o más meses (B_sin03) en lugar de A y C.
5. Ablaciones de Emanuel: completas (sección 8).
6. Pipeline para la competencia 02: carpeta "modelo para competencia n2" en el Escritorio (README, config.py, correr.py, pipeline/). Implementa el modelo final de la sección 10 con meses detectados del CSV, modo validación (--validar AAAAMM) y diagnóstico de régimen y deriva. Verificado con C01: en modo entrega reproduce la lista final (98,9 % igual a igual K; K = 13.232 por K0 = 8.821); en modo validación sobre 202106 gana 476,4 M con su K (ensamble solo 462,1; Emanuel solo 426,9). Su diagnóstico de régimen detecta solo el salto de préstamos personales de junio.
7. Corregir el informe de Docs (sus comparaciones usan el ensamble equivocado): se agregó una sección de corrección con fecha 28/10.
