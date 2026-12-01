# Cómo se llegó al modelo final

Este documento cuenta el proceso completo: objetivo, reglas, datos, experimentos, decisiones, lo que se descartó o no se hizo, límites, limitaciones y resultado final. El detalle numérico de cada experimento está en los archivos que se citan, en especial en `exp19/experimentos.md`, la bitácora fechada.

**En una línea:** el pipeline entrega **divf** (LightGBM con historia del cliente y fechas relativas, miembros `base` + `baja12`), entrenado una vez con 2019. Envía al 3,5 % de la cartera de cada mes, completa con el mes anterior las variables rotas y entrega un respaldo reentrenado cuando esas variables pesan 10 % o más.

---

## 1. Objetivo y consigna

Construir un pipeline de producción que, mes a mes, elija a qué clientes de un banco enviar un estímulo de retención, para maximizar la ganancia.

| Requisito de la cátedra | Cómo se cumple |
|---|---|
| Entrada `input/<yyyymm>.csv` sin clase, un mes por vez | `churn.prod run` / `watch`; valida columnas, tipos, duplicados y archivo vacío; mueve lo procesado a `input_procesados/` |
| Salida `output/churn_<yyyymm>.csv` con `numero_de_cliente`, `probabilidad`, `enviar` | `write_output` en `churn/prod.py` |
| ≤ 15 minutos por mes | producción solo carga modelos y puntúa; el respaldo se entrena únicamente el mes en que se activa |
| Al menos 2 modelos o estrategias | campeón, retadores (H1, base simple), respaldo y políticas de K en sombra |
| Reporte de monitoreo acumulativo | reporte mensual + tablero comercial + tablero técnico |
| Ejecución con `uv` | `pyproject.toml` + `uv.lock`; lanzadores `uv run --frozen` |
| Repositorio en GitHub | este repositorio |

**Calendario.** Los modelos y las estrategias se definen **solo con 2019** (201901–201912). 202001–202006 se procesan como ejecución mensual simulada: el pipeline puede actualizarse o recalibrarse con cada mes, como en producción. En clase llegan 202007–202009, uno por vez.

**Métrica de negocio.** Ganancia = 1.072.500 por cada BAJA+2 contactada − 27.500 por cada contacto. Un acierto vale 39 envíos, así que conviene enviar si la probabilidad supera ~2,5 %. Estos valores vienen de la competencia 1 y **no se confirmaron con la cátedra**.

**Objetivos de trabajo** (definidos al inicio):
1. Maximizar la ganancia esperada en meses nuevos, no en un mes puntual.
2. Tolerar datos rotos o con drift sin desplomarse.
3. Evaluar cada mes con la verdad apenas se conoce (M−2) y avisar si el modelo se degrada.
4. Que cada decisión sea trazable: experimento, número y regla fijada antes de mirar el resultado.

---

## 2. Reglas de trabajo

| Regla | Detalle | Por qué |
|---|---|---|
| Datos de diseño | toda selección con 2019; 2020 es la ejecución simulada | regla de la consigna (aclarada en clase el 16/11) |
| Folds | predecir T ∈ {201907, 201908, 201909, 201910}; entrenar con BAJA+2 hasta T−2 y la BAJA+1 de T−1 | reproduce lo que se sabe en producción al predecir T |
| Métrica de comparación | **meseta**: ganancia media con K entre 2,5 % y 4,5 % de la cartera del mes; también la ganancia con K = 3,5 % | un K puntual es muy ruidoso |
| Regla de adopción | Δ ≥ 1,5 M/mes y gana ≥ 3 de 4 folds; confirmaciones con ≥ 1 M/mes | fijada antes de correr, contra comparaciones múltiples |
| Medición | distribución de ganancias con **20 semillas**, pareada semilla por semilla (IC 90 % bootstrap, P(semilla > ref)) y el **semillerío** (promedio de las semillas, que es lo que se entrega) | una semilla varía ~2,6 M de meseta por mes |
| Unidad de error | 1 BAJA+2 = 1,07 M; diferencias de 1–2 M/mes no se distinguen | resolución del problema |

**Cómo cambiaron las reglas** (y qué se rehízo):
- La meseta empezó como rango fijo de envíos (6–10 mil u 8–12 mil, según el script). El 14/11 se unificó en una banda relativa (`churn/utils.meseta_value`).
- Al principio se confirmaban decisiones con 2020. Desde el 16/11 rige "solo 2019" y se re-decidió lo que se había elegido mirando 2020 (ver §5.7).
- Hasta el 17/11 se usaban 3–10 semillas. Desde entonces, toda comparación usa 20 (confirmaciones con 30).

