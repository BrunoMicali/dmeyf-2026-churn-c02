# Modelo para la competencia 02 (DMEyF 2026)

Pipeline del mejor modelo que obtuvimos en la competencia 01 (churn bancario, BAJA+2), listo para correr con los datos de la competencia 02. Pasa del CSV crudo al archivo de entrega en un solo comando, y tiene un modo de validación que repite exactamente la estructura de la entrega sobre un mes con clase conocida.

## Uso rápido

```
pip install -r requirements.txt
python correr.py                                  # puntúa el último mes del CSV y escribe la entrega
python correr.py --validar 202106                 # mide el pipeline completo en un mes con clase conocida
python correr.py --rapido                         # prueba de humo (pocas semillas y rondas)
```

- El CSV crudo se busca en `../competencia_02_crudo.csv` (al lado de esta carpeta). Otra ruta: `--csv RUTA` o la variable `DMEYF_CSV`.
- El mes a puntuar es el último del CSV; para otro: `DMEYF_MES_PRED=AAAAMM`.
- Todo lo ajustable está en `config.py`. Cada paso es reanudable: si se corta, al volver a correr sigue desde donde quedó.
- La entrega queda en `salida/<mes>/entrega_<mes>_k<K>.csv` (un `numero_de_cliente` por línea, sin encabezado).

## Qué hace (pasos)

| Paso | Módulo | Qué produce |
|---|---|---|
| datos | `pipeline/datos.py` | `base.parquet` con `clase_ternaria`, calculada solo con los meses hasta el mes a puntuar (sin fuga en validación) |
| diagnostico | `pipeline/diagnostico.py` | `diagnostico_regimen.csv` (tasa de BAJA+2 por segmento y mes; detecta cambios de régimen) y `diagnostico_deriva.csv` (PSI por variable) |
| variables | `pipeline/variables.py` | `fe/fe_<mes>.parquet`: variables crudas + dominio + deltas a 1 y 2 meses (SQL en DuckDB, un mes por vez) |
| ensamble | `pipeline/ensamble.py` | 3 miembros LightGBM x 20 semillas; `ensamble.npz` (promedio de rangos y probabilidad calibrada del miembro base) |
| emanuel | `pipeline/emanuel.py` | modelo de Emanuel Valdez completo y sin especialista, 10 semillas cada uno; `emanuel.npz` |
| mezcla | `pipeline/mezcla.py` | puntaje final, corte K, `entrega_<mes>_k<K>.csv`, `ranking_<mes>.csv`, `mezcla.json` |
| evaluar | `pipeline/diagnostico.py` | solo con `--validar`: ganancia real de la lista, meseta, curva por K y aciertos por segmento (`validacion.json`) |

### El modelo
1. **Nuestro ensamble** (port del pipeline de la competencia 01): tres LightGBM binarios, promedio de rangos.
   - `base`: positivo BAJA+2. `baja12_r`: positivo BAJA+1 o BAJA+2. `baja1_r`: positivo BAJA+1. Los dos últimos suman el mes intermedio (mes a puntuar - 1), donde solo se conoce BAJA+1.
   - Entrena con los 3 últimos meses con BAJA+2 conocida (`N_MESES_ENTRENA`), nunca con un mes sin historia (sin lags).
   - 461 variables: crudas, 13 de dominio, deltas a 1 y 2 meses, 4 proporciones. Excluye las fechas de calendario y `n_meses_visto`.
   - Hiperparámetros de la optimización de C01 (lr 0,017, 29 hojas, 275 rondas, submuestreo de negativos 10 %).
2. **Modelo de Emanuel Valdez** (`pipeline/emanuel_codigo/`, su código sin cambios; ver `ORIGEN.md`): multiclase con sus variables (montos a percentil por mes, lags, deltas, razones, ventanas), especialista de deudores entrenado con el último mes con clase y segunda etapa sobre la franja dudosa. Se corre dos veces: completo y con el especialista apagado.
3. **Mezcla**: `puntaje = 0,8 x ensamble + 0,2 x Emanuel + 0,25 x (Emanuel - Emanuel sin especialista)`, el último término solo para deudores (`internet >= 1`). Todos son promedios de rangos en [0, 1].
4. **Corte**: `K = 1,5 x K0`, con K0 = clientes cuya probabilidad calibrada del miembro base supera 0,025 (el punto de equilibrio de la ganancia). Se acota a `K_RANGO`.

## Por qué así (evidencia de la competencia 01)
Folds: A = clase 202103-04 -> valida 202106; B = 202103-05 -> 202106; C = 202103 -> 202105; D = solo 202104 -> 202106. Diferencias en millones con IC95 de bootstrap pareado por cliente.

| Decisión | Evidencia |
|---|---|
| No entrenar con meses sin historia | Sacar 202103 mejoró el ensamble +13,9 [+7,9; +21,3] en B y +16,1 en junio con dos meses |
| K = 1,5 x K0 en lugar de K fijo | En los folds fieles (A, C, D) sumó 56 M contra K = 10.750; el K óptimo cambia con el mes (13-16 mil en junio, 9 mil en mayo) |
| Sumar 20 % del modelo de Emanuel | +17,0 en B y +10,6 en C sin perder en A ni D |
| Sumar 0,25 x efecto del especialista | Con lo anterior: +20,1 (A), +23,9 (D), +46,5 (B sin marzo), -0,8 (C) contra la entrega de C01 |
| Lista completa vs la entrega de C01 | Con su propio K: +40,7 (A), +35,0 (D), +53,0 (B sin marzo), +4,0 (C); positiva en los cuatro folds |
| Especialista de deudores | En el modelo de Emanuel es la pieza que más pesa: sacarlo cuesta 15-26 M en junio y 10 M en mayo |
| No copiar la receta de Emanuel sobre nuestras variables | Con nuestras variables, su receta (más capacidad, multiclase) empeora: 399,0 vs 420,8 del ensamble en B |
| Excluir `n_meses_visto` | En C01 no movía la ganancia (±1 M); con un archivo más largo deriva (cuenta meses desde el inicio) |

