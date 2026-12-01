# Calidad de variables mes a mes (datos crudos, 201901-202006)

Referencia de cada mes: mediana de los 3 meses anteriores. Umbrales en scripts/calidad_variables.py.

## Hallazgos (lectura de las alertas, 2026-11-16)

Roturas ("todo en cero"/constante) = las 76 de broken.json (201904, 201905, 201910, 202002, 202006); el detector las
encuentra todas. Además:

| variable | problema | meses | qué hacer |
|---|---|---|---|
| ctransferencias_recibidas, mtransferencias_recibidas | 100 % en cero hasta 201905: la variable **no existía** y viene como 0 (no NA) | 201901-201905 | poner NA antes de 201906 (si no, "0 transferencias" mezcla "no existe" con "no recibió") |
| cmobile_app_trx, tmobile_app | NA hasta 201906 (nace en 201907) | 201901-201906 | ok como NA; lags/deltas de 201907-201908 comparan contra NA |
| chomebanking_transacciones | cambio de escala: p99 55→254 (201903), cae a 22 (201905-06), mediana ×10 en 201911 | 201903-201912 | cortar lags/deltas que cruzan 201905 y 201911, o usar el ranking dentro del mes |
| Visa/Master_fultimo_cierre | ~70 % negativos (201904, 202006) y ~65 % en 0 (201907): cambia la fecha de referencia del cálculo | 201904, 201907, 202006 | la variante "cierres" (relativa a la moda del mes) lo absorbe en parte; no usar el valor crudo |
| Visa/Master_mfinanciacion_limite | p99 ×120 (575 mil → 70 millones): error de escala en la cola | 201904 | recortar a p99 del mes o NA en ese mes para el 1 % superior |
| mforex_sell (y cforex*) | valor 234,6 pasa a ser 13-23 % de los no nulos; p99 /45 | 201911 en adelante | cambio real (límite de compra de dólares): mantener, el modelo lo ve |
| cpagodeservicios, mpagodeservicios | ceros 81 % → 98 %: el servicio casi desaparece | 201906 en adelante | variable casi vacía desde 201906: baja importancia, no rota |
| Visa_mpagado | ceros 87 % → 71 % cada 3 meses (03, 06, 09, 12/2019, 05/2020) | trimestral | patrón de calendario de pagos, no error: los deltas mensuales lo confunden con cambio del cliente |
| montos en dólares (consumos, saldos, pagos) | p99 cae ~4 veces | 202004-202006 | cambio real (pandemia y restricciones), no error |
| Visa_msaldopesos / msaldototal | cola negativa (saldo a favor) crece ×10-80 | 2020 | cola real pero extrema: conviene ranking o recorte |
| mprestamos_prendarios / hipotecarios | p99 ×3,5-5 | 202006 | revisar: posible cambio de escala en 202006 |

## Alertas por mes y tipo

| mes | CERO | CONSTANTE | NULOS | RANGO | SIGNO | SOBRE_REP | UNIDADES | total |
|---|---|---|---|---|---|---|---|---|
| 201901 | 2 | 0 | 0 | 3 | 0 | 0 | 0 | 5 |
| 201902 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 |
| 201903 | 1 | 0 | 0 | 4 | 0 | 0 | 0 | 5 |
| 201904 | 2 | 2 | 0 | 4 | 2 | 0 | 0 | 10 |
| 201905 | 7 | 7 | 0 | 3 | 1 | 0 | 0 | 18 |
| 201906 | 5 | 0 | 0 | 6 | 0 | 1 | 0 | 12 |
| 201907 | 8 | 0 | 2 | 5 | 0 | 2 | 0 | 17 |
| 201908 | 2 | 0 | 2 | 5 | 0 | 1 | 0 | 10 |
| 201909 | 1 | 0 | 0 | 4 | 0 | 0 | 0 | 5 |
| 201910 | 8 | 14 | 0 | 0 | 2 | 0 | 0 | 24 |
| 201911 | 1 | 0 | 0 | 6 | 0 | 1 | 1 | 9 |
| 201912 | 1 | 0 | 0 | 5 | 0 | 1 | 0 | 7 |
| 202001 | 3 | 0 | 0 | 7 | 0 | 0 | 0 | 10 |
| 202002 | 0 | 6 | 0 | 4 | 0 | 0 | 0 | 10 |
| 202003 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 3 |
| 202004 | 1 | 0 | 0 | 10 | 0 | 2 | 0 | 13 |
| 202005 | 4 | 0 | 0 | 10 | 0 | 3 | 0 | 17 |
| 202006 | 29 | 47 | 0 | 10 | 5 | 0 | 0 | 91 |