---

## 3. Datos

- Panel cliente × mes de un banco: entre 124 mil (201901) y 153 mil (202006) clientes por mes, 152 variables numéricas, ~1 BAJA+2 cada 200 clientes.
- **Clases recalculadas por presencia**: BAJA+1 en M = está en M y no en M+1; BAJA+2 en M = está en M+1 y no en M+2 (el objetivo); CONTINUA = está en M+2. La BAJA+2 de M se conoce recién en M+2.
- **Meses rotos** (variables constantes o casi todo en cero): 201904, 201905, 201910, 202002 y 202006. 202006 es el peor: 53 variables rotas contando derivadas, ~43 % de la importancia del modelo.
- **Calidad mes a mes** (`exp19/calidad_variables.md`): transferencias recibidas valen 0 hasta 201905 porque no existían; homebanking cambia de escala tres veces; `fultimo_cierre` invierte el signo en 201904 y 202006; `mfinanciacion_limite` tiene un error de escala en 201904. Hay cambios reales que el modelo debe ver: tope de compra de dólares desde 201911 y caída de cajas en la cuarentena.
- **Cuarentena** (abril 2020): en 202002 (bajas de abril) la tasa cae a un tercio. Es imprevisible con datos de 2019.
- Variables "de fecha" (`Finiciomora`, `Fvencimiento`, `fechaalta`, `fultimo_cierre`): en realidad vienen en días relativos. Se habían excluido por el nombre; recuperarlas fue una de las mejoras grandes.

---

## 4. Cronología del desarrollo

### 4.1 Punto de partida: la competencia 1
`pipeline/`, `correr.py`, `README_competencia01.md`. Ensamble de tres miembros (`base` = BAJA+2, `baja12` = BAJA+1 ∪ BAJA+2, `baja1` = BAJA+1), promedio de rankings, lags y deltas 1–2, undersampling de CONTINUA al 10 %.

### 4.2 Exploración con la base completa de la competencia 2 (antes de la regla de 2019)
`ladder_c02/escalera.md`, `eda_c02/`, `quality_c02/`, `consistencia_c02/`, `seasonality_c02/`, `regimen_c02.md`.
- Base completa 201901–202108 y 8 folds pospandemia (202010–202105). Una "escalera" aditiva: un paso se aceptaba con > 3 M y ≥ 6/8 folds.
- Aceptados: lag/delta 1 (+13,8), lag/delta 2 (+5,1), ensamble de 3 miembros (+5,1), especialista de margen con historia (+4,2).
- Descartados: variables de dominio, montos en percentil, IPC, filtro por PSI, banderas de consistencia, quitar bajas falsas, canaritos, selección de variables por importancia, 50 semillas vs 10.
- **Esta fase usó datos de 2020–2021, que la regla final no permite.** Lo que sobrevivió de acá (historia del cliente y ensamble) se volvió a medir con 2019 (§5).

### 4.3 Pipeline productivo, versiones 1 y 2
- **v1** (`config/prod_v1_reentrena.yaml`): reentrena H1 cada mes con los 3 últimos meses.
- **v2** (`config/prod3.yaml`): dos pipelines, como propone la cátedra. Un catálogo de modelos congelados entrenado una vez con 2019 y una producción que solo carga, puntúa, decide, evalúa y monitorea. En 201912–202004 el ensamble v2 dio 850,2 M contra 789,0 M de la v1.

### 4.4 Experimentos 2019 contra H1 (12–14/11)
H1 = historia del cliente (lags 1–2 + forma de 6 meses de 30 variables clave). Detalle en `exp19/experimentos.md`.
- Variables nuevas: balance activo/pasivo +1,0 (3/4), perfiles k-means +1,5 (3/4), velocidad −0,35. Ninguna pasa con claridad.
- Especialista para clientes con sueldo: +0,5 a +1,0. No pasa.
- Reglas de K: multiplicador de K0, corrección por la tasa de BAJA+1, umbral por segmento. La fracción fija de la cartera resultó la más estable.
- Transformaciones: IPC −3,4, percentil mensual −4,4, regularización fuerte −11,2. Todas 0/4.
- Estado de las tarjetas: los clientes en cierre ya están arriba del ranking; no hay margen.

