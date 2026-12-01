# Ciclos estacionales de 2, 3, 4 y 6 meses

Fase = meses del calendario con el mismo resto: p=2 (ene/mar/may/jul/sep/nov vs resto), p=3 (trimestres), p=4 (cuatrimestres), p=6 (semestres). `R²` = parte de la variación (sin tendencia) explicada por la fase. Exploratorio: pocos años y autocorrelación → p-valores optimistas.

## A. Series agregadas

### tasa de salidas (clientes que se van en el mes)

| ventana | p | n | R² | p-valor | fase alta | fase baja | amplitud |
|---|---|---|---|---|---|---|---|
| todo | 2 | 31 | 0.04 | 0.289 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 6.2% |
| todo | 3 | 31 | 0.01 | 0.830 | mar/jun/sep/dic | ene/abr/jul/oct | 4.2% |
| todo | 4 | 31 | 0.06 | 0.642 | ene/may/sep | feb/jun/oct | 10.4% |
| todo | 6 | 31 | 0.17 | 0.430 | ene/jul | abr/oct | 21.3% |
| sin_pandemia | 2 | 24 | 0.08 | 0.174 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 6.0% |
| sin_pandemia | 3 | 24 | 0.00 | 0.975 | ene/abr/jul/oct | mar/jun/sep/dic | 1.3% |
| sin_pandemia | 4 | 24 | 0.34 | 0.039 | ene/may/sep | feb/jun/oct | 16.8% |
| sin_pandemia | 6 | 24 | 0.08 | 0.889 | may/nov | jun/dic | 6.9% |
| pre (<=202002) | 2 | 13 | 0.47 | 0.010 ** | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 14.1% |
| pre (<=202002) | 3 | 13 | 0.05 | 0.757 | ene/abr/jul/oct | mar/jun/sep/dic | 5.8% |
| pre (<=202002) | 4 | 13 | 0.88 | 0.000 ** | ene/may/sep | feb/jun/oct | 26.6% |
| pre (<=202002) | 6 | 13 | 0.54 | 0.272 | ene/jul | jun/dic | 20.2% |
| post (>=202010) | 2 | 11 | 0.03 | 0.621 | feb/abr/jun/ago/oct/dic | ene/mar/may/jul/sep/nov | 3.6% |
| post (>=202010) | 3 | 11 | 0.03 | 0.898 | feb/may/ago/nov | ene/abr/jul/oct | 3.7% |
| post (>=202010) | 4 | 11 | 0.10 | 0.854 | abr/ago/dic | mar/jul/nov | 8.7% |

Autocorrelación (sin tendencia): lag 2: -0.01, lag 3: -0.56, lag 4: -0.17, lag 6: +0.26, lag 12: -0.25 (cota 95 % ≈ ±0.35)

### tasa de altas

| ventana | p | n | R² | p-valor | fase alta | fase baja | amplitud |
|---|---|---|---|---|---|---|---|
| todo | 2 | 31 | 0.00 | 0.970 | feb/abr/jun/ago/oct/dic | ene/mar/may/jul/sep/nov | 0.4% |
| todo | 3 | 31 | 0.02 | 0.782 | mar/jun/sep/dic | ene/abr/jul/oct | 7.7% |
| todo | 4 | 31 | 0.17 | 0.154 | feb/jun/oct | abr/ago/dic | 28.9% |
| todo | 6 | 31 | 0.21 | 0.291 | feb/ago | abr/oct | 32.0% |
| sin_pandemia | 2 | 24 | 0.00 | 0.955 | feb/abr/jun/ago/oct/dic | ene/mar/may/jul/sep/nov | 0.4% |
| sin_pandemia | 3 | 24 | 0.01 | 0.863 | feb/may/ago/nov | mar/jun/sep/dic | 4.7% |
| sin_pandemia | 4 | 24 | 0.11 | 0.480 | feb/jun/oct | abr/ago/dic | 16.5% |
| sin_pandemia | 6 | 24 | 0.04 | 0.974 | feb/ago | jun/dic | 11.4% |
| pre (<=202002) | 2 | 13 | 0.02 | 0.661 | feb/abr/jun/ago/oct/dic | ene/mar/may/jul/sep/nov | 4.9% |
| pre (<=202002) | 3 | 13 | 0.06 | 0.736 | feb/may/ago/nov | mar/jun/sep/dic | 10.0% |
| pre (<=202002) | 4 | 13 | 0.22 | 0.507 | feb/jun/oct | abr/ago/dic | 20.0% |
| pre (<=202002) | 6 | 13 | 0.55 | 0.252 | ene/jul | may/nov | 33.1% |
| post (>=202010) | 2 | 11 | 0.02 | 0.692 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 4.9% |
| post (>=202010) | 3 | 11 | 0.05 | 0.812 | mar/jun/sep/dic | ene/abr/jul/oct | 9.5% |
| post (>=202010) | 4 | 11 | 0.20 | 0.640 | mar/jul/nov | ene/may/sep | 19.1% |

