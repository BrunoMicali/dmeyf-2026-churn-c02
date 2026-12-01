# ¿Dónde falla el modelo? (campeon)

Meses con resultado conocido: 201907–202004 (10 meses). Enviado = posición ≤ K usado ese mes.

## 1. Composición de los envíos y de las BAJA+2

| foto_mes | acierto | tarde | falsa_alarma | perdida | cobertura_b2 | precision |
|---|---|---|---|---|---|---|
| 201,907 | 412 | 437 | 5,477 | 244 | 0.63 | 0.07 |
| 201,908 | 313 | 484 | 5,065 | 230 | 0.58 | 0.05 |
| 201,909 | 394 | 419 | 6,705 | 221 | 0.64 | 0.05 |
| 201,910 | 411 | 467 | 6,318 | 221 | 0.65 | 0.06 |
| 201,911 | 467 | 457 | 4,522 | 324 | 0.59 | 0.09 |
| 201,912 | 398 | 598 | 5,264 | 203 | 0.66 | 0.06 |
| 202,001 | 366 | 493 | 6,113 | 155 | 0.70 | 0.05 |
| 202,002 | 159 | 439 | 7,392 | 54 | 0.75 | 0.02 |
| 202,003 | 273 | 175 | 5,807 | 125 | 0.69 | 0.04 |
| 202,004 | 312 | 289 | 5,427 | 212 | 0.59 | 0.05 |

Sin 202002: de cada 1.000 envíos, 58 son BAJA+2, 66 BAJA+1 y 876 CONTINUA. Se captura el 63% de las BAJA+2.

## 2. Cuánto cuesta cada error (sin el mes de cuarentena, acumulado)

- Falsas alarmas: 50,698 envíos × 27.500 = **1,394 M** de costo.
- Envíos tarde (BAJA+1): 3,819 × 27.500 = **105 M**.
- Bajas perdidas: 1,935 × 1.072.500 = **2,075 M** de ganancia no capturada (no todas son alcanzables: capturarlas exige mandar muchos más envíos).

## 3. ¿Las falsas alarmas eran bajas tempranas?

Proporción que deja el banco entre M+3 y M+5 (meses con los 3 meses posteriores disponibles):

| grupo | se_va_en_3_a_5_meses | clientes |
|---|---|---|
| acierto | 0.00 | 2,761 |
| falsa_alarma | 0.13 | 39,464 |
| perdida | 0.00 | 1,598 |
| resto | 0.01 | 903,509 |
| tarde | 0.00 | 3,355 |

## 4. Bajas perdidas: ¿a qué distancia del corte quedaron?

| cerca_K_a_2K | media_2K_a_5K | lejos_mas_de_5K | total |
|---|---|---|---|
| 712 | 699 | 524 | 1,935 |

Las cercanas al corte se recuperan con un mejor orden en el margen; las lejanas son bajas 'silenciosas': el modelo no vio ninguna señal.

## 5. Perfil de cada grupo (medianas; sin el mes de cuarentena)

`perdida_cerca` = BAJA+2 no enviada a menos de 5K del corte; `perdida_lejos` = más allá.

| grupo | n | cliente_antiguedad | cliente_edad | cproductos | ctrx_quarter | delta_ctrx | mcuentas_saldo | mcaja_ahorro | cobra_sueldo | mpayroll | mtarjeta_visa_consumo | visa_mora | rango_modelo_baja1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| acierto | 3,346 | 68.00 | 44.00 | 6.00 | 13.00 | -3.00 | -3,773.80 | 0.00 | 0.03 | 0.00 | 0.00 | 0.29 | 0.99 |
| tarde | 3,819 | 72.00 | 44.00 | 6.00 | 12.00 | -3.00 | -2,549.10 | 0.00 | 0.04 | 0.00 | 0.00 | 0.18 | 1.00 |
| falsa_alarma | 50,698 | 71.00 | 45.00 | 6.00 | 13.00 | -1.00 | -260.80 | 3.40 | 0.03 | 0.00 | 0.00 | 0.07 | 0.97 |
| perdida_cerca | 1,411 | 86.00 | 46.00 | 7.00 | 35.00 | -1.00 | 132.60 | 1,148.30 | 0.10 | 0.00 | 1,688.60 | 0.09 | 0.90 |
| perdida_lejos | 524 | 105.00 | 44.00 | 7.00 | 101.50 | -1.00 | 20,870.70 | 14,409.70 | 0.49 | 0.00 | 13,188.80 | 0.01 | 0.59 |
| resto | 1,188,033 | 125.00 | 45.00 | 8.00 | 103.00 | 0.00 | 28,415.20 | 16,331.40 | 0.52 | 13,827.30 | 13,357.00 | 0.01 | 0.47 |

## 6. ¿En qué segmentos se concentran los errores?

### Por antiguedad

| antiguedad | aciertos | bajas2 | enviados | tarde | clientes | cobertura | precision | tasa_b2 |
|---|---|---|---|---|---|---|---|---|
| 1. < 1 año | 110 | 215 | 2,726 | 109 | 39,147 | 0.51 | 0.04 | 0.01 |
| 2. 1-3 años | 739 | 1,033 | 11,992 | 821 | 115,454 | 0.71 | 0.06 | 0.01 |
| 3. 3-10 años | 1,476 | 2,209 | 24,665 | 1,654 | 450,714 | 0.67 | 0.06 | 0.00 |
| 4. > 10 años | 1,021 | 1,824 | 18,480 | 1,235 | 642,516 | 0.56 | 0.06 | 0.00 |

### Por sueldo

| sueldo | aciertos | bajas2 | enviados | tarde | clientes | cobertura | precision | tasa_b2 |
|---|---|---|---|---|---|---|---|---|
| con sueldo | 94 | 489 | 1,518 | 155 | 616,132 | 0.19 | 0.06 | 0.00 |
| sin sueldo | 3,252 | 4,792 | 56,345 | 3,664 | 631,699 | 0.68 | 0.06 | 0.01 |

### Por actividad

| actividad | aciertos | bajas2 | enviados | tarde | clientes | cobertura | precision | tasa_b2 |
|---|---|---|---|---|---|---|---|---|
| 1. ≤ 10 trx | 1,479 | 1,658 | 24,695 | 1,804 | 49,556 | 0.89 | 0.06 | 0.03 |
| 2. 11-50 trx | 1,474 | 2,300 | 27,262 | 1,612 | 230,296 | 0.64 | 0.05 | 0.01 |
| 3. > 50 trx | 393 | 1,323 | 5,906 | 403 | 967,979 | 0.30 | 0.07 | 0.00 |