Detalle completo: `informe_revision_completa_DMEyF_C01.md` (revisión del 28/10/2026).

## Antes de entregar en la competencia 02 (lista de control)
1. **Reglamento**: confirmar ganancia por acierto y por error (`GAN_TP`, `GAN_FP`) y el rango de registros permitido (`K_RANGO`).
2. **Datos**: mismas columnas que C01 (`numero_de_cliente`, `foto_mes`, `internet`, `cprestamos_personales`, tarjetas Visa/Master...). Si cambian nombres, ajustar `variables.py` (bloque de dominio) y el código de Emanuel.
3. **Validar primero**: `python correr.py --validar M` con M = último mes con clase conocida en el CSV (hace falta M+2). Comparar en `validacion.json` la ganancia de `final` contra `solo_ensamble` y `solo_emanuel`. Si la mezcla no gana, revisar `PESO_EMANUEL` y `LAMBDA_ESPECIALISTA`.
4. **Régimen**: mirar `diagnostico_regimen.csv`. Los segmentos con `z` alto cambiaron en el último mes con clase (en C01, préstamos personales y `internet`). El especialista apuesta a que ese cambio sigue; si el cambio es en otro segmento, conviene un especialista para ese segmento.
5. **Constantes de C01 en el código de Emanuel** (no se tocaron, revisar si los datos son otros): `ROTAS` (ccajas_depositos rota en 202105), `PERCENTIL_CERO_FIJO` (14 montos elegidos por la deriva de C01), `VARIABLES_2` (25 variables de la segunda etapa elegidas con mayo-junio de C01).
6. **Meses de entrenamiento**: con más historia, se puede probar `N_MESES_ENTRENA` = 4 a 6 con `--validar`; el valor 3 es el validado en C01.
7. **Memoria y tiempo** (PC i7-13620H, 16 GB, datos de C01 ~165 mil clientes por mes): datos 1 min, diagnóstico 2 min, variables 1 min, ensamble ~20 min, Emanuel ~90 min (20 corridas de ~4,5 min), mezcla segundos; unas 2 horas en total. El modelo de Emanuel carga solo 7 meses crudos y usa float32 (pico estimado de 10 GB); con muchos más clientes por mes puede no entrar: bajar `EMANUEL_MESES_ATRAS` no alcanza porque su modelo necesita esos meses; en ese caso, correrlo en una máquina con más memoria.

## Verificación con los datos de la competencia 01 (28/10/2026)
Resultados en `salida_prueba_c01/` (corridas en la PC: i7-13620H, 16 GB).

**Modo entrega (puntúa 202108, configuración completa, 2 h en total):**
- Ensamble entrenado con 202104-202106; K0 = 8.821 -> K = 13.232; 1.972 deudores en la lista.
- La lista coincide en 98,9 % (13.082 de 13.232) con la lista final validada a mano en la revisión, a igual K.
- Correlación de rangos con las versiones validadas: ensamble 0,9996; Emanuel completo 0,9972; Emanuel sin especialista 0,997.
- La diferencia de K (13.232 contra 13.665 de la revisión) viene de K0: sin `n_meses_visto`, la probabilidad calibrada del miembro base cambia levemente.

**Modo validación (`--validar 202106`, datos cortados en junio, 10 semillas del ensamble y 3 de Emanuel, 27 min):**

| Lista | Ganancia con K elegido (12.676) | Meseta 9.500-12.500 | Aciertos |
|---|---|---|---|
| Final (mezcla completa) | 476,4 | 461,6 | 750 |
| Solo nuestro ensamble | 462,1 | 442,1 | 737 |
| Ensamble + 20 % Emanuel, sin efecto del especialista | 457,7 | 443,1 | 733 |
| Solo Emanuel | 426,9 | 416,6 | 705 |

- La entrega real de C01 (ensamble con marzo, K = 10.750) habría ganado ~427-445 M en este mismo mes según los folds de la revisión.
- En la validación el ensamble entrena solo con 202104 (el archivo empieza en 202103, que no tiene historia).

## Limitaciones conocidas
- La parte del especialista rinde cuando los deudores se van más de lo que espera el modelo general (junio de 2021) y pierde cuando no (mayo). Es una apuesta a que el régimen reciente continúa.
- Los pesos 0,2 / 0,25 y el factor 1,5 se eligieron con los mismos folds de C01 (grilla chica; el promedio junio-mayo es estable entre 12 y 15 M para pesos vecinos).
- El modo validación corta los datos en el mes validado: en un archivo corto (como C01) el ensamble entrena con menos meses que en la entrega.
- Los resultados no son bit a bit iguales a los de C01: cambia el orden de variables (sin `n_meses_visto` ni los bloques que no se usaban) y el muestreo depende de la versión de DuckDB.

## Créditos
- Ensamble y validación: Bruno Micali Dejter (con Claude), competencia 01, DMEyF 2026 (UBA).
- Modelo "Tips Ale Bolaño" con el FE histórico de la cátedra: Emmanuel Valdez, https://github.com/emavaldez/primeracompetencia.