### 4.5 divf, el nuevo campeón (14/11)
- FECHAS (las 6 variables de días + mora + 8 eventos "pasó a cero"): +3,3, 4/4.
- DIV (127 hojas, lr 0,03, min_data 300, ff 0,5, bf 0,8): +4,0, 4/4, y menos correlación con H1.
- **divf = H1 + FECHAS + DIV: +6,1 M/mes, 4/4**. Solo supera a cualquier mezcla con otros modelos (1.017 vs 990 M del ensamble anterior en 4 meses).

### 4.6 Robustez ante variables rotas (14–16/11)
- Estrés v1, v2 y v3: se rompen 15, 30 o 50 variables al azar o las más importantes, y el patrón real de 202006, en folds 2019.
- Hallazgos: el daño depende del **peso** de las variables rotas en el modelo, no de cuántas son. Dejarlas en NA es lo peor. El respaldo con la ventana larga del catálogo le gana al de 3 meses. Una rotura en el mes anterior (solo lags) cuesta ~5 M y no justifica contingencia. El drift por escala no daña al modelo congelado.
- Umbral de contingencia: el cruce entre congelado y respaldo está cerca de 9 % de peso → **10 %**.
- Derivadas: si se rompe un componente, también se dan por rotas sus derivadas.

### 4.7 Hallazgo de los miembros (16/11)
Recalculando con puntajes ya guardados, **sacar el miembro `baja1`** gana en todos los modelos y en 4/4 meses: +10 a +15 M/mes. `baja1` empuja al tope a clientes que se van el mes siguiente: no son BAJA+2 y no se cobran. Es el efecto más grande después de divf.

### 4.8 Regla "solo 2019" (16/11) y revisión
Se revisaron las decisiones tomadas mirando 2020:
- Miembro BAJA+3 y puntaje histórico: habían pasado en 2019 y se descartaron por 2020. Se volvieron a medir sobre divf en la nube.
- Catálogo congelado vs reentrenar: la degradación se había medido en 2020. Se re-decidió en 2019 con ventana móvil, creciente y congelada.
- Etapa 2020 de la nube: pasó a ser solo informativa.

### 4.9 Revisión externa y preparación (17/11)
Una revisión externa (Gemini) sumó variantes: BAJA+3 sobre divf, descomposición por timing, mezcla de políticas de actualización y K modulado por la tasa de BAJA+1, que quedó en sombra. Se migró a `uv` y se agregó el chequeo del archivo de entrada.

### 4.10 Corrida en la nube (29/11–1/12)
Google Cloud, VM de 12 núcleos, ~40 h, 7 etapas, todo con 20 semillas en folds 2019. Resultados en `resultados_nube/` y en §5.

### 4.11 Versión final (1/12)
- Producción completa con el mes anterior las variables rotas en los modelos congelados (`adapt.arrastrar_rotas`).
- Se confirma la ventana larga del catálogo.

---

## 5. Decisiones y evidencia

Δ = ganancia por mes del semillerío contra la referencia, folds 2019, salvo que se indique otra cosa.

