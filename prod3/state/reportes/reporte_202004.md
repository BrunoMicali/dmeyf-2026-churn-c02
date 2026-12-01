# Reporte del mes 202004

- Modelo entregado: **ensamble** · clientes a contactar: **5,209** de 148,831
- Tiempo del ciclo: 225 s · variables rotas: 0 · con drift: 3 · cambio en la distribución del puntaje (PSI): 0.020

## Alertas

- en 202002 el retador 'baja3' ganó más que el campeón
- la ganancia real del campeón cayó a 0 M (mediana previa 259 M)
- eficiencia real 0% de la ganancia óptima en 202002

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

- 74% de los enviados ya lo había sido el mes anterior; correlación del riesgo con el mes anterior 0.89
