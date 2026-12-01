# Escalera de experimentos

Métrica: ganancia media (millones) con K entre 8,000 y 12,000. Se acepta un paso si mejora la media en más de 3 M y gana en al menos 6 de 8 folds. Mismas semillas y folds en todos los pasos.

| paso | agrega | padre | meseta | Δ vs padre | folds que mejora | AUC | ganancia K=10.000 | decisión |
|---|---|---|---|---|---|---|---|---|
| E0 | línea de base: variables crudas del mes, 3 meses, sólo BAJA+2, 10 % de CONTINUA | — | 279.2 | | | 0.9044 | 282.4 | línea de base |
| E0r | control: E0 con otras 3 semillas (ruido) | E0 | 280.7 | +1.5 (+0.5%) | 6/8 | 0.9052 | 281.5 | control (ruido) |
| E1 | + 12 variables de dominio | E0 | 278.5 | -0.8 (-0.3%) | 5/8 | 0.9058 | 279.4 | ❌ descarta |
| E2 | + lag 1 y delta 1 | E0 | 293.1 | +13.8 (+5.0%) | 8/8 | 0.9086 | 294.2 | ✅ acepta |
| E3 | + lag 2 y delta 2 | E2 | 298.2 | +5.1 (+1.7%) | 8/8 | 0.9101 | 300.6 | ✅ acepta |
| E4 | + montos en percentil dentro del mes | E3 | 298.4 | +0.2 (+0.1%) | 4/8 | 0.9105 | 300.9 | ❌ descarta |
| E5 | objetivo ampliado: BAJA+1 o BAJA+2, con el mes intermedio (sólo BAJA+1) | E3 | 300.7 | +2.5 (+0.8%) | 5/8 | 0.9116 | 302.8 | ❌ descarta |
| E6 | + ensamble de rangos: base + baja12 + baja1 | E3 | 303.3 | +5.1 (+1.7%) | 7/8 | 0.9117 | 306.2 | ✅ acepta |
| E7 | + modelo de 'cuándo' (BAJA+2 vs BAJA+1 entre bajas): P(baja12) x P(BAJA+2 | baja) | E3 | 300.1 | +1.9 (+0.7%) | 5/8 | 0.9116 | 303.2 | ❌ descarta |
| Q1 | calidad (ablación): datos SIN anular variables rotas ni apagadas. Si gana, la limpieza no sirve | E6 | (faltan folds: 0/8) | | | | | |
| D1 | drift: se descartan variables con PSI > 0,25 entre entrenamiento y mes a predecir | E6 | 301.2 | -2.1 (-0.7%) | 3/8 | 0.9107 | 302.6 | ❌ descarta |
| C1 | consistencia: + banderas de inconsistencia (tarjeta sin tarjeta, saldo > 2x límite, caja sin saldo...) | E6 | 302.4 | -0.9 (-0.3%) | 1/8 | 0.9116 | 302.9 | ❌ descarta |
| C2 | consistencia: se sacan del entrenamiento las bajas falsas (clientes que vuelven, vistos hasta T) | E6 | 302.9 | -0.4 (-0.1%) | 3/8 | 0.9117 | 304.3 | ❌ descarta |
| M1 | montos en pesos constantes de 202108 (IPC) antes de lags y deltas | E6 | 302.5 | -0.8 (-0.3%) | 4/8 | 0.9116 | 304.6 | ❌ descarta |
| M2 | montos en dólares CCL antes de lags y deltas | E6 | (faltan folds: 0/8) | | | | | |
| S1 | + puntaje fuera de muestra del cliente en m-1 y m-2 (y su diferencia) | E6 | 305.3 | +2.0 (+0.7%) | 6/8 | 0.9122 | 307.2 | ❌ descarta |
| K1 | canaritos: se quedan las variables con importancia > percentil 90 de 50 columnas de ruido | E6 | 292.9 | -10.4 (-3.4%) | 0/8 | 0.9084 | 295.6 | ❌ descarta |
| K2 | canaritos más suaves: importancia > mediana de los canaritos | E6 | 295.7 | -7.6 (-2.5%) | 1/8 | 0.9093 | 298.0 | ❌ descarta |
| SEM6 | semillerío: 6 semillas (E6 + otras 3) promediando puntajes | E6 | 303.4 | +0.1 (+0.0%) | 6/8 | 0.9117 | 304.8 | ❌ descarta |
| V1a | selección: 150 columnas más importantes (gain, sólo meses de entrenamiento, 2 semillas) | E6 | 298.1 | -5.2 (-1.7%) | 1/8 | 0.9101 | 299.1 | ❌ descarta |
| V1b | selección: 300 columnas más importantes | E6 | 302.4 | -0.9 (-0.3%) | 2/8 | 0.9114 | 303.5 | ❌ descarta |
| V1c | selección: 450 columnas más importantes | E6 | 302.0 | -1.3 (-0.4%) | 1/8 | 0.9115 | 301.8 | ❌ descarta |
| V2 | lags y deltas sólo para las 50 variables más importantes | E6 | 302.5 | -0.8 (-0.3%) | 2/8 | 0.9114 | 303.7 | ❌ descarta |
| V3 | sin 13 variables redundantes (|Spearman| >= 0,9 con otra) | E6 | 302.9 | -0.4 (-0.1%) | 4/8 | 0.9118 | 304.7 | ❌ descarta |
| V4 | sin 52 variables sin señal univariada (|AUC - 0,5| < 0,02) | E6 | 300.4 | -2.9 (-1.0%) | 0/8 | 0.9106 | 300.4 | ❌ descarta |
| R1 | especialista de margen: reordena los puestos 5.000-20.000 de E6 (entrenado sólo con la banda) | E6 | 295.4 | -7.9 (-2.6%) | 2/8 | 0.9113 | 298.0 | ❌ descarta |
| R1b | como R1, pero la banda se ordena por promedio de rangos E6 + especialista | E6 | 305.3 | +2.0 (+0.7%) | 5/8 | 0.9119 | 305.8 | ❌ descarta |
| R2 | como R1 + forma de la serie de 6 meses de 30 variables clave | E6 | 299.9 | -3.3 (-1.1%) | 4/8 | 0.9115 | 301.0 | ❌ descarta |
| R2b | como R2, promedio de rangos E6 + especialista | E6 | 307.7 | +4.5 (+1.5%) | 7/8 | 0.9120 | 308.7 | ✅ acepta |
| H1 | + forma de la serie de 6 meses (media, desvío, pendiente, último-máx, meses en cero) de 30 variables clave | E6 | 305.6 | +2.3 (+0.8%) | 5/8 | 0.9124 | 307.2 | ❌ descarta |
| E6_50 | E6 con 50 semillas (control: debería empatar con E6) | E6 | 303.0 | -0.3 (-0.1%) | 3/8 | 0.9117 | 304.1 | ❌ descarta |
| E5_50 | objetivo ampliado sólo (miembro baja12 de E6_50) | E6_50 | 301.6 | -1.4 (-0.5%) | 2/8 | 0.9118 | 302.4 | ❌ descarta |
| H1_50 | + forma de la serie de 6 meses, 50 semillas | E6_50 | 305.8 | +2.8 (+0.9%) | 7/8 | 0.9126 | 308.3 | ❌ descarta |
| S1_50 | + puntaje del mes anterior, 50 semillas | E6_50 | 305.5 | +2.5 (+0.8%) | 8/8 | 0.9124 | 307.0 | ❌ descarta |
| R1_50b | especialista de margen sin historia (promedio de rangos), 50 semillas | E6_50 | 305.2 | +2.3 (+0.7%) | 6/8 | 0.9120 | 307.9 | ❌ descarta |
| R2_50b | especialista de margen con 6 meses de historia (promedio de rangos), 50 semillas | E6_50 | 307.2 | +4.2 (+1.4%) | 7/8 | 0.9121 | 308.3 | ✅ acepta |
| R2H_50b | H1 + especialista de margen con historia (promedio de rangos), 50 semillas | H1_50 | 307.2 | +1.4 (+0.5%) | 6/8 | 0.9128 | 309.8 | ❌ descarta |
| R2S_50b | S1 (puntaje del mes anterior) + especialista de margen con historia, 50 semillas; se compara contra R2b | R2_50b | 308.6 | +1.4 (+0.5%) | 8/8 | 0.9126 | 310.9 | ❌ descarta |