| # | Decisión | Evidencia | Alternativas descartadas |
|---|---|---|---|
| 5.1 | Historia del cliente (lags 1–2, forma de 6 meses) | base simple sin historia 930 M vs H1 1.020 M (4 meses, 20 semillas) | velocidad −0,35; puntaje histórico +0,1 |
| 5.2 | Fechas relativas, mora y "pasó a cero" | FECHAS +3,3 (4/4); sacarlas resta −3,9 (etapa 7) | excluirlas por el nombre |
| 5.3 | Árboles grandes (parámetros DIV) | DIV +4,0 (4/4); divf +6,1 (4/4) | extra trees −5,6; regularización fuerte −11,2 |
| 5.4 | Optuna no cambia los parámetros | 80 pruebas; las 3 mejores confirmadas con 30 semillas: cada semilla mejora, pero el semillerío pierde −0,5 a −0,9 (1/4) | — |
| 5.5 | Miembros `base` + `baja12` | sacar `baja1`: +10 a +15 en 6 modelos, 4/4; volver a meterlo: −11,5 (0/4) | BAJA+3 −3,4; timing +0,75 |
| 5.6 | Un solo modelo, sin ensamble con otros | divf solo 1.017 M vs mezclas 996–1.007 M | perfiles, balance, DIV, FECHAS como miembros |
| 5.7 | Ventana larga (todo 2019) y catálogo congelado | creciente vs móvil 3 meses: +12,5 M por semilla en 4 meses (IC +9,8 a +15,4), 20/20 semillas; congelado de 3 meses −3,3 (0/4) | reentrenar cada mes de 2020: no entra en 15 min (§7) |
| 5.8 | Sin normalizar montos | z −5,9, escala −1,6, IPC −3,4, percentil −4,4; tampoco ayuda al congelado | — |
| 5.9 | Sin selección de variables | ningún bloque de 23 resta ≥ 1,5 (mejores: sin pagos +1,1, sin débito/autoservicio +0,8) | algoritmo genético: no se corre porque nada resta |
| 5.10 | K = 3,5 % de la cartera | fracción fija gana; meseta plana entre 3 % y 3,75 % | 1,25·K0, K óptimo de M−2, Platt, umbral por segmento |
| 5.11 | Rotas → valor del mes anterior | NA siempre lo peor (−3 a −32 vs respaldo); el mes anterior recupera 5–28 M/mes | interpolar, sacar rentabilidad, promedio con respaldo (dentro del ruido) |
| 5.12 | Respaldo si las rotas pesan ≥ 10 % | estrés v2: cruce ~9 %; con roturas fuertes el respaldo le gana al mes anterior por 4–7 M | contar variables (> 10): el daño depende del peso |
| 5.13 | Sin peso extra a los positivos | scale_pos_weight 2 y 4: −0,6 y −0,7, y descalibra | — |

---

## 6. Qué se probó y no funcionó

| Idea | Resultado | Archivo |
|---|---|---|
| Variables de dominio, balance, perfiles, velocidad | 0 a +1,5, sin pasar la regla | `exp19/experimentos.md` A |
| Especialista para clientes con sueldo | +0,5 a +1,0 | idem B |
| Ratios contra la propia historia, cierres de resumen | +1,1 y +1,0 | `resultados_nube/exp_nube/` |
| Historia del puntaje (lags del riesgo) | +0,1 | idem |
| Descartar BAJA+1 confusas o inactivas como negativos (idea de un compañero) | +0,3 a +0,8 | idem |
| Sacar CONTINUA que se van al tercer mes, BAJA+3 fuera, bajas que reaparecen | −0,4 a +0,6 | idem |
| Correcciones de calidad (transferencias NA, homebanking en percentil, interpolar meses rotos) | +0,2 a +0,6 | idem |
| Normalización mensual (IPC, percentil, escala, z) | todas restan | idem y `exp19/` |
| Optuna | el semillerío pierde | `resultados_nube/exp_nube/optuna_DIVF.md`, `exp_nube_conf/` |
| Filtrar variables por PSI, canaritos, selección por importancia | restan | `ladder_c02/escalera.md` |
| Modelo robusto (enmascarar variables al azar al entrenar) | igual o peor que el congelado | `exp19/experimentos.md` estrés |
| Peso a los positivos | resta y descalibra | idem |

---

## 7. Qué no se hizo y por qué

| Omisión | Motivo |
|---|---|
| Target ordinal o multiclase | el ensamble de miembros ya captura casi todo |
| Modelos de uplift | no hay datos de a quién se estimuló |
| Pesos por valor del cliente | la ganancia por BAJA+2 es fija |
| Algoritmo genético de selección | regla fijada antes: solo si algún bloque restaba; ninguno resta |
| Reentrenar cada mes de 2020 con ventana creciente | 12+ meses y 10 semillas tardan ~35 min con 4 núcleos, por encima de 15 min. No se midió si le gana al congelado. |
| Confirmación de la ventana creciente con 30 semillas | la VM se borró antes; la distribución de 20 semillas ya era concluyente (20/20 semillas) |
| K modulado por la tasa de BAJA+1 | 2019 no tiene shocks para elegirlo, y el sensor llega con un mes de atraso: queda en sombra |
| Otros algoritmos (redes, XGBoost, CatBoost) | los cambios que rinden son de datos y de objetivo, no de algoritmo; no hubo tiempo de cómputo para compararlos con 20 semillas |
| Rescalado automático por potencias de 10 o reflejo de signos | riesgo de borrar cambios reales; las correcciones puntuales se probaron como variantes |
| Código original de un compañero | no se incluye en el repositorio: es trabajo de otra persona |

---

## 8. Límites

- **Tiempo:** ≤ 15 min por mes, medidos desde que llega el archivo. Por eso producción no entrena, salvo el respaldo de 5 semillas el mes de contingencia.
- **Datos:** 12 meses de 2019 etiquetados para diseñar y solo 4 folds para comparar.
- **Cómputo:** la experimentación local corrió en una VM de 2 núcleos y 3–4 GB. Lo pesado (20 semillas, Optuna, estrés, grupos) corrió en Google Cloud con crédito de prueba.
- **Entorno de entrega:** Windows con `uv`; los tiempos finales se miden ahí.

## 9. Limitaciones y amenazas a la validez

1. **Comparaciones múltiples:** se evaluaron decenas de variantes sobre los mismos 4 folds. Lo mitigan la regla fijada antes, los meses ganados y las 20 semillas, pero algún ganador chico puede ser azar.
2. **Resolución:** diferencias de 1–2 M/mes equivalen a 1–2 clientes y no se distinguen.
3. **Contaminación de 2020:** la exploración inicial (§4.2) y algunas decisiones de arquitectura se tomaron viendo 2020–2021. Lo que importa (modelo, miembros, ventana, K, umbral) se re-decidió con 2019.
4. **Estrés simulado:** las roturas del estrés son artificiales. La regla para 202006 se confirma recién con su clase, que llega en clase.
5. **Calibración:** en 2020 la probabilidad promete de más; la ganancia esperada que muestra el tablero sobrestima.
6. **Supuestos de negocio:** ganancia y costo sin confirmar con la cátedra.
7. **Cuarentena:** ningún modelo entrenado con 2019 anticipa la caída de bajas de abril 2020. La fracción fija de K limita el daño, pero no lo evita.
8. **Tiempos:** medidos en Linux; falta la medición final en Windows.

---

## 10. Resultado final

`churn_pipeline/config/prod.yaml`:
- Campeón `divf`: 10 semillas, miembros `[base, baja12]`, lags 1–2, forma de 6 meses de 30 variables, fechas relativas.
  Parámetros: 127 hojas, lr 0,03, 275 árboles, min_data 300, ff 0,5, bf 0,8, undersampling 10 %.
- Catálogo: BAJA+2 de 201903–201910 + BAJA+1 de 201911; se entrena una vez.
- K = 3,5 % de la cartera.
- Variables rotas: valor del mes anterior; respaldo `respaldo_divf` si pesan ≥ 10 %.
- Retadores: H1 y un modelo base simple. Políticas de K en sombra.

Distribución con 20 semillas (meseta del semillerío, M$):

| Modelo | 2019 (201907–201910) | 2020 (201911–202004, informativo) |
|---|---|---|
| base simple (solo variables del mes) | 930 | 1.090 |
| H1 (historia del cliente) | 1.020 | 1.204 |
| **divf (final)** | **1.054** | **1.271** |

divf gana los 10 meses. El desvío por semilla es de ~6 M en 4 meses.

---

## 11. Pendientes

- Correr `windows\prueba_completa_2020.bat` en Windows: tiempos por mes y contingencia en 202006.
- Confirmar con la cátedra los parámetros de negocio.
- Con la clase de 202005–202006, verificar la contingencia y la degradación.

## 12. Dónde está cada cosa

| Tema | Archivo |
|---|---|
| Bitácora de experimentos 2019 | `exp19/experimentos.md` |
| Calidad de variables | `exp19/calidad_variables.md`, `exp19/variables_rotas_por_mes.csv` |
| Corrida en la nube | `resultados_nube/` (etapa 1: `exp_nube/`; Optuna: `exp_nube/optuna_DIVF.md`; confirmación: `exp_nube_conf/`; distribución: `exp_dist/`; estrés: `exp_estres/`; grupos: `exp_grupos/`) |
| Exploración con la base completa | `ladder_c02/escalera.md`, `eda_c02/`, `quality_c02/`, `consistencia_c02/`, `seasonality_c02/` |
| Estrategias de K y combinaciones | `exp20/estrategias.md` |
| Operación del pipeline | `churn_pipeline/README_PRODUCCION.md` |
| Auditoría (cumplimiento, riesgos, verificación) | `churn_pipeline/INFORME_AUDITORIA.md` |
| Base de datos | `churn_pipeline/ANEXO_BASE_DATOS.md` |
