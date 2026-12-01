# Consistencia de la base (totalidad)

32 meses. 84 reglas por fila; 27 con casos. `lift_b2` = tasa de BAJA+2 entre las filas que violan la regla / tasa media (si es alto, la inconsistencia es señal, no ruido).

## Reglas por fila

| regla | filas | pct_medio | pct_max | meses_con_casos | tasa_b2_si | lift_b2 |
|---|---|---|---|---|---|---|
| Visa: saldo total ≠ pesos + dólares | 4,052,216 | 86.095% | 87.511% | 32 | 0.249% | 0.58 |
| cantidad sin monto: ccuenta_corriente | 2,331,605 | 49.295% | 57.641% | 32 | 0.225% | 0.53 |
| ccajas_transacciones ≠ suma de tipos | 482,510 | 10.838% | 26.230% | 31 | 0.317% | 0.74 |
| cantidad sin monto: ccaja_ahorro | 322,442 | 6.875% | 7.725% | 32 | 2.741% | 6.41 |
| cantidad sin monto: ctarjeta_visa_descuentos | 98,025 | 2.117% | 9.126% | 26 | 0.097% | 0.23 |
| cantidad sin monto: ctarjeta_master_descuentos | 88,746 | 1.785% | 8.357% | 26 | 0.101% | 0.24 |
| cantidad sin monto: ccajeros_propios_descuentos | 23,666 | 0.508% | 2.063% | 26 | 0.177% | 0.41 |
| cantidad sin monto: cpayroll_trx | 16,246 | 0.319% | 0.622% | 22 | 0.006% | 0.01 |
| cantidad sin monto: ccomisiones_mantenimiento | 15,183 | 0.320% | 0.917% | 32 | 0.856% | 2.00 |
| Visa: resumen de tarjeta sin tener tarjeta | 13,754 | 0.294% | 0.802% | 32 | 7.401% | 17.30 |
| Master: resumen de tarjeta sin tener tarjeta | 8,668 | 0.185% | 0.546% | 32 | 7.130% | 16.66 |
| cantidad sin monto: ctransferencias_emitidas | 4,320 | 0.108% | 0.815% | 12 | 0.185% | 0.43 |
| Visa: saldo > 2 x límite | 2,017 | 0.042% | 0.109% | 32 | 3.917% | 9.15 |
| cantidad sin monto: cplazo_fijo | 1,269 | 0.028% | 0.281% | 6 | 0.000% | 0.00 |
| Master: saldo > 2 x límite | 1,219 | 0.026% | 0.108% | 32 | 5.414% | 12.65 |
| cantidad sin monto: cprestamos_prendarios | 837 | 0.017% | 0.111% | 31 | 0.358% | 0.84 |
| cantidad sin monto: cinversion2 | 236 | 0.005% | 0.010% | 31 | 0.847% | 1.98 |
| cantidad sin monto: ccomisiones_otras | 191 | 0.004% | 0.011% | 28 | 2.618% | 6.12 |
| ctrx_quarter < transacciones de débito del mes | 164 | 0.003% | 0.007% | 31 | 6.098% | 14.25 |
| Master: saldo total ≠ pesos + dólares | 123 | 0.003% | 0.007% | 26 | 0.000% | 0.00 |
| monto sin cantidad: cprestamos_prendarios | 105 | 0.002% | 0.014% | 29 | 6.667% | 15.58 |
| edad fuera de 18–100 | 100 | 0.002% | 0.060% | 9 | 0.000% | 0.00 |
| cantidad sin monto: cpagomiscuentas | 61 | 0.001% | 0.041% | 6 | 0.000% | 0.00 |
| cantidad sin monto: cpagodeservicios | 58 | 0.001% | 0.046% | 1 | 0.000% | 0.00 |
| cantidad sin monto: ctarjeta_debito_transacciones | 44 | 0.001% | 0.030% | 1 | 0.000% | 0.00 |
| monto sin cantidad: cpayroll_trx | 20 | 0.000% | 0.012% | 1 | 0.000% | 0.00 |
| cantidad sin monto: cpayroll2_trx | 8 | 0.000% | 0.002% | 7 | 12.500% | 29.21 |

## Consistencia en el tiempo (por cliente)

| control | casos | proporcion |
|---|---|---|
| meses consecutivos analizados | 4,522,124 |  |
| antigüedad no avanza 1 entre meses consecutivos | 0 | 0.000% |
| antigüedad retrocede | 0 | 0.000% |
| edad baja | 76 | 0.002% |
| edad sube más de 1 en un mes | 117 | 0.003% |
| clientes con huecos (faltan meses y vuelven) | 276 | 0.149% |
| BAJA+1 que vuelven a la base | 277 | 1.337% |
| BAJA+2 que vuelven a la base | 248 | 1.243% |

Meses que tarda en volver un cliente con hueco:

| meses hasta volver | casos |
|---|---|
| 2 | 60 |
| 3 | 29 |
| 4 | 15 |
| 5 | 18 |
| 6 | 14 |
| 7 | 10 |
| 8 | 14 |
| 9 | 13 |
| 10 | 12 |
| 11 | 15 |
| 12 | 9 |
| 13 | 10 |

BAJA+2 falsas (el cliente vuelve) por mes:

| foto_mes | BAJA+2 que vuelven |
|---|---|
| 201901 | 15 |
| 201902 | 11 |
| 201903 | 21 |
| 201904 | 10 |
| 201905 | 7 |
| 201906 | 17 |
| 201907 | 23 |
| 201908 | 8 |
| 201909 | 11 |
| 201910 | 10 |
| 201911 | 17 |
| 201912 | 4 |
| 202001 | 6 |
| 202002 | 1 |
| 202003 | 4 |
| 202004 | 6 |
| 202005 | 6 |
| 202006 | 6 |
| 202007 | 7 |
| 202008 | 5 |
| 202009 | 5 |
| 202010 | 8 |
| 202011 | 5 |
| 202012 | 4 |
| 202101 | 8 |
| 202102 | 6 |
| 202103 | 9 |
| 202104 | 5 |
| 202105 | 3 |

_Tiempo: 7s_