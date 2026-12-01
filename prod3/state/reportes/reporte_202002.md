# Reporte del mes 202002

- Modelo entregado: **ensamble** · clientes a contactar: **5,116** de 146,184
- Tiempo del ciclo: 217 s · variables rotas: 6 · con drift: 9 · cambio en la distribución del puntaje (PSI): 0.008

## Alertas

- 6 variables rotas o apagadas (se anulan): ccajeros_propios_descuentos, ctarjeta_master_descuentos, ctarjeta_visa_descuentos, mcajeros_propios_descuentos, mtarjeta_master_descuentos, mtarjeta_visa_descuentos
- adaptación: el retador con reentrenamiento se entrenó sin las 6 variables rotas del mes
- en 201912 el retador 'baja3' ganó más que el campeón

## Último resultado real (202004, conocido ahora)

| modelo | ganancia (M) | óptima (M) | eficiencia | cobertura | precisión | AUC |
|---|---|---|---|---|---|---|
| divf | 191.2 | 196.0 | 98% | 58% | 5.8% | 0.936 |
| balance | 189.0 | 192.3 | 98% | 58% | 5.8% | 0.933 |
| campeon | 184.6 | 186.9 | 99% | 57% | 5.7% | 0.932 |
| ensamble (entregado) | 183.5 | 187.3 | 98% | 57% | 5.7% | 0.932 |
| perfiles | 180.2 | 180.9 | 100% | 56% | 5.6% | 0.931 |
| reentrena | 180.2 | 184.7 | 98% | 56% | 5.6% | 0.933 |
| baja3 | 176.9 | 182.5 | 97% | 56% | 5.6% | 0.931 |
| base_simple | 142.8 | 151.6 | 94% | 50% | 5.0% | 0.926 |

## Evaluación temprana (202005)

- BAJA+1 entre los enviados: 351 de 527 (67%), lift 19.0

## Estabilidad

- 71% de los enviados ya lo había sido el mes anterior; correlación del riesgo con el mes anterior 0.92
