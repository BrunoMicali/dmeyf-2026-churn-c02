---
titulo: Anexo — resumen de la base de datos (DMEyF 2026, Competencia 2)
anexo_de: INFORME_AUDITORIA.md (versión 2)
fecha: 2026-11-14
fuente: churn_pipeline/scripts (generado desde prod2/state/data, prod2/state/labels.parquet, prod_val/state/eda/auc_univariado.csv)
---

# Anexo A — Base de datos

## A.1 Qué es

- **Unidad de observación:** cliente × mes (`numero_de_cliente`, `foto_mes`). Una fila por cliente activo en el mes.
- **Origen:** dataset de churn bancario de la competencia, particionado en Parquet en `data/parquet_c02` (32 meses: 201901–202108). En producción, cada mes llega como `input/<yyyymm>.csv` sin clase.
- **Columnas:** 153 = `numero_de_cliente` (entero) + 152 variables numéricas (`Float32`). Los nulos son ausencia de producto o de dato.
- **Clase** (`clase_ternaria`): no se usa la original. Se recalcula por presencia (§A.3). La consigna permite **definir modelos y estrategias solo con 201901–201912**.
- **Datos externos:** `data/macro/macro_mensual.csv` (IPC, dólar) solo se usó en el experimento IPC, que se descartó. No interviene en el modelo entregado.

## A.2 Clientes y clases por mes

`foto_mes` · clientes · BAJA+1 (se va en M+1) · BAJA+2 (se va en M+2) · tasa de BAJA+2 · variables rotas detectadas en el mes. Un guion indica que la clase todavía no se conoce. Las clases de 201911–201912 se completan con datos de 2020: no se usaron para definir modelos (el catálogo usa BAJA+2 hasta 201910 y BAJA+1 de 201911).

| foto_mes | clientes | BAJA+1 | BAJA+2 | tasa BAJA+2 | rotas | uso |
|---|---|---|---|---|---|---|
| 201901 | 123.916 | 647 | 697 | 0,56% | 0 | definir (2019) |
| 201902 | 125.020 | 700 | 696 | 0,56% | 0 | definir (2019) |
| 201903 | 125.622 | 700 | 774 | 0,62% | 0 | definir (2019) |
| 201904 | 126.116 | 776 | 575 | 0,46% | 2 | definir (2019) |
| 201905 | 126.763 | 576 | 658 | 0,52% | 7 | definir (2019) |
| 201906 | 128.370 | 665 | 589 | 0,46% | 0 | definir (2019) |
| 201907 | 129.853 | 595 | 656 | 0,51% | 0 | definir (2019) |
| 201908 | 131.775 | 659 | 543 | 0,41% | 0 | definir (2019) |
| 201909 | 133.419 | 548 | 615 | 0,46% | 0 | definir (2019) |
| 201910 | 135.633 | 621 | 632 | 0,47% | 14 | definir (2019) |
| 201911 | 137.523 | 634 | 791 | 0,58% | 0 | definir (2019) |
| 201912 | 139.555 | 798 | 601 | 0,43% | 0 | definir (2019) |
| 202001 | 142.929 | 608 | 521 | 0,36% | 0 | prueba (2020) |
| 202002 | 146.184 | 524 | 213 | 0,15% | 6 | prueba (2020) |
| 202003 | 148.313 | 213 | 398 | 0,27% | 0 | prueba (2020) |
| 202004 | 148.831 | 399 | 524 | 0,35% | 0 | prueba (2020) |
| 202005 | 150.267 | 527 | — | — | 0 | prueba (2020) |
| 202006 | 152.712 | — | — | — | 47 | prueba (2020) |

Lecturas clave:
- La cartera crece de 123.916 (201901) a 152.712 (202006) clientes.
- La BAJA+2 ronda el 0,45–0,6 % en 2019. Se desploma en 202002 (213 bajas, 0,15 %), que corresponde a las salidas de abril de 2020, en cuarentena.
- 202006 tiene 47 variables rotas (cambio en la fuente).
- **Desbalance:** ≈ 1 BAJA+2 cada 200 clientes. En el entrenamiento se usa el 100 % de las bajas y el 10 % de CONTINUA por semilla.

## A.3 Definición de la clase

- **BAJA+1** en M: el cliente está en M y no está en M+1.
- **BAJA+2** en M: está en M y en M+1, y no está en M+2. Es el objetivo de negocio: queda un mes para retenerlo.
- **CONTINUA:** está en M+2.
- Con el archivo de M se conocen la BAJA+1 de M−1 y la BAJA+2 de M−2. Por eso la evaluación real de un mes llega dos meses después.
- Implementación: `churn/ingest.py::build_labels`.

## A.4 Grupos de variables

| grupo | cantidad | ejemplos |
|---|---|---|
| tarjeta de crédito (resumen Master) | 22 | `Master_delinquency`, `Master_status`, `Master_mfinanciacion_limite`, `Master_Fvencimiento`, `Master_Finiciomora` … |
| tarjeta de crédito (resumen Visa) | 22 | `Visa_delinquency`, `Visa_status`, `Visa_mfinanciacion_limite`, `Visa_Fvencimiento`, `Visa_Finiciomora` … |
| canales | 18 | `mautoservicio`, `cextraccion_autoservicio`, `mextraccion_autoservicio`, `tcallcenter`, `ccallcenter_transacciones` … |
| cuentas y saldos | 11 | `cproductos`, `tcuentas`, `ccuenta_corriente`, `mcuenta_corriente_adicional`, `mcuenta_corriente` … |
| tarjetas (uso) | 8 | `ctarjeta_debito`, `ctarjeta_debito_transacciones`, `ctarjeta_visa`, `ctarjeta_visa_transacciones`, `mtarjeta_visa_consumo` … |
| inversiones | 8 | `cplazo_fijo`, `mplazo_fijo_dolares`, `mplazo_fijo_pesos`, `cinversion1`, `minversion1_pesos` … |
| cheques | 8 | `ccheques_depositados`, `mcheques_depositados`, `ccheques_emitidos`, `mcheques_emitidos`, `ccheques_depositados_rechazados` … |
| préstamos | 6 | `cprestamos_personales`, `mprestamos_personales`, `cprestamos_prendarios`, `mprestamos_prendarios`, `cprestamos_hipotecarios` … |
| débitos automáticos | 6 | `ccuenta_debitos_automaticos`, `mcuenta_debitos_automaticos`, `ctarjeta_visa_debitos_automaticos`, `mttarjeta_visa_debitos_automaticos`, `ctarjeta_master_debitos_automaticos` … |
| descuentos | 6 | `ccajeros_propios_descuentos`, `mcajeros_propios_descuentos`, `ctarjeta_visa_descuentos`, `mtarjeta_visa_descuentos`, `ctarjeta_master_descuentos` … |
| comisiones | 5 | `mcomisiones`, `ccomisiones_mantenimiento`, `mcomisiones_mantenimiento`, `ccomisiones_otras`, `mcomisiones_otras` |
| seguros | 5 | `cseguro_vida`, `cseguro_auto`, `cseguro_vivienda`, `cseguro_accidentes_personales`, `ccaja_seguridad` |
| cambio de moneda | 5 | `cforex`, `cforex_buy`, `mforex_buy`, `cforex_sell`, `mforex_sell` |
| perfil del cliente | 4 | `cliente_vip`, `internet`, `cliente_edad`, `cliente_antiguedad` |
| rentabilidad y margen | 4 | `mrentabilidad`, `mrentabilidad_annual`, `mactivos_margen`, `mpasivos_margen` |
| sueldo (payroll) | 4 | `cpayroll_trx`, `mpayroll`, `mpayroll2`, `cpayroll2_trx` |
| pagos de servicios | 4 | `cpagodeservicios`, `mpagodeservicios`, `cpagomiscuentas`, `mpagomiscuentas` |
| transferencias | 4 | `ctransferencias_recibidas`, `mtransferencias_recibidas`, `ctransferencias_emitidas`, `mtransferencias_emitidas` |
| actividad | 2 | `active_quarter`, `ctrx_quarter` |

Convención de prefijos:
- `c…`: cantidad (conteo).
- `m…`: monto en pesos corrientes, sin deflactar.
- `t…`: indicador de tenencia.
- `Visa_` / `Master_`: resumen de la tarjeta de crédito de cada marca.

## A.5 Variables especiales

- **Excluidas del frame** (`fe_month.EXCLUDE`): 8 variables.
  - `Visa/Master_Finiciomora`: días en mora.
  - `Visa/Master_Fvencimiento`: días al vencimiento (negativo = futuro).
  - `Visa/Master_fechaalta`: días desde el alta.
  - `Visa/Master_fultimo_cierre`: días desde el último cierre.
  - Se excluyeron por el nombre, como si fueran "fechas de calendario", pero **ya vienen en días relativos**.
  - divf recupera las 6 primeras (sin `fultimo_cierre`) y agrega: mora (alguna, nueva, días máximos, delta) y 8 eventos "pasó a cero". Ver `churn/extras.py::FechaFeats`.
- **Sin lags** (estáticas): `cliente_edad`, `cliente_antiguedad`.
- **Variables de dominio** (derivadas, no se usan en los modelos entregados): `tiene_visa`, `tiene_master`, `consumo_total_tc`, `saldo_total_tc`, `limite_total_tc`, `uso_limite_tc`, `trx_total`, `transf_neto`, `sin_payroll`, `caja_sobre_saldo`, `payroll_sobre_saldo`, `rentab_por_producto`.
- **Estado de tarjeta** (`Visa_status`, `Master_status`): 0 = abierta, 6 y 7 = en proceso de cierre, 9 = cerrada. Nulo = sin tarjeta. En 201909, Visa: 127.802 abiertas, 89 / 172 en cierre, 226 cerradas, 5.130 sin tarjeta.
- **Montos en pesos corrientes:** con la inflación argentina de 2019–2020, los niveles derivan mes a mes. Los modelos usan lags y deltas. Deflactar por IPC o pasar a percentiles empeoró los resultados (§5.1 del informe).

## A.6 Detalle por variable (mes de referencia 201909)

- **% nulos** y **% ceros:** sobre el total de clientes del mes.
- **mediana** y **p99:** sobre los valores no nulos.
- **AUC 2019:** AUC univariado contra BAJA+2 en los meses etiquetados de 2019 (`prod_val/state/eda/auc_univariado.csv`). 0,5 = no informa; lejos de 0,5 en cualquier dirección = informativa.
- **uso:** si entra al frame del modelo.

| variable | grupo | tipo | % nulos | % ceros | mediana | p99 | AUC 2019 | uso |
|---|---|---|---|---|---|---|---|---|
| `active_quarter` | actividad | categórica / indicador | 0 | 1,4 | 1,0 | 1,0 | 0,450 | sí |
| `cliente_vip` | perfil del cliente | categórica / indicador | 0 | 99,3 | 0,0 | 0,0 | 0,499 | sí |
| `internet` | perfil del cliente | categórica / indicador | 0 | 9,6 | 1,0 | 1,0 | 0,335 | sí |
| `cliente_edad` | perfil del cliente | conteo | 0 | 0 | 45 | 78 | 0,494 | sí (sin lags) |
| `cliente_antiguedad` | perfil del cliente | conteo | 0 | 0 | 123 | 304 | 0,369 | sí (sin lags) |
| `mrentabilidad` | rentabilidad y margen | monto ($) | 0 | 0,3 | 1.284 | 26.426 | 0,361 | sí |
| `mrentabilidad_annual` | rentabilidad y margen | monto ($) | 0 | 0,2 | 19.921 | 269.452 | 0,377 | sí |
| `mcomisiones` | comisiones | monto ($) | 0 | 3,4 | 700 | 7.929 | 0,422 | sí |
| `mactivos_margen` | rentabilidad y margen | monto ($) | 0 | 4,3 | -380 | 4.154 | 0,644 | sí |
| `mpasivos_margen` | rentabilidad y margen | monto ($) | 0 | 1,1 | 866 | 19.451 | 0,211 | sí |
| `cproductos` | cuentas y saldos | conteo | 0 | 0 | 7,0 | 12 | 0,315 | sí |
| `tcuentas` | cuentas y saldos | categórica / indicador | 0 | 0 | 1,0 | 1,0 | 0,504 | sí |
| `ccuenta_corriente` | cuentas y saldos | conteo | 0 | 0 | 1,0 | 1,0 | 0,499 | sí |
| `mcuenta_corriente_adicional` | cuentas y saldos | monto ($) | 0 | 99,9 | 0,0 | 0,0 | 0,500 | sí |
| `mcuenta_corriente` | cuentas y saldos | monto ($) | 0 | 45,0 | 0,0 | 73.900 | 0,296 | sí |
| `ccaja_ahorro` | cuentas y saldos | conteo | 0 | 0 | 2,0 | 4,0 | 0,499 | sí |
| `mcaja_ahorro` | cuentas y saldos | monto ($) | 0 | 6,9 | 11.944 | 394.906 | 0,182 | sí |
| `mcaja_ahorro_adicional` | cuentas y saldos | monto ($) | 0 | 97,8 | 0,0 | 6.888 | 0,496 | sí |
| `mcaja_ahorro_dolares` | cuentas y saldos | monto ($) | 0 | 43,7 | 13 | 2,1 M | 0,353 | sí |
| `cdescubierto_preacordado` | cuentas y saldos | conteo | 0 | 4,0 | 1,0 | 1,0 | 0,384 | sí |
| `mcuentas_saldo` | cuentas y saldos | monto ($) | 0 | 0,7 | 19.919 | 2,4 M | 0,224 | sí |
| `ctarjeta_debito` | tarjetas (uso) | conteo | 0 | 0,1 | 1,0 | 4,0 | 0,462 | sí |
| `ctarjeta_debito_transacciones` | tarjetas (uso) | conteo | 0 | 34,8 | 3,0 | 44 | 0,259 | sí |
| `mautoservicio` | canales | monto ($) | 0 | 34,8 | 2.839 | 62.872 | 0,260 | sí |
| `ctarjeta_visa` | tarjetas (uso) | conteo | 0 | 4,2 | 1,0 | 2,0 | 0,360 | sí |
| `ctarjeta_visa_transacciones` | tarjetas (uso) | conteo | 0 | 15,2 | 8,0 | 66 | 0,219 | sí |
| `mtarjeta_visa_consumo` | tarjetas (uso) | monto ($) | 0 | 15,2 | 10.864 | 148.038 | 0,220 | sí |
| `ctarjeta_master` | tarjetas (uso) | conteo | 0 | 12,8 | 1,0 | 1,0 | 0,352 | sí |
| `ctarjeta_master_transacciones` | tarjetas (uso) | conteo | 0 | 64,3 | 0,0 | 25 | 0,390 | sí |
| `mtarjeta_master_consumo` | tarjetas (uso) | monto ($) | 0 | 64,3 | 0,0 | 59.236 | 0,389 | sí |
| `cprestamos_personales` | préstamos | conteo | 0 | 70,1 | 0,0 | 9,0 | 0,512 | sí |
| `mprestamos_personales` | préstamos | monto ($) | 0 | 70,1 | 0,0 | 303.583 | 0,519 | sí |
| `cprestamos_prendarios` | préstamos | conteo | 0 | 98,6 | 0,0 | 1,0 | 0,499 | sí |
| `mprestamos_prendarios` | préstamos | monto ($) | 0 | 98,6 | 0,0 | 113.549 | 0,500 | sí |
| `cprestamos_hipotecarios` | préstamos | conteo | 0 | 98,6 | 0,0 | 1,0 | 0,494 | sí |
| `mprestamos_hipotecarios` | préstamos | monto ($) | 0 | 98,6 | 0,0 | 106.848 | 0,494 | sí |
| `cplazo_fijo` | inversiones | conteo | 0 | 89,1 | 0,0 | 3,0 | 0,455 | sí |
| `mplazo_fijo_dolares` | inversiones | monto ($) | 0 | 89,3 | 0,0 | 1,2 M | 0,456 | sí |
| `mplazo_fijo_pesos` | inversiones | monto ($) | 0 | 99,6 | 0,0 | 0,0 | 0,498 | sí |
| `cinversion1` | inversiones | conteo | 0 | 96,8 | 0,0 | 2,0 | 0,484 | sí |
| `minversion1_pesos` | inversiones | monto ($) | 0 | 97,2 | 0,0 | 126.974 | 0,486 | sí |
| `minversion1_dolares` | inversiones | monto ($) | 0 | 99,3 | 0,0 | 0,0 | 0,496 | sí |
| `cinversion2` | inversiones | conteo | 0 | 95,8 | 0,0 | 3,0 | 0,486 | sí |
| `minversion2` | inversiones | monto ($) | 0 | 95,8 | 0,0 | 409.384 | 0,486 | sí |
| `cseguro_vida` | seguros | conteo | 0 | 80,0 | 0,0 | 3,0 | 0,484 | sí |
| `cseguro_auto` | seguros | conteo | 0 | 97,9 | 0,0 | 1,0 | 0,496 | sí |
| `cseguro_vivienda` | seguros | conteo | 0 | 86,1 | 0,0 | 1,0 | 0,473 | sí |
| `cseguro_accidentes_personales` | seguros | conteo | 0 | 81,7 | 0,0 | 1,0 | 0,492 | sí |
| `ccaja_seguridad` | seguros | conteo | 0 | 92,2 | 0,0 | 1,0 | 0,473 | sí |
| `cpayroll_trx` | sueldo (payroll) | conteo | 0 | 50,8 | 0,0 | 4,0 | 0,306 | sí |
| `mpayroll` | sueldo (payroll) | monto ($) | 0 | 50,8 | 0,0 | 284.678 | 0,304 | sí |
| `mpayroll2` | sueldo (payroll) | monto ($) | 0 | 99,7 | 0,0 | 0,0 | 0,499 | sí |
| `cpayroll2_trx` | sueldo (payroll) | conteo | 0 | 99,7 | 0,0 | 0,0 | 0,499 | sí |
| `ccuenta_debitos_automaticos` | débitos automáticos | conteo | 0 | 51,6 | 0,0 | 7,0 | 0,352 | sí |
| `mcuenta_debitos_automaticos` | débitos automáticos | monto ($) | 0 | 51,6 | 0,0 | 40.358 | 0,346 | sí |
| `ctarjeta_visa_debitos_automaticos` | débitos automáticos | conteo | 0 | 33,7 | 1,0 | 14 | 0,324 | sí |
| `mttarjeta_visa_debitos_automaticos` | débitos automáticos | monto ($) | 0 | 33,7 | 1.316 | 41.037 | 0,320 | sí |
| `ctarjeta_master_debitos_automaticos` | débitos automáticos | conteo | 0 | 82,9 | 0,0 | 6,0 | 0,452 | sí |
| `mttarjeta_master_debitos_automaticos` | débitos automáticos | monto ($) | 0 | 82,9 | 0,0 | 15.880 | 0,452 | sí |
| `cpagodeservicios` | pagos de servicios | conteo | 0 | 98,0 | 0,0 | 2,0 | 0,462 | sí |
| `mpagodeservicios` | pagos de servicios | monto ($) | 0 | 98,0 | 0,0 | 4.035 | 0,462 | sí |
| `cpagomiscuentas` | pagos de servicios | conteo | 0 | 54,2 | 0,0 | 16 | 0,340 | sí |
| `mpagomiscuentas` | pagos de servicios | monto ($) | 0 | 54,2 | 0,0 | 104.430 | 0,341 | sí |
| `ccajeros_propios_descuentos` | descuentos | conteo | 0 | 95,9 | 0,0 | 2,0 | 0,476 | sí |
| `mcajeros_propios_descuentos` | descuentos | monto ($) | 0 | 96,5 | 0,0 | 529 | 0,478 | sí |
| `ctarjeta_visa_descuentos` | descuentos | conteo | 0 | 93,2 | 0,0 | 2,0 | 0,466 | sí |
| `mtarjeta_visa_descuentos` | descuentos | monto ($) | 1,8 | 93,5 | 0,0 | 1.173 | 0,475 | sí |
| `ctarjeta_master_descuentos` | descuentos | conteo | 0 | 98,1 | 0,0 | 1,0 | 0,489 | sí |
| `mtarjeta_master_descuentos` | descuentos | monto ($) | 0,3 | 98,2 | 0,0 | 244 | 0,492 | sí |
| `ccomisiones_mantenimiento` | comisiones | conteo | 0 | 66,9 | 0,0 | 2,0 | 0,576 | sí |
| `mcomisiones_mantenimiento` | comisiones | monto ($) | 0 | 67,3 | 0,0 | 2.101 | 0,569 | sí |
| `ccomisiones_otras` | comisiones | conteo | 0 | 3,4 | 8,0 | 25 | 0,261 | sí |
| `mcomisiones_otras` | comisiones | monto ($) | 0 | 3,4 | 702 | 7.971 | 0,421 | sí |
| `cforex` | cambio de moneda | conteo | 0 | 78,7 | 0,0 | 4,0 | 0,428 | sí |
| `cforex_buy` | cambio de moneda | conteo | 0 | 94,2 | 0,0 | 2,0 | 0,479 | sí |
| `mforex_buy` | cambio de moneda | monto ($) | 0 | 94,2 | 0,0 | 1.174 | 0,479 | sí |
| `cforex_sell` | cambio de moneda | conteo | 0 | 82,9 | 0,0 | 4,0 | 0,444 | sí |
| `mforex_sell` | cambio de moneda | monto ($) | 0 | 82,9 | 0,0 | 10.909 | 0,444 | sí |
| `ctransferencias_recibidas` | transferencias | conteo | 0 | 44,4 | 1,0 | 12 | 0,416 | sí |
| `mtransferencias_recibidas` | transferencias | monto ($) | 0 | 44,4 | 2.346 | 712.598 | 0,413 | sí |
| `ctransferencias_emitidas` | transferencias | conteo | 0 | 62,9 | 0,0 | 9,0 | 0,360 | sí |
| `mtransferencias_emitidas` | transferencias | monto ($) | 0 | 62,9 | 0,0 | 252.777 | 0,361 | sí |
| `cextraccion_autoservicio` | canales | conteo | 0 | 45,3 | 1,0 | 20 | 0,304 | sí |
| `mextraccion_autoservicio` | canales | monto ($) | 0 | 45,3 | 2.698 | 78.591 | 0,304 | sí |
| `ccheques_depositados` | cheques | conteo | 0 | 94,1 | 0,0 | 4,0 | 0,481 | sí |
| `mcheques_depositados` | cheques | monto ($) | 0 | 94,1 | 0,0 | 144.788 | 0,481 | sí |
| `ccheques_emitidos` | cheques | conteo | 0 | 95,8 | 0,0 | 6,0 | 0,494 | sí |
| `mcheques_emitidos` | cheques | monto ($) | 0 | 95,8 | 0,0 | 112.132 | 0,494 | sí |
| `ccheques_depositados_rechazados` | cheques | conteo | 0 | 99,6 | 0,0 | 0,0 | 0,504 | sí |
| `mcheques_depositados_rechazados` | cheques | monto ($) | 0 | 99,6 | 0,0 | 0,0 | 0,504 | sí |
| `ccheques_emitidos_rechazados` | cheques | conteo | 0 | 99,7 | 0,0 | 0,0 | 0,508 | sí |
| `mcheques_emitidos_rechazados` | cheques | monto ($) | 0 | 99,7 | 0,0 | 0,0 | 0,508 | sí |
| `tcallcenter` | canales | categórica / indicador | 0 | 84,0 | 0,0 | 1,0 | 0,468 | sí |
| `ccallcenter_transacciones` | canales | conteo | 0 | 84,0 | 0,0 | 12 | 0,468 | sí |
| `thomebanking` | canales | categórica / indicador | 0 | 23,3 | 1,0 | 1,0 | 0,339 | sí |
| `chomebanking_transacciones` | canales | conteo | 0 | 45,1 | 1,0 | 20 | 0,324 | sí |
| `ccajas_transacciones` | canales | conteo | 0 | 69,0 | 0,0 | 1,0 | 0,441 | sí |
| `ccajas_consultas` | canales | conteo | 0 | 85,9 | 0,0 | 6,0 | 0,487 | sí |
| `ccajas_depositos` | canales | conteo | 0 | 88,4 | 0,0 | 5,0 | 0,474 | sí |
| `ccajas_extracciones` | canales | conteo | 0 | 79,5 | 0,0 | 6,0 | 0,441 | sí |
| `ccajas_otras` | canales | conteo | 0 | 95,1 | 0,0 | 4,0 | 0,506 | sí |
| `catm_trx` | canales | conteo | 0 | 53,2 | 0,0 | 17 | 0,331 | sí |
| `matm` | canales | monto ($) | 0 | 53,2 | 0,0 | 73.899 | 0,332 | sí |
| `catm_trx_other` | canales | conteo | 0 | 70,8 | 0,0 | 12 | 0,394 | sí |
| `matm_other` | canales | monto ($) | 0 | 70,8 | 0,0 | 31.671 | 0,394 | sí |
| `ctrx_quarter` | actividad | conteo | 0 | 0,8 | 102 | 394 | 0,195 | sí |
| `tmobile_app` | canales | categórica / indicador | 0 | 45,8 | 1,0 | 1,0 | 0,388 | sí |
| `cmobile_app_trx` | canales | conteo | 0 | 46,1 | 7,0 | 323 | 0,369 | sí |
| `Master_delinquency` | tarjeta de crédito (resumen Master) | categórica / indicador | 12,5 | 87,1 | 0,0 | 0,0 | 0,567 | sí |
| `Master_status` | tarjeta de crédito (resumen Master) | categórica / indicador | 12,5 | 87,2 | 0,0 | 0,0 | 0,569 | sí |
| `Master_mfinanciacion_limite` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 0,1 | 126.684 | 2,1 M | 0,400 | sí |
| `Master_Fvencimiento` | tarjeta de crédito (resumen Master) | días relativos | 12,5 | 0 | -1.065 | -150 | — | excluida del frame; usada por divf (FechaFeats) |
| `Master_Finiciomora` | tarjeta de crédito (resumen Master) | días relativos | 99,6 | 0 | 21 | 56 | — | excluida del frame; usada por divf (FechaFeats) |
| `Master_msaldototal` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 47,4 | 0,0 | 136.442 | 0,466 | sí |
| `Master_msaldopesos` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 47,9 | 0,0 | 122.001 | 0,468 | sí |
| `Master_msaldodolares` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 82,6 | 0,0 | 16.196 | 0,484 | sí |
| `Master_mconsumospesos` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 11,0 | 1.689 | 92.584 | 0,352 | sí |
| `Master_mconsumosdolares` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 35,5 | 0,0 | 797 | 0,471 | sí |
| `Master_mlimitecompra` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 0 | 140.760 | 2,3 M | 0,427 | sí |
| `Master_madelantopesos` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 39,5 | 0,0 | 0,0 | 0,504 | sí |
| `Master_madelantodolares` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 39,9 | 0,0 | 0,0 | 0,500 | sí |
| `Master_fultimo_cierre` | tarjeta de crédito (resumen Master) | días relativos | 12,7 | 0 | 5,0 | 26 | — | excluida |
| `Master_mpagado` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 81,3 | 0,0 | 24.644 | 0,486 | sí |
| `Master_mpagospesos` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 3,5 | -4.044 | 0,0 | 0,697 | sí |
| `Master_mpagosdolares` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 36,5 | 0,0 | 577 | 0,476 | sí |
| `Master_fechaalta` | tarjeta de crédito (resumen Master) | días relativos | 12,5 | 0 | 2.351 | 7.035 | — | excluida del frame; usada por divf (FechaFeats) |
| `Master_mconsumototal` | tarjeta de crédito (resumen Master) | monto ($) | 60,1 | 11,0 | 1.689 | 92.584 | 0,352 | sí |
| `Master_cconsumos` | tarjeta de crédito (resumen Master) | conteo | 60,1 | 11,0 | 2,0 | 27 | 0,350 | sí |
| `Master_cadelantosefectivo` | tarjeta de crédito (resumen Master) | conteo | 60,1 | 39,5 | 0,0 | 0,0 | 0,504 | sí |
| `Master_mpagominimo` | tarjeta de crédito (resumen Master) | monto ($) | 12,5 | 54,6 | 0,0 | 22.639 | 0,479 | sí |
| `Visa_delinquency` | tarjeta de crédito (resumen Visa) | categórica / indicador | 3,8 | 91,8 | 0,0 | 1,0 | 0,604 | sí |
| `Visa_status` | tarjeta de crédito (resumen Visa) | categórica / indicador | 3,8 | 95,8 | 0,0 | 0,0 | 0,572 | sí |
| `Visa_mfinanciacion_limite` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 0,1 | 177.358 | 1,9 M | 0,389 | sí |
| `Visa_Fvencimiento` | tarjeta de crédito (resumen Visa) | días relativos | 3,8 | 0 | -1.368 | -60 | — | excluida del frame; usada por divf (FechaFeats) |
| `Visa_Finiciomora` | tarjeta de crédito (resumen Visa) | días relativos | 95,6 | 3,8 | 0,0 | 50 | — | excluida del frame; usada por divf (FechaFeats) |
| `Visa_msaldototal` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 9,9 | 11.704 | 221.530 | 0,380 | sí |
| `Visa_msaldopesos` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 10,0 | 13.040 | 235.866 | 0,383 | sí |
| `Visa_msaldodolares` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 76,0 | 0,0 | 52.480 | 0,443 | sí |
| `Visa_mconsumospesos` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 6,4 | 6.954 | 129.783 | 0,286 | sí |
| `Visa_mconsumosdolares` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 43,6 | 0,0 | 1.083 | 0,362 | sí |
| `Visa_mlimitecompra` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 0 | 197.064 | 2,1 M | 0,419 | sí |
| `Visa_madelantopesos` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 85,8 | 0,0 | 0,0 | 0,500 | sí |
| `Visa_madelantodolares` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 86,5 | 0,0 | 0,0 | 0,500 | sí |
| `Visa_fultimo_cierre` | tarjeta de crédito (resumen Visa) | días relativos | 4,0 | 0 | 5,0 | 26 | — | excluida |
| `Visa_mpagado` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 71,1 | 0,0 | 89.295 | 0,464 | sí |
| `Visa_mpagospesos` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 2,4 | -12.996 | 0,0 | 0,755 | sí |
| `Visa_mpagosdolares` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 74,9 | 0,0 | 818 | 0,457 | sí |
| `Visa_fechaalta` | tarjeta de crédito (resumen Visa) | días relativos | 3,8 | 0 | 2.981 | 8.657 | — | excluida del frame; usada por divf (FechaFeats) |
| `Visa_mconsumototal` | tarjeta de crédito (resumen Visa) | monto ($) | 13,4 | 6,4 | 6.954 | 129.783 | 0,286 | sí |
| `Visa_cconsumos` | tarjeta de crédito (resumen Visa) | conteo | 13,4 | 6,3 | 6,0 | 51 | 0,267 | sí |
| `Visa_cadelantosefectivo` | tarjeta de crédito (resumen Visa) | conteo | 13,4 | 85,8 | 0,0 | 0,0 | 0,500 | sí |
| `Visa_mpagominimo` | tarjeta de crédito (resumen Visa) | monto ($) | 3,8 | 14,6 | 985 | 43.647 | 0,422 | sí |

