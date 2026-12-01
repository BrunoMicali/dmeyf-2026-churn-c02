# Reporte del mes 202006

- Modelo entregado: **reentrena** · clientes a contactar: **5,345** de 152,712
- Tiempo del ciclo: 211 s · variables rotas: 47 · con drift: 48 · cambio en la distribución del puntaje (PSI): 2.580

## Alertas

- 47 variables rotas o apagadas (se anulan): active_quarter, catm_trx, catm_trx_other, ccajas_consultas, ccajas_depositos, ccajas_extracciones, ccajas_otras, ccajas_transacciones, ccajeros_propios_descuentos, ccallcenter_transacciones
- adaptación: el retador con reentrenamiento se entrenó sin las 47 variables rotas del mes
- drift: 48 variables con PSI > 0.25 (top: ctrx_quarter, cpayroll_trx, mpayroll, ctransferencias_recibidas, ctransferencias_emitidas)
- la distribución de probabilidades cambió (PSI 2.58 contra el mes anterior)
- en 202004 el retador 'balance' ganó más que el campeón
- contingencia: 47 variables rotas (> 10); se entrega 'reentrena' (reentrenado sin ellas) en lugar de 'ensamble'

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

- 70% de los enviados ya lo había sido el mes anterior; correlación del riesgo con el mes anterior 0.89