## Variables con alertas en más meses

| variable | meses con alerta | alertas | tipos |
|---|---|---|---|
| mrentabilidad_annual | 8 | 11 | CERO, CONSTANTE, RANGO |
| Visa_msaldototal | 8 | 8 | RANGO |
| Visa_msaldopesos | 8 | 8 | RANGO |
| mcomisiones | 7 | 11 | CERO, CONSTANTE, RANGO |
| mcomisiones_otras | 7 | 11 | CERO, CONSTANTE, RANGO |
| chomebanking_transacciones | 7 | 11 | CERO, CONSTANTE, RANGO, UNIDADES |
| Visa_mconsumototal | 7 | 7 | RANGO |
| Visa_mconsumospesos | 7 | 7 | RANGO |
| mforex_sell | 6 | 9 | CERO, RANGO, SOBRE_REP |
| mrentabilidad | 5 | 10 | CERO, CONSTANTE, RANGO, SIGNO |
| mpasivos_margen | 5 | 8 | CERO, CONSTANTE, RANGO |
| mcajeros_propios_descuentos | 5 | 5 | CONSTANTE, RANGO |
| cforex_sell | 4 | 5 | CERO, SOBRE_REP |
| mtarjeta_master_descuentos | 4 | 4 | CONSTANTE, RANGO |
| Visa_mpagado | 4 | 4 | CERO |
| ccajeros_propios_descuentos | 4 | 4 | CONSTANTE, SOBRE_REP |
| mactivos_margen | 3 | 9 | CERO, CONSTANTE, SIGNO |
| tmobile_app | 3 | 8 | CERO, CONSTANTE, NULOS, SOBRE_REP |
| ccomisiones_otras | 3 | 6 | CERO, CONSTANTE |
| cmobile_app_trx | 3 | 6 | CERO, CONSTANTE, NULOS |
| mpagodeservicios | 3 | 5 | CERO, RANGO |
| Master_fultimo_cierre | 3 | 5 | CERO, RANGO, SIGNO |
| Visa_fultimo_cierre | 3 | 5 | CERO, RANGO, SIGNO |
| cforex | 3 | 4 | CERO, SOBRE_REP |
| ctarjeta_visa_descuentos | 3 | 3 | CONSTANTE |
| ctarjeta_master_descuentos | 3 | 3 | CONSTANTE |
| mtarjeta_visa_descuentos | 3 | 3 | CONSTANTE |
| mforex_buy | 3 | 3 | RANGO |
| ctransferencias_recibidas | 2 | 4 | CERO, SOBRE_REP |
| cpagodeservicios | 2 | 3 | CERO, RANGO |
| Master_msaldodolares | 2 | 2 | RANGO |
| Visa_mfinanciacion_limite | 2 | 2 | RANGO |
| Master_mpagosdolares | 2 | 2 | RANGO |
| Visa_mpagosdolares | 2 | 2 | RANGO |
| mcomisiones_mantenimiento | 2 | 2 | CERO, RANGO |
| mtransferencias_recibidas | 2 | 2 | CERO |
| Master_mconsumosdolares | 2 | 2 | RANGO |
| ccajas_transacciones | 2 | 2 | CERO, CONSTANTE |
| mcuentas_saldo | 1 | 3 | CERO, CONSTANTE, SIGNO |
| thomebanking | 1 | 2 | CERO, CONSTANTE |

## UNIDADES (1)

| mes | variable | detalle |
|---|---|---|
| 201911 | chomebanking_transacciones | mediana ≠0 4.5 → 40 (x10) |

## SOBRE_REP (12)

| mes | variable | detalle |
|---|---|---|
| 201902 | ccajeros_propios_descuentos | valor 1: 2.8% → 10.2% de los no nulos |
| 201906 | ctransferencias_recibidas | valor 1: 0.1% → 21.9% de los no nulos |
| 201907 | ctransferencias_recibidas | valor 1: 0.1% → 23.7% de los no nulos |
| 201907 | tmobile_app | valor 1: 0.0% → 52.8% de los no nulos |
| 201908 | tmobile_app | valor 1: 0.0% → 53.6% de los no nulos |
| 201911 | mforex_sell | valor 234.6: 1.1% → 13.0% de los no nulos |
| 201912 | mforex_sell | valor 234.6: 3.4% → 21.8% de los no nulos |
| 202004 | cforex_sell | valor 1: 4.5% → 13.7% de los no nulos |
| 202004 | mforex_sell | valor 234.6: 3.6% → 12.9% de los no nulos |
| 202005 | cforex | valor 1: 5.2% → 24.2% de los no nulos |
| 202005 | cforex_sell | valor 1: 4.5% → 24.1% de los no nulos |
| 202005 | mforex_sell | valor 234.6: 3.6% → 23.5% de los no nulos |

