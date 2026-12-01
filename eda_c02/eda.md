# EDA · base de la segunda competencia (totalidad de la base)

| filas | clientes_unicos | meses | desde | hasta | meses_por_cliente_media | clientes_todos_los_meses | clientes_un_solo_mes |
|---|---|---|---|---|---|---|---|
| 4,707,495 | 185,094 | 32 | 201901 | 202108 | 25.400 | 107,223 | 2,124 |

144 variables numéricas analizadas (se excluyen las 8 fechas de tarjetas).

## Clases

Filas con clase: 4,379,603. BAJA+2 19,955 (0.456%), BAJA+1 20,724 (0.473%), CONTINUA 4,338,924. Sin clase (últimos 2 meses): 327,892.

Por mes:

| foto_mes | BAJA+1 | BAJA+2 | CONTINUA | sin_clase |
|---|---|---|---|---|
| 201901 | 647 | 697 | 122,572 |  |
| 201902 | 700 | 696 | 123,624 |  |
| 201903 | 700 | 774 | 124,148 |  |
| 201904 | 776 | 575 | 124,765 |  |
| 201905 | 576 | 658 | 125,529 |  |
| 201906 | 665 | 589 | 127,116 |  |
| 201907 | 595 | 656 | 128,602 |  |
| 201908 | 659 | 543 | 130,573 |  |
| 201909 | 548 | 615 | 132,256 |  |
| 201910 | 621 | 632 | 134,380 |  |
| 201911 | 634 | 791 | 136,098 |  |
| 201912 | 798 | 601 | 138,156 |  |
| 202001 | 608 | 521 | 141,800 |  |
| 202002 | 524 | 213 | 145,447 |  |
| 202003 | 213 | 398 | 147,702 |  |
| 202004 | 399 | 524 | 147,908 |  |
| 202005 | 527 | 566 | 149,174 |  |
| 202006 | 584 | 610 | 151,518 |  |
| 202007 | 615 | 541 | 153,616 |  |
| 202008 | 546 | 434 | 155,254 |  |
| 202009 | 435 | 531 | 156,553 |  |
| 202010 | 532 | 519 | 157,890 |  |
| 202011 | 521 | 675 | 158,876 |  |
| 202012 | 680 | 661 | 159,493 |  |
| 202101 | 664 | 850 | 159,828 |  |
| 202102 | 854 | 1,018 | 160,047 |  |
| 202103 | 1,019 | 960 | 160,921 |  |
| 202104 | 964 | 1,139 | 161,181 |  |
| 202105 | 1,143 | 870 | 161,755 |  |
| 202106 | 874 | 1,098 | 162,142 |  |
| 202107 | 1,103 |  |  | 163,245 |
| 202108 |  |  |  | 164,647 |

## Permanencia de los clientes en la base

| meses | clientes |
|---|---|
| 1 | 2,124 |
| 2 | 1,868 |
| 3 | 2,252 |
| 4 | 2,293 |
| 5 | 2,066 |
| 6 | 2,591 |
| 7 | 1,922 |
| 8 | 1,935 |
| 9 | 1,955 |
| 10 | 2,403 |
| 11 | 2,563 |
| 12 | 2,677 |
| 13 | 2,702 |
| 14 | 3,124 |
| 15 | 3,126 |
| 16 | 2,224 |
| 17 | 1,290 |
| 18 | 3,120 |
| 19 | 4,175 |
| 20 | 4,425 |
| 21 | 2,877 |
| 22 | 2,837 |
| 23 | 2,934 |
| 24 | 2,626 |
| 25 | 2,761 |
| 26 | 2,590 |
| 27 | 2,698 |
| 28 | 1,923 |
| 29 | 1,791 |
| 30 | 1,732 |
| 31 | 2,267 |
| 32 | 107,223 |

## Familias de variables

| familia | variables | fuerza_media | con_fuerza_>0,10 |
|---|---|---|---|
| cantidad | 54 | 0.079 | 19 |
| monto ($) | 45 | 0.090 | 18 |
| tarjeta (resumen Visa/Master) | 36 | 0.080 | 12 |
| perfil del cliente | 5 | 0.055 | 1 |
| tenencia (flag) | 4 | 0.061 | 1 |

## Variables más predictivas por sí solas (AUC para BAJA+2, todas las filas)

AUC < 0,5 = valores bajos se asocian a baja. `cambio` = AUC post − AUC pre.