Autocorrelación (sin tendencia): lag 2: -0.46, lag 3: -0.55, lag 4: -0.07, lag 6: +0.07, lag 12: +0.11 (cota 95 % ≈ ±0.35)

### tasa de BAJA+2 (mes de la etiqueta)

| ventana | p | n | R² | p-valor | fase alta | fase baja | amplitud |
|---|---|---|---|---|---|---|---|
| todo | 2 | 30 | 0.03 | 0.345 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 5.7% |
| todo | 3 | 30 | 0.02 | 0.764 | ene/abr/jul/oct | feb/may/ago/nov | 5.0% |
| todo | 4 | 30 | 0.05 | 0.718 | mar/jul/nov | abr/ago/dic | 9.5% |
| todo | 6 | 30 | 0.18 | 0.402 | may/nov | feb/ago | 21.0% |
| sin_pandemia | 2 | 23 | 0.08 | 0.202 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 9.9% |
| sin_pandemia | 3 | 23 | 0.01 | 0.876 | mar/jun/sep/dic | feb/may/ago/nov | 5.0% |
| sin_pandemia | 4 | 23 | 0.18 | 0.282 | mar/jul/nov | feb/jun/oct | 20.1% |
| sin_pandemia | 6 | 23 | 0.13 | 0.761 | may/nov | feb/ago | 19.3% |
| pre (<=202002) | 2 | 14 | 0.22 | 0.087 | ene/mar/may/jul/sep/nov | feb/abr/jun/ago/oct/dic | 19.4% |
| pre (<=202002) | 3 | 14 | 0.04 | 0.794 | mar/jun/sep/dic | feb/may/ago/nov | 10.4% |
| pre (<=202002) | 4 | 14 | 0.38 | 0.169 | mar/jul/nov | feb/jun/oct | 34.9% |
| pre (<=202002) | 6 | 14 | 0.44 | 0.366 | may/nov | feb/ago | 43.1% |
| post (>=202010) | 2 | 9 | 0.03 | 0.634 | feb/abr/jun/ago/oct/dic | ene/mar/may/jul/sep/nov | 4.7% |
| post (>=202010) | 3 | 9 | 0.01 | 0.956 | feb/may/ago/nov | ene/abr/jul/oct | 3.3% |
| post (>=202010) | 4 | 9 | 0.08 | 0.934 | feb/jun/oct | ene/may/sep | 8.8% |

Autocorrelación (sin tendencia): lag 2: +0.00, lag 3: -0.55, lag 4: -0.19, lag 6: +0.25, lag 12: -0.22 (cota 95 % ≈ ±0.36)

`**` = p < 0,0125 (Bonferroni sobre los 4 períodos). Ojo: un ciclo de 3 meses también aparece como ciclo de 6 (y uno de 2, como 4 y 6) porque los períodos son múltiplos; el período verdadero suele ser el más chico con R² parecido.

## B. Variables con ciclo (excluye 202003–202009 y meses rotos)

Pruebas: 1,080. Con q < 0,05 y R² > 0,4: **3**.