## NULOS (4)

| mes | variable | detalle |
|---|---|---|
| 201907 | cmobile_app_trx | 100% → 0% |
| 201907 | tmobile_app | 100% → 0% |
| 201908 | cmobile_app_trx | 100% → 0% |
| 201908 | tmobile_app | 100% → 0% |

## SIGNO (10)

| mes | variable | detalle |
|---|---|---|
| 201904 | Master_fultimo_cierre | negativos 0% → 72% |
| 201904 | Visa_fultimo_cierre | negativos 0% → 68% |
| 201905 | mactivos_margen | negativos 61% → 0% |
| 201910 | mactivos_margen | negativos 71% → 0% |
| 201910 | mrentabilidad | negativos 11% → 0% |
| 202006 | Master_fultimo_cierre | negativos 0% → 76% |
| 202006 | Visa_fultimo_cierre | negativos 0% → 71% |
| 202006 | mactivos_margen | negativos 67% → 0% |
| 202006 | mcuentas_saldo | negativos 18% → 0% |
| 202006 | mrentabilidad | negativos 19% → 0% |

## RANGO (89)

| mes | variable | detalle |
|---|---|---|
| 201901 | Visa_mconsumospesos | p1 -22.82 → -1.7 (x0.074) |
| 201901 | Visa_mconsumototal | p1 -22.82 → -1.7 (x0.074) |
| 201901 | mrentabilidad_annual | p1 10.96 → 38.41 (x3.5) |
| 201903 | Visa_mconsumospesos | p1 -6.81 → -32.78 (x4.8) |
| 201903 | Visa_mconsumototal | p1 -6.81 → -32.78 (x4.8) |
| 201903 | chomebanking_transacciones | p99 55 → 254 (x4.6) |
| 201903 | mrentabilidad_annual | p1 0.02 → 10.72 (x5.4e+02) |
| 201904 | Master_fultimo_cierre | p1 cambia de signo: 1 → -1 |
| 201904 | Master_mfinanciacion_limite | p99 5.738e+05 → 7.1e+07 (x1.2e+02) |
| 201904 | Visa_fultimo_cierre | p1 cambia de signo: 1 → -1 |
| 201904 | Visa_mfinanciacion_limite | p99 5.738e+05 → 6.959e+07 (x1.2e+02) |
| 201905 | Visa_mconsumospesos | p1 -22.82 → -6.81 (x0.3) |
| 201905 | Visa_mconsumototal | p1 -22.82 → -6.81 (x0.3) |
| 201905 | chomebanking_transacciones | p99 254 → 55 (x0.22) |
| 201906 | Visa_mconsumospesos | p1 -22.82 → -1.78 (x0.078) |
| 201906 | Visa_mconsumototal | p1 -22.82 → -1.78 (x0.078) |
| 201906 | chomebanking_transacciones | p99 187 → 22 (x0.12) |
| 201906 | cpagodeservicios | p99 9 → 2 (x0.22) |
| 201906 | mpagodeservicios | p99 2.933e+04 → 3,980 (x0.14) |
| 201906 | mrentabilidad_annual | p1 10.72 → 0.02 (x0.0019) |
| 201907 | Master_Fvencimiento | p99 -60 → -183 (x3) |
| 201907 | Visa_mconsumospesos | p1 -6.81 → -24.15 (x3.5) |
| 201907 | Visa_mconsumototal | p1 -6.81 → -24.15 (x3.5) |
| 201907 | mpagodeservicios | p99 2.933e+04 → 3,924 (x0.13) |
| 201907 | mrentabilidad | p1 -384.8 → -1,362 (x3.5) |
| 201908 | Visa_mconsumospesos | p1 -6.81 → -79.93 (x12) |
| 201908 | Visa_mconsumototal | p1 -6.81 → -79.93 (x12) |
| 201908 | minversion1_pesos | p99 3.597e+05 → 1.176e+05 (x0.33) |
| 201908 | mrentabilidad | p1 -771.8 → -2,423 (x3.1) |
| 201908 | mtarjeta_master_descuentos | p99 703.4 → 173.8 (x0.25) |
| 201909 | Visa_msaldopesos | p1 -14.38 → -61.53 (x4.3) |
| 201909 | Visa_msaldototal | p1 -16.57 → -69.98 (x4.2) |
| 201909 | mcomisiones | p1 -118.2 → -572.5 (x4.8) |
| 201909 | mcomisiones_otras | p1 -118.1 → -572.5 (x4.8) |
| 201911 | Visa_mconsumospesos | p1 -22.21 → -6.41 (x0.29) |
| 201911 | Visa_mconsumototal | p1 -22.21 → -6.41 (x0.29) |
| 201911 | Visa_msaldopesos | p1 -14.38 → -0.39 (x0.027) |
| 201911 | Visa_msaldototal | p1 -25.5 → -2.53 (x0.099) |
| 201911 | mforex_sell | p99 1.091e+04 → 234.6 (x0.022) |
| 201911 | mrentabilidad_annual | p1 -32.33 → -3,204 (x99) |
| 201912 | chomebanking_transacciones | p99 20 → 336 (x17) |
| 201912 | mcomisiones | p1 -445.3 → -68.58 (x0.15) |
| 201912 | mcomisiones_otras | p1 -445.3 → -68.58 (x0.15) |
| 201912 | mforex_sell | p99 1.091e+04 → 234.6 (x0.022) |
| 201912 | mrentabilidad_annual | p1 -646 → -5,640 (x8.7) |
| 202001 | Visa_msaldopesos | p1 -5.06 → -18.97 (x3.7) |
| 202001 | Visa_msaldototal | p1 -7.3 → -26.56 (x3.6) |
| 202001 | mcomisiones | p99 5,754 → 2.047e+04 (x3.6) |
| 202001 | mcomisiones | p1 -68.58 → -924.9 (x13) |
| 202001 | mcomisiones_otras | p99 5,795 → 2.048e+04 (x3.5) |
| 202001 | mcomisiones_otras | p1 -68.58 → -924.9 (x13) |
| 202001 | mforex_buy | p99 762.5 → 117.3 (x0.15) |
| 202002 | Visa_msaldopesos | p1 -5.06 → -35.77 (x7.1) |
| 202002 | Visa_msaldototal | p1 -7.3 → -76.11 (x10) |
| 202002 | mforex_buy | p99 363.6 → 42.65 (x0.12) |
| 202002 | mpasivos_margen | p1 -179.4 → -613.2 (x3.4) |
| 202003 | Visa_msaldopesos | p1 -18.97 → -170.1 (x9) |
| 202003 | Visa_msaldototal | p1 -26.56 → -396.9 (x15) |
| 202003 | mforex_buy | p99 117.3 → 14.89 (x0.13) |
| 202004 | Master_mconsumosdolares | p99 473.4 → 103.2 (x0.22) |
| 202004 | Master_msaldodolares | p99 8,150 → 1,903 (x0.23) |
| 202004 | Visa_mconsumosdolares | p99 578.1 → 159.9 (x0.28) |
| 202004 | Visa_msaldodolares | p99 2.943e+04 → 8,452 (x0.29) |
| 202004 | Visa_msaldopesos | p1 -35.77 → -460.4 (x13) |
| 202004 | Visa_msaldototal | p1 -76.11 → -1,000 (x13) |
| 202004 | mcajeros_propios_descuentos | p99 440.3 → 106.9 (x0.24) |
| 202004 | mcomisiones | p1 -836.1 → -173.2 (x0.21) |
| 202004 | mcomisiones_mantenimiento | p1 -1,365 → -192.9 (x0.14) |
| 202004 | mcomisiones_otras | p1 -836.1 → -173.2 (x0.21) |
| 202005 | Master_mconsumosdolares | p99 306.2 → 72.83 (x0.24) |
| 202005 | Master_mpagosdolares | p99 277.6 → 60.76 (x0.22) |
| 202005 | Master_msaldodolares | p99 4,514 → 1,372 (x0.3) |
| 202005 | Master_msaldopesos | p1 -402 → -1,298 (x3.2) |
| 202005 | Master_msaldototal | p1 -645.2 → -2,005 (x3.1) |
| 202005 | Visa_mpagosdolares | p99 410.6 → 108 (x0.26) |
| 202005 | Visa_msaldopesos | p1 -170.1 → -1.45e+04 (x85) |
| 202005 | Visa_msaldototal | p1 -396.9 → -1.454e+04 (x37) |
| 202005 | mcajeros_propios_descuentos | p99 106.9 → 364.3 (x3.4) |
| 202005 | mpasivos_margen | p1 -394 → -2,052 (x5.2) |
| 202006 | Master_fultimo_cierre | p1 cambia de signo: 4 → -1 |