| var | familia | auc_total | auc_pre | auc_pandemia | auc_post | cambio | nulos_% | ceros_% |
|---|---|---|---|---|---|---|---|---|
| ctrx_quarter | cantidad | 0.170 | 0.187 | 0.141 | 0.156 | -0.031 | 0.000 | 1.000 |
| mcaja_ahorro | monto ($) | 0.180 | 0.170 | 0.167 | 0.189 | 0.019 | 0.000 | 6.800 |
| ctarjeta_visa_transacciones | cantidad | 0.227 | 0.210 | 0.238 | 0.227 | 0.017 | 0.000 | 17.900 |
| mtarjeta_visa_consumo | monto ($) | 0.229 | 0.210 | 0.239 | 0.224 | 0.014 | 0.000 | 17.900 |
| mcuentas_saldo | monto ($) | 0.229 | 0.211 | 0.239 | 0.239 | 0.028 | 0.000 | 3.900 |
| mpasivos_margen | monto ($) | 0.252 | 0.270 | 0.258 | 0.203 | -0.068 | 0.000 | 10.000 |
| ctarjeta_debito_transacciones | cantidad | 0.257 | 0.249 | 0.282 | 0.238 | -0.011 | 0.000 | 35.300 |
| mautoservicio | monto ($) | 0.257 | 0.250 | 0.281 | 0.236 | -0.014 | 0.000 | 35.300 |
| Visa_mpagospesos | tarjeta (resumen Visa/Master) | 0.724 | 0.768 | 0.729 | 0.690 | -0.078 | 13.600 | 2.900 |
| mpayroll | monto ($) | 0.280 | 0.299 | 0.270 | 0.263 | -0.036 | 0.000 | 49.100 |
| ccomisiones_otras | cantidad | 0.281 | 0.312 | 0.269 | 0.232 | -0.081 | 0.000 | 11.500 |
| cpayroll_trx | cantidad | 0.281 | 0.301 | 0.268 | 0.264 | -0.036 | 0.000 | 48.700 |
| cproductos | cantidad | 0.298 | 0.312 | 0.278 | 0.293 | -0.019 | 0.000 | 0.000 |
| Visa_cconsumos | tarjeta (resumen Visa/Master) | 0.299 | 0.263 | 0.292 | 0.344 | 0.081 | 13.600 | 7.500 |
| Visa_mconsumospesos | tarjeta (resumen Visa/Master) | 0.312 | 0.281 | 0.308 | 0.342 | 0.061 | 13.600 | 7.500 |
| Visa_mconsumototal | tarjeta (resumen Visa/Master) | 0.312 | 0.281 | 0.308 | 0.342 | 0.061 | 13.600 | 7.500 |
| Visa_msaldototal | tarjeta (resumen Visa/Master) | 0.313 | 0.380 | 0.237 | 0.259 | -0.121 | 4.200 | 9.500 |
| Visa_msaldopesos | tarjeta (resumen Visa/Master) | 0.313 | 0.382 | 0.236 | 0.259 | -0.123 | 4.200 | 9.600 |
| chomebanking_transacciones | cantidad | 0.316 | 0.318 | 0.313 | 0.292 | -0.027 | 0.000 | 28.400 |
| mextraccion_autoservicio | monto ($) | 0.317 | 0.300 | 0.345 | 0.312 | 0.011 | 0.000 | 50.300 |
| cextraccion_autoservicio | cantidad | 0.317 | 0.300 | 0.344 | 0.312 | 0.011 | 0.000 | 50.300 |
| mtransferencias_recibidas | monto ($) | 0.320 | 0.374 | 0.260 | 0.277 | -0.097 | 0.000 | 39.700 |
| mcuenta_corriente | monto ($) | 0.320 | 0.285 | 0.308 | 0.364 | 0.079 | 0.000 | 49.500 |
| mttarjeta_visa_debitos_automaticos | monto ($) | 0.322 | 0.332 | 0.292 | 0.325 | -0.007 | 0.000 | 37.700 |
| cpagomiscuentas | cantidad | 0.323 | 0.332 | 0.312 | 0.318 | -0.014 | 0.000 | 53.600 |
| mpagomiscuentas | monto ($) | 0.324 | 0.333 | 0.312 | 0.319 | -0.014 | 0.000 | 53.600 |
| ctransferencias_emitidas | cantidad | 0.325 | 0.354 | 0.303 | 0.298 | -0.056 | 0.000 | 49.100 |
| ctarjeta_visa_debitos_automaticos | cantidad | 0.326 | 0.336 | 0.295 | 0.329 | -0.008 | 0.000 | 37.700 |
| mtransferencias_emitidas | monto ($) | 0.328 | 0.356 | 0.307 | 0.301 | -0.055 | 0.000 | 49.200 |
| Master_mpagospesos | tarjeta (resumen Visa/Master) | 0.668 | 0.707 | 0.665 | 0.610 | -0.097 | 60.300 | 3.700 |
| ctransferencias_recibidas | cantidad | 0.335 | 0.380 | 0.282 | 0.304 | -0.076 | 0.000 | 39.700 |
| mactivos_margen | monto ($) | 0.665 | 0.662 | 0.646 | 0.689 | 0.027 | 0.000 | 13.000 |
| mcuenta_debitos_automaticos | monto ($) | 0.340 | 0.343 | 0.337 | 0.338 | -0.006 | 0.000 | 52.200 |
| mcaja_ahorro_dolares | monto ($) | 0.341 | 0.344 | 0.323 | 0.352 | 0.007 | 0.000 | 43.000 |
| Visa_mpagominimo | tarjeta (resumen Visa/Master) | 0.344 | 0.423 | 0.255 | 0.280 | -0.143 | 4.200 | 15.100 |
| ccuenta_debitos_automaticos | cantidad | 0.345 | 0.350 | 0.342 | 0.341 | -0.008 | 0.000 | 52.200 |
| catm_trx | cantidad | 0.346 | 0.328 | 0.374 | 0.345 | 0.016 | 0.000 | 58.600 |
| matm | monto ($) | 0.346 | 0.328 | 0.374 | 0.345 | 0.016 | 0.000 | 58.600 |
| cmobile_app_trx | cantidad | 0.354 | 0.360 | 0.341 | 0.360 | 0.000 | 16.100 | 31.800 |
| ctarjeta_master | cantidad | 0.365 | 0.347 | 0.357 | 0.387 | 0.040 | 0.000 | 11.600 |

Fuerza (|AUC − 0,5|) > 0,10: 51 variables; 0,05–0,10: 20; < 0,02 (casi sin señal): 52; sin AUC (constantes o vacías): 0.

## Variables cuya relación con la baja cambió con la pandemia (|cambio| > 0,05)

| var | auc_pre | auc_pandemia | auc_post | cambio |
|---|---|---|---|---|
| internet | 0.330 | 0.365 | 0.548 | 0.217 |
| Visa_mpagominimo | 0.423 | 0.255 | 0.280 | -0.143 |
| Visa_msaldopesos | 0.382 | 0.236 | 0.259 | -0.123 |
| Visa_msaldototal | 0.380 | 0.237 | 0.259 | -0.121 |
| tmobile_app | 0.377 | 0.367 | 0.496 | 0.118 |
| Visa_delinquency | 0.611 | 0.511 | 0.508 | -0.103 |
| mtransferencias_recibidas | 0.374 | 0.260 | 0.277 | -0.097 |
| Master_mpagospesos | 0.707 | 0.665 | 0.610 | -0.097 |
| Master_mpagominimo | 0.484 | 0.390 | 0.389 | -0.095 |
| Master_msaldopesos | 0.473 | 0.384 | 0.385 | -0.088 |
| Master_msaldototal | 0.471 | 0.384 | 0.385 | -0.085 |
| mrentabilidad | 0.428 | 0.450 | 0.511 | 0.083 |
| Visa_cconsumos | 0.263 | 0.292 | 0.344 | 0.081 |
| ccomisiones_otras | 0.312 | 0.269 | 0.232 | -0.081 |
| mprestamos_personales | 0.523 | 0.443 | 0.444 | -0.079 |
| mcuenta_corriente | 0.285 | 0.308 | 0.364 | 0.079 |
| Visa_mpagospesos | 0.768 | 0.729 | 0.690 | -0.078 |
| ctransferencias_recibidas | 0.380 | 0.282 | 0.304 | -0.076 |
| Visa_mconsumosdolares | 0.360 | 0.388 | 0.433 | 0.073 |
| cprestamos_personales | 0.517 | 0.446 | 0.448 | -0.069 |
| Master_cconsumos | 0.349 | 0.377 | 0.417 | 0.068 |
| mpasivos_margen | 0.270 | 0.258 | 0.203 | -0.068 |
| Master_delinquency | 0.572 | 0.505 | 0.504 | -0.067 |
| Master_mconsumospesos | 0.348 | 0.366 | 0.415 | 0.066 |
| Master_mconsumototal | 0.348 | 0.366 | 0.415 | 0.066 |
| cdescubierto_preacordado | 0.381 | 0.403 | 0.447 | 0.066 |
| Visa_mconsumospesos | 0.281 | 0.308 | 0.342 | 0.061 |
| Visa_mconsumototal | 0.281 | 0.308 | 0.342 | 0.061 |
| ctransferencias_emitidas | 0.354 | 0.303 | 0.298 | -0.056 |
| Visa_status | 0.571 | 0.537 | 0.515 | -0.056 |
| mtransferencias_emitidas | 0.356 | 0.307 | 0.301 | -0.055 |
| mcomisiones_mantenimiento | 0.577 | 0.604 | 0.628 | 0.052 |
| Visa_mfinanciacion_limite | 0.383 | 0.418 | 0.435 | 0.052 |
| Master_mfinanciacion_limite | 0.392 | 0.428 | 0.443 | 0.051 |
| Master_status | 0.569 | 0.537 | 0.518 | -0.051 |

Invierten el signo de la relación (fuerza > 0,03): internet, mrentabilidad.

## Perfil por clase (medianas y % de ceros, 20 variables más predictivas)

| var | BAJA+1 | BAJA+2 | CONTINUA | ceros_BAJA+1_% | ceros_BAJA+2_% | ceros_CONTINUA_% |
|---|---|---|---|---|---|---|
| ctrx_quarter | 16.000 | 19.000 | 97.000 | 11.100 | 10.700 | 0.900 |
| mcaja_ahorro | 11.000 | 32.700 | 17,566.000 | 45.400 | 44.300 | 6.600 |
| ctarjeta_visa_transacciones | 0.000 | 0.000 | 8.000 | 69.700 | 59.000 | 17.800 |
| mtarjeta_visa_consumo | 0.000 | 0.000 | 12,697.000 | 69.700 | 59.000 | 17.800 |
| mcuentas_saldo | -1,001.900 | -456.500 | 25,283.800 | 6.600 | 5.400 | 4.200 |
| mpasivos_margen | 21.900 | 27.900 | 588.100 | 23.500 | 23.200 | 10.600 |
| ctarjeta_debito_transacciones | 0.000 | 0.000 | 3.000 | 83.400 | 80.900 | 35.400 |
| mautoservicio | 0.000 | 0.000 | 3,736.100 | 83.400 | 80.900 | 35.400 |
| Visa_mpagospesos | -2,932.500 | -3,530.100 | -16,047.100 | 11.500 | 10.100 | 2.900 |
| mpayroll | 0.000 | 0.000 | 8,596.700 | 94.300 | 92.500 | 49.000 |
| ccomisiones_otras | 4.000 | 4.000 | 8.000 | 25.200 | 23.300 | 12.000 |
| cpayroll_trx | 0.000 | 0.000 | 1.000 | 94.300 | 92.500 | 48.700 |
| cproductos | 6.000 | 6.000 | 7.000 | 0.000 | 0.000 | 0.000 |
| Visa_cconsumos | 1.000 | 2.000 | 6.000 | 17.700 | 12.600 | 7.300 |
| Visa_mconsumospesos | 595.900 | 1,323.100 | 7,927.000 | 17.700 | 12.600 | 7.300 |
| Visa_mconsumototal | 595.900 | 1,323.100 | 7,927.000 | 17.700 | 12.600 | 7.300 |
| Visa_msaldototal | 429.600 | 1,155.400 | 13,956.000 | 29.500 | 26.500 | 9.500 |
| Visa_msaldopesos | 487.400 | 1,302.400 | 15,943.900 | 29.800 | 26.700 | 9.600 |
| chomebanking_transacciones | 0.000 | 0.000 | 10.000 | 59.200 | 60.900 | 29.100 |
| mextraccion_autoservicio | 0.000 | 0.000 | 0.000 | 87.700 | 85.800 | 50.100 |

## Redundancia: pares con |Spearman| ≥ 0,9 entre las 60 más predictivas (13)

| var_a | var_b | spearman |
|---|---|---|
| Visa_mconsumospesos | Visa_mconsumototal | 1.000 |
| Master_mconsumospesos | Master_mconsumototal | 1.000 |
| matm_other | catm_trx_other | 0.993 |
| Master_msaldototal | Master_msaldopesos | 0.990 |
| Visa_msaldototal | Visa_msaldopesos | 0.990 |
| mtarjeta_master_consumo | ctarjeta_master_transacciones | 0.985 |
| catm_trx | matm | 0.974 |
| mextraccion_autoservicio | cextraccion_autoservicio | 0.957 |
| cpagomiscuentas | mpagomiscuentas | 0.953 |
| ctransferencias_emitidas | mtransferencias_emitidas | 0.951 |
| mcuenta_debitos_automaticos | ccuenta_debitos_automaticos | 0.948 |
| ctarjeta_debito_transacciones | mautoservicio | 0.937 |
| mttarjeta_visa_debitos_automaticos | ctarjeta_visa_debitos_automaticos | 0.926 |