### Período 2 (0 variable-estadístico)


### Período 3 (1 variable-estadístico)

- mpayroll (mean): R² 0.56, q 0.041, alta en mar/jun/sep/dic

### Período 4 (0 variable-estadístico)


### Período 6 (2 variable-estadístico)

- mpayroll (mean): R² 0.85, q 0.000, alta en jun/dic
- cpayroll_trx (mean): R² 0.85, q 0.000, alta en jun/dic

## C. Ciclos según la antigüedad del cliente (meses mod p)

Tasa de BAJA+2 por (antigüedad mod p). `razón` = tasa más alta / más baja. Ventanas: etiquetas hasta 201912 (pre), desde 202010 (post).

| ventana | p | clientes-mes | tasa media | razón máx/mín | fase alta | p-valor χ² |
|---|---|---|---|---|---|---|
| todo | 2 | 4,378,500 | 0.456% | 1.02 | 0 | 0.11 |
| todo | 3 | 4,378,500 | 0.456% | 1.02 | 1 | 0.36 |
| todo | 4 | 4,378,500 | 0.456% | 1.04 | 2 | 0.22 |
| todo | 6 | 4,378,500 | 0.456% | 1.05 | 4 | 0.39 |
| todo | 12 | 4,378,500 | 0.456% | 1.11 | 10 | 0.035 |
| pre | 2 | 1,563,565 | 0.501% | 1.06 | 0 | 0.016 |
| pre | 3 | 1,563,565 | 0.501% | 1.05 | 1 | 0.16 |
| pre | 4 | 1,563,565 | 0.501% | 1.07 | 2 | 0.11 |
| pre | 6 | 1,563,565 | 0.501% | 1.14 | 4 | 0.02 |
| pre | 12 | 1,563,565 | 0.501% | 1.17 | 10 | 0.16 |
| post | 2 | 1,457,174 | 0.535% | 1.01 | 0 | 0.72 |
| post | 3 | 1,457,174 | 0.535% | 1.03 | 1 | 0.59 |
| post | 4 | 1,457,174 | 0.535% | 1.05 | 2 | 0.3 |
| post | 6 | 1,457,174 | 0.535% | 1.04 | 4 | 0.93 |
| post | 12 | 1,457,174 | 0.535% | 1.16 | 10 | 0.26 |

Tasa de BAJA+2 por antigüedad (meses), con al menos 3.000 clientes-mes:

1: 0.41%, 2: 0.40%, 3: 0.46%, 4: 0.43%, 5: 0.50%, 6: 0.61%, 7: 0.61%, 8: 0.71%, 9: 0.61%, 10: 0.80%, 11: 0.89%, 12: 0.84%, 13: 0.90%, 14: 0.71%, 15: 0.88%, 16: 0.74%, 17: 1.01%, 18: 1.02%, 19: 0.94%, 20: 0.90%, 21: 0.98%, 22: 1.01%, 23: 0.92%, 24: 0.98%, 25: 0.94%, 26: 0.81%, 27: 0.90%, 28: 0.83%, 29: 0.80%, 30: 0.76%, 31: 0.73%, 32: 0.77%, 33: 0.70%, 34: 0.90%, 35: 0.83%, 36: 0.89%, 37: 1.06%, 38: 0.85%, 39: 0.77%, 40: 0.84%, 41: 0.81%, 42: 0.67%, 43: 0.70%, 44: 0.65%, 45: 0.74%, 46: 0.75%, 47: 0.72%, 48: 0.84%, 49: 0.66%, 50: 0.70%, 51: 0.64%, 52: 0.68%, 53: 0.66%, 54: 0.59%, 55: 0.58%, 56: 0.70%, 57: 0.51%, 58: 0.68%, 59: 0.54%, 60: 0.55%, 61: 0.62%, 62: 0.59%, 63: 0.54%, 64: 0.55%, 65: 0.58%, 66: 0.62%, 67: 0.48%, 68: 0.68%, 69: 0.56%, 70: 0.53%, 71: 0.50%, 72: 0.58%