## Detalle por fold (meseta, M)

| paso | 202010 | 202011 | 202012 | 202101 | 202102 | 202103 | 202104 | 202105 |
|---|---|---|---|---|---|---|---|---|
| E0 | 64.6 | 182.7 | 173.5 | 350.8 | 374.0 | 330.1 | 508.2 | 250.0 |
| E0r | 69.2 | 188.3 | 173.8 | 346.6 | 375.0 | 335.3 | 505.8 | 251.6 |
| E1 | 65.6 | 186.1 | 168.4 | 346.1 | 374.0 | 331.6 | 504.6 | 251.4 |
| E2 | 73.2 | 197.7 | 184.6 | 360.6 | 388.4 | 355.5 | 520.2 | 264.4 |
| E3 | 78.1 | 202.9 | 190.7 | 363.9 | 391.7 | 362.2 | 525.7 | 270.3 |
| E4 | 75.5 | 205.5 | 190.5 | 367.0 | 390.6 | 363.4 | 526.5 | 268.6 |
| E5 | 72.2 | 203.1 | 188.3 | 356.8 | 400.7 | 365.7 | 540.5 | 278.6 |
| E6 | 83.3 | 204.0 | 191.5 | 361.7 | 401.0 | 366.5 | 540.9 | 277.5 |
| E7 | 74.1 | 206.0 | 190.0 | 360.3 | 397.1 | 364.5 | 532.8 | 276.3 |
| D1 | 80.3 | 203.5 | 177.1 | 361.5 | 402.0 | 364.2 | 541.8 | 279.0 |
| C1 | 82.7 | 203.8 | 190.7 | 361.4 | 397.6 | 364.2 | 541.2 | 277.4 |
| C2 | 82.6 | 203.4 | 192.1 | 361.8 | 400.1 | 364.9 | 541.9 | 276.0 |
| M1 | 83.6 | 201.8 | 194.6 | 362.0 | 396.8 | 364.3 | 538.8 | 278.0 |
| S1 | 85.9 | 204.7 | 190.6 | 368.4 | 403.7 | 370.6 | 540.9 | 277.4 |
| K1 | 74.4 | 192.4 | 176.5 | 350.4 | 378.2 | 363.9 | 532.1 | 275.6 |
| K2 | 78.0 | 196.8 | 181.7 | 351.8 | 382.0 | 363.0 | 534.1 | 277.9 |
| SEM6 | 83.1 | 204.0 | 191.7 | 362.3 | 400.1 | 367.3 | 540.9 | 277.6 |
| V1a | 76.7 | 201.8 | 184.8 | 352.8 | 389.9 | 369.4 | 533.6 | 275.7 |
| V1b | 81.3 | 202.7 | 191.2 | 361.2 | 399.3 | 366.6 | 541.6 | 275.1 |
| V1c | 80.9 | 202.2 | 188.9 | 362.4 | 400.2 | 364.8 | 540.4 | 276.4 |
| V2 | 82.0 | 203.5 | 188.6 | 361.9 | 398.7 | 367.4 | 540.7 | 277.3 |
| V3 | 84.9 | 201.7 | 189.4 | 361.5 | 401.0 | 365.9 | 541.2 | 277.5 |
| V4 | 78.9 | 202.4 | 189.3 | 359.8 | 395.7 | 362.5 | 537.1 | 277.3 |
| R1 | 69.0 | 202.7 | 182.6 | 339.2 | 381.3 | 364.1 | 545.5 | 278.4 |
| R1b | 85.0 | 208.4 | 190.6 | 360.4 | 400.6 | 371.9 | 544.3 | 281.3 |
| R2 | 73.1 | 212.0 | 189.7 | 348.1 | 382.5 | 370.7 | 545.8 | 277.6 |
| R2b | 86.6 | 215.4 | 194.6 | 365.6 | 398.0 | 375.7 | 544.8 | 281.2 |
| H1 | 81.8 | 209.3 | 190.2 | 365.2 | 400.0 | 372.2 | 545.4 | 280.5 |
| E6_50 | 84.7 | 203.1 | 190.1 | 361.5 | 400.5 | 366.5 | 539.6 | 277.9 |
| E5_50 | 79.3 | 200.5 | 188.5 | 358.3 | 400.1 | 366.7 | 541.5 | 277.7 |
| H1_50 | 83.9 | 207.7 | 192.0 | 366.8 | 400.9 | 370.7 | 543.2 | 281.4 |
| S1_50 | 88.7 | 204.1 | 190.2 | 367.6 | 403.7 | 370.1 | 540.9 | 278.6 |
| R1_50b | 86.5 | 207.5 | 189.2 | 361.8 | 398.8 | 374.6 | 542.3 | 281.2 |
| R2_50b | 89.0 | 209.9 | 193.4 | 365.4 | 398.6 | 376.5 | 543.5 | 281.3 |
| R2H_50b | 85.2 | 211.5 | 197.1 | 362.7 | 396.2 | 376.9 | 545.4 | 283.0 |
| R2S_50b | 91.8 | 211.0 | 193.9 | 367.5 | 400.6 | 377.0 | 544.5 | 282.7 |

