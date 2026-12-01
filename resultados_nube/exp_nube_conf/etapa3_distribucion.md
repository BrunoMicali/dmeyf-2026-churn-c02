# Distribución de ganancias por semilla (30 semillas)

## 2019 (201907-201910): total de 4 folds por semilla (meseta, M$)

| modelo | media | desvío | p10 | p50 | p90 | mín | máx | semillerío | Δ vs REF (IC 90 %) | P(semilla > REF) |
|---|---|---|---|---|---|---|---|---|---|---|
| REF | 1041.2 | 6.1 | 1034.8 | 1041.3 | 1047.8 | 1027.7 | 1055.8 | 1054.3 | — | — |
| OPT1 | 1045.3 | 5.9 | 1039.4 | 1044.8 | 1053.4 | 1035.1 | 1059.6 | 1052.2 | +4.1 (+2.3 a +5.9) | 80% |
| OPT2 | 1043.8 | 5.1 | 1038.9 | 1043.7 | 1052.8 | 1034.5 | 1055.0 | 1050.6 | +2.6 (+0.7 a +4.5) | 67% |
| OPT3 | 1045.3 | 5.7 | 1040.1 | 1045.7 | 1051.1 | 1034.4 | 1060.9 | 1051.8 | +4.1 (+1.8 a +6.4) | 70% |

## Por fold: media ± desvío entre semillas (meseta, M$)

| fold | REF | OPT1 | OPT2 | OPT3 |
|---|---|---|---|---|
| 201907 | 294.7 ± 3.2 | 295.2 ± 2.6 | 294.2 ± 2.5 | 294.1 ± 2.5 |
| 201908 | 207.9 ± 3.0 | 208.1 ± 3.0 | 207.8 ± 2.5 | 208.6 ± 2.6 |
| 201909 | 254.7 ± 3.4 | 256.4 ± 2.7 | 255.5 ± 2.3 | 257.3 ± 2.7 |
| 201910 | 283.9 ± 3.1 | 285.7 ± 2.5 | 286.2 ± 2.6 | 285.2 ± 2.8 |

Semillerío = ganancia del modelo que promedia todas las semillas (lo que se entrega); suele superar a la media de
las semillas individuales. El desvío entre semillas mide la estabilidad de un modelo de una sola semilla.