## A.7 Las 15 variables más informativas solas (AUC univariado 2019)

| # | variable | AUC | lectura |
|---|---|---|---|
| 1 | `mcaja_ahorro` | 0,182 | menor valor → más baja |
| 2 | `ctrx_quarter` | 0,195 | menor valor → más baja |
| 3 | `mpasivos_margen` | 0,211 | menor valor → más baja |
| 4 | `ctarjeta_visa_transacciones` | 0,219 | menor valor → más baja |
| 5 | `mtarjeta_visa_consumo` | 0,220 | menor valor → más baja |
| 6 | `mcuentas_saldo` | 0,224 | menor valor → más baja |
| 7 | `Visa_mpagospesos` | 0,755 | mayor valor → más baja |
| 8 | `ctarjeta_debito_transacciones` | 0,259 | menor valor → más baja |
| 9 | `mautoservicio` | 0,260 | menor valor → más baja |
| 10 | `ccomisiones_otras` | 0,261 | menor valor → más baja |
| 11 | `Visa_cconsumos` | 0,267 | menor valor → más baja |
| 12 | `Visa_mconsumospesos` | 0,286 | menor valor → más baja |
| 13 | `Visa_mconsumototal` | 0,286 | menor valor → más baja |
| 14 | `mcuenta_corriente` | 0,296 | menor valor → más baja |
| 15 | `Master_mpagospesos` | 0,697 | mayor valor → más baja |

En el modelo, la importancia la encabezan `ctrx_quarter`, `mcaja_ahorro`, `mtarjeta_visa_consumo`, `Visa_status` y `ctarjeta_visa_transacciones`, con sus lags y su historia. La baja se anticipa por **caída de actividad y de saldos** y por **cierre o mora de las tarjetas**.

## A.8 Calidad y cambios de la fuente

- **Detección online** (sin mirar el futuro):
  - Variable rota: constante en el mes, o ≥ 90 % de ceros (o nulos) cuando la mediana histórica era ≤ 60 % (≤ 50 % para nulos).
  - Se anula (NA) en ese mes.
  - Archivo: `state/broken.json`.
- **Episodios:**
  - 201904: débitos automáticos de Visa.
  - 201905 y 201910: rentabilidad, márgenes y comisiones. En 201910 también descuentos y transacciones de home banking.
  - 202002: descuentos de tarjetas y cajeros.
  - 202006: 47 variables, entre ellas `active_quarter`, cajeros, cajas, call center y `mcuentas_saldo`.
- **Drift** (PSI > 0,25 contra los meses de entrenamiento):
  - Bajo hasta 202005 (0–14 variables por mes).
  - 48 variables en 202006, encabezadas por `ctrx_quarter`, `cpayroll_trx`, `mpayroll` y las transferencias.
- **Cuarentena (abril 2020):**
  - Las transacciones en caja de sucursal cayeron de 32 % de los clientes (201912) a 3,5 % (202004); las de cajero, de 48 % a 32 %.
  - Home banking se mantuvo estable en ~81 %.
  - Las salidas de abril cayeron a 0,14 % de los clientes.
- **Comisión de mantenimiento:** la mediana subió de $1.092 a $1.365 en 202001 y quedó congelada hasta 202006. Se cobra a ~28–33 % de los clientes.