## Test pareado contra el padre (8 folds)

p_t = t pareado; p_perm = permutación exacta de signos (2^8 combinaciones), ambas a dos colas. `ruido semillas` = error estándar de la media de semillas, promedio de las folds (si hay *.seeds.json).

| paso | padre | Δ media | p_t | p_perm | ruido semillas (M) |
|---|---|---|---|---|---|
| E0r | E0 | +1.45 | 0.286 | 0.281 | |
| E1 | E0 | -0.76 | 0.529 | 0.531 | |
| E2 | E0 | +13.83 | 0.000 | 0.008 | |
| E3 | E2 | +5.12 | 0.000 | 0.008 | |
| E4 | E3 | +0.25 | 0.742 | 0.742 | |
| E5 | E3 | +2.53 | 0.384 | 0.391 | |
| E6 | E3 | +5.09 | 0.034 | 0.039 | |
| E7 | E3 | +1.94 | 0.240 | 0.227 | |
| D1 | E6 | -2.11 | 0.291 | 0.312 | |
| C1 | E6 | -0.91 | 0.083 | 0.047 | |
| C2 | E6 | -0.43 | 0.233 | 0.250 | |
| M1 | E6 | -0.79 | 0.358 | 0.328 | |
| S1 | E6 | +2.00 | 0.061 | 0.078 | |
| K1 | E6 | -10.36 | 0.003 | 0.008 | |
| K2 | E6 | -7.62 | 0.007 | 0.016 | |
| SEM6 | E6 | +0.11 | 0.587 | 0.562 | |
| V1a | E6 | -5.20 | 0.014 | 0.031 | |
| V1b | E6 | -0.92 | 0.049 | 0.070 | |
| V1c | E6 | -1.27 | 0.013 | 0.023 | |
| V2 | E6 | -0.76 | 0.144 | 0.156 | |
| V3 | E6 | -0.38 | 0.432 | 0.344 | |
| V4 | E6 | -2.91 | 0.002 | 0.008 | |
| R1 | E6 | -7.93 | 0.060 | 0.078 | |
| R1b | E6 | +2.01 | 0.068 | 0.086 | |
| R2 | E6 | -3.34 | 0.359 | 0.359 | |
| R2b | E6 | +4.46 | 0.022 | 0.016 | |
| H1 | E6 | +2.29 | 0.071 | 0.078 | |
| E6_50 | E6 | -0.30 | 0.403 | 0.391 | 0.30 |
| E5_50 | E6_50 | -1.42 | 0.122 | 0.109 | 0.30 |
| H1_50 | E6_50 | +2.85 | 0.007 | 0.023 | 0.32 |
| S1_50 | E6_50 | +2.50 | 0.011 | 0.008 | 0.32 |
| R1_50b | E6_50 | +2.25 | 0.083 | 0.070 | |
| R2_50b | E6_50 | +4.22 | 0.010 | 0.016 | |
| R2H_50b | H1_50 | +1.40 | 0.353 | 0.344 | |
| R2S_50b | R2_50b | +1.43 | 0.002 | 0.008 | |