---
titulo: Informe de auditoría — pipeline productivo de churn (DMEyF 2026, Competencia 2)
version: 2
fecha: 2026-11-14
autor_humano: Bruno Micali Dejter
redactado_por: asistente de IA (Claude), a partir del trabajo hecho entre el 2026-11-11 y el 2026-11-14
alcance: diseño, experimentos, decisiones, resultados y estado del pipeline productivo y sus tableros
cambios_desde_v1: |
  - Nuevo campeón `divf` (H1 + fechas relativas/mora/"pasó a cero" + árboles grandes), reemplaza al ensamble de 4 modelos.
  - Prueba de estrés de variables rotas (2019); la contingencia pasa a un criterio por peso de importancia (≥ 15 %).
  - Nuevos experimentos: FECHAS, DIV, DIVF, ET (extra_trees), estado de tarjetas (tabulación).
  - Configuración de entrega simplificada: campeón divf + 3 retadores.
idioma: es
unidades: "ganancias en millones de pesos (M); meses en formato yyyymm"
carpeta_raiz: "<carpeta del repositorio>"
codigo: "churn_pipeline/"
convenciones_de_lectura: |
  [HECHO] = medido y verificable en el archivo indicado.
  [DECISIÓN] = elección tomada, con la evidencia que la respalda.
  [SUPUESTO] = no verificado; requiere confirmación externa.
  [RIESGO] = debilidad conocida o amenaza a la validez.
---

# 0. Resumen ejecutivo

1. **Objetivo:** un pipeline productivo que, por cada `input/<yyyymm>.csv` (sin clase), entregue `output/churn_<yyyymm>.csv` con `numero_de_cliente`, `probabilidad` y `enviar`.
   - Tiempo: ≤ 15 minutos por mes.
   - Datos para definir modelos y estrategias: solo 201901–201912.
   - Además: al menos dos modelos o estrategias, un reporte acumulativo y un repo en GitHub.
2. **Arquitectura:** dos pipelines.
   - **Entrenamiento offline** (`python -m churn.prod entrenar`): catálogo de modelos congelados, entrenados una vez con 2019.
   - **Producción** (`run` / `watch`): carga los modelos, puntúa, decide el K, evalúa M−2 y monitorea.
3. **Entrega actual** (`config/prod.yaml`):
   - **Campeón `divf`:** LightGBM de 3 miembros (BAJA+2; BAJA+1 o BAJA+2; BAJA+1), 10 semillas, entrenado con la BAJA+2 de 201903–201910 y la BAJA+1 de 201911.
   - **K = 3,5 % de la cartera.**
   - **Retadores:** `campeon` (H1, el campeón anterior), `base_simple` y `reentrena` (H1 reentrenado cada mes sin variables rotas, que es también el respaldo).
   - **Contingencia:** si las variables rotas del mes pesan ≥ 15 % de la importancia del modelo, se entrega `reentrena`.
4. **Resultados con el catálogo congelado** (prueba 201912–202004, ganancia real; [HECHO] `prod3/state/results.parquet`):

   | Modelo | Ganancia | Óptimo con su ranking |
   |---|---|---|
   | **divf** | **898,6 M** | 963,7 M |
   | Ensamble anterior | 850,2 M | 910,7 M |
   | v1 (H1 reentrenado, 1,25·K0) | 789,0 M | — |

   divf gana los 5 meses.
5. **Hallazgos centrales:**
   - Lo que mejoró la ganancia fue la regla de K (fracción fija), entrenar con más historia, recuperar 6 variables mal excluidas ("fechas" que en realidad son días relativos) y árboles más grandes.
   - Las variables agregadas (balance, perfiles, BAJA+3, puntaje histórico, velocidad) y las transformaciones (IPC, percentil) quedaron en ±2 M o en pérdida.
   - Las pérdidas grandes de 202002–202003 vienen de la cuarentena de abril de 2020 y no eran previsibles con datos de 2019.
6. **Pendientes críticos:**
   - Corrida limpia y medición de tiempos en la notebook Windows (`produccion/`).
   - Confirmar con la cátedra los parámetros de negocio y si se permite reentrenar con 2020.
   - Repo de GitHub.
   - Confirmar la contingencia con las etiquetas reales de 202006.

---

# 1. Consigna y cumplimiento

| Ítem | Requisito | Estado |
|---|---|---|
| Datos para definir | Solo 201901–201912 | Catálogo entrenado con 201903–201910 + BAJA+1 de 201911. Modelo, K y umbral de contingencia elegidos con folds 2019. Ver [RIESGO R1] |
| Entrada | `input/<yyyymm>.csv` sin clase, cada archivo una sola vez | `state/registry.json`, `run`/`watch` |
| Salida | `numero_de_cliente`, `probabilidad`, `enviar` (+ opcionales) | `churn/prod.py::write_output` |
| Modelos | ≥ 2 modelos o estrategias, una recomendación por cliente | Campeón + 3 retadores + políticas de K en sombra |
| Tiempo | ≤ 15 min por mes | VM de 2 núcleos: 210–245 s por mes con el catálogo anterior. **Falta medir con divf en Windows** |
| Prueba | 202001–202006; en clase llegan 202007–202009 | `prod3/` (simulación completa) |
| Reporte | Monitoreo acumulativo | Tableros comercial y técnico, panel completo y `state/reportes/reporte_<M>.md` |
| GitHub | Repo + README | **Pendiente** |

[SUPUESTO S1] Ganancia 1.072.500 por BAJA+2 contactada, costo 27.500 por contacto, `k_range` [4000, 15000]. **No confirmados con la cátedra.**

---

# 2. Definiciones

- **Etiquetas por presencia** (`churn/ingest.py::build_labels`):
  - BAJA+1 en M = el cliente no está en M+1.
  - BAJA+2 en M = está en M+1 y no está en M+2.
  - La BAJA+2 de M se conoce recién al llegar M+2.
- **Ganancia** con K envíos = 1.072.500 × BAJA+2 contactadas − 27.500 × (K − BAJA+2 contactadas).
- **Ganancia óptima:** el máximo sobre K con el mismo ranking. Mide al modelo.
- **Eficiencia** = real / óptima. Mide la regla de K.
- **Meseta:** ganancia media para K en un rango fijo. **[RIESGO R8]** el rango depende del script:

  | Script | Rango de K |
  |---|---|
  | `scripts/exp_puntaje.py`, `scripts/estrategias.py` | 6.000–10.000 |
  | Pipeline (`results.parquet`) | 8.000–12.000 |

- **Cobertura** = BAJA+2 contactadas / total de BAJA+2. **Precisión** = BAJA+2 contactadas / contactados. **Lift** = precisión / tasa base.
- **Probabilidad calibrada:** p' = p / (p + (1 − p)/0,1), por el submuestreo del 10 % de CONTINUA. En la salida se reasigna en el orden del ranking.
- **K0** = cantidad de clientes con p' > 0,025 (equilibrio entre costo y ganancia). Solo se usa en políticas en sombra.
- **Δ/ruido:** diferencia media / error estándar entre semillas. **[RIESGO R2]** ignora la variabilidad entre meses.
- **Peso de las variables rotas:** fracción de la importancia por ganancia del modelo que depende de esas variables (valor, lags, deltas y forma de 6 meses). Implementado en `churn/prod.py::broken_weight`.

---

# 3. Datos

- **Historia:** `data/parquet_c02`; para definir se usa solo hasta 201912. La clase se recalcula por presencia.
- **Variables:** 152 en la base.
  - El frame excluye las 6 que existen de la lista `fe_month.EXCLUDE`, por llamarse "fecha": `Visa/Master_Finiciomora`, `_Fvencimiento` y `_fechaalta`.
  - **En este dataset ya vienen en días relativos** (días en mora, días al vencimiento, días desde el alta). divf las recupera vía `extras.FechaFeats`.
  - H1 usa 862 columnas: lags y deltas 1–2, más `hist6` (forma de 6 meses de 30 variables clave por AUC univariado 2019).
  - divf usa 880.
- **Calidad online:**
  - Variable rota: constante, o ≥ 90 % de ceros (o nulos) cuando la mediana histórica era ≤ 60 % (≤ 50 % para nulos). Se anula en ese mes.
  - Drift: PSI > 0,25.
- **Variables rotas por mes:**

  | Mes | Rotas | Peso en divf |
  |---|---|---|
  | 201904 | 2 | — |
  | 201905 | 7 | — |
  | 201910 | 14 | ~4 % (en el catálogo anterior) |
  | 202002 | 6 | 0,3 % |
  | 202006 | **47** | **26 %** |

- **Tasa de salidas** (BAJA+1 / clientes): ≈ 0,45–0,6 % en 2019. 202002: 0,36 %. **202003: 0,14 %** (salidas de abril de 2020). 202004: 0,27 %. 202005: 0,35 %.
- **Estado de tarjetas** (`Visa_status`, `Master_status`): 0 = abierta, 6 y 7 = en proceso de cierre, 9 = cerrada (verificado en la base, 201909).

---

# 4. Arquitectura y archivos

## 4.1 Código (`churn_pipeline/`)

| Archivo | Rol |
|---|---|
| `churn/prod.py` | Comandos: `init`, `entrenar`, `run`, `watch`, `status`, `panel`. Etapas: leer, calidad, etiquetas, variables, modelos, salida, evaluación, monitoreo. Reanudable. Incluye `delivered_model` (contingencia) y `broken_weight` |
| `churn/backtest.py` | `run_fold`. Opciones relevantes: `train_fijo`/`_modelos`/`_solo_cargar` (catálogo), `fechas`, `baja3`, `score_lag`, `excluir`, `drop`/`drop_broken_T`, `romper` (estrés), `robusto_p`, `rank_mes`, `monto` |
| `churn/extras.py` | `FechaFeats`, `BalanceFeats`, `VelShape`, `ProfileFeats` |
| `churn/panel_data.py` | Tablas `state/panel/*.parquet` y reportes mensuales |
| `config/prod.yaml` | **Entrega** (root `../produccion`): campeón divf |
| `config/prod3.yaml` | Prueba (root `../prod3`). Su campeón sigue siendo el ensamble anterior y divf está como retador, para comparar sobre los mismos meses |
| `config/prod_v1_reentrena.yaml` | v1 |
| `config/c19_sl.yaml`, `config/c20_sl.yaml`, `config/c19_estres.yaml` | Experimentos 2019, 2020 y estrés |
| `scripts/exp_puntaje.py`, `scripts/estrategias.py`, `scripts/estres_config.py`, `scripts/estres_eval.py` | Evaluación |
| `dashboard/comercial.py`, `dashboard/tecnico.py`, `dashboard/prod_app.py` | Tableros |
| `windows/*.bat` | Lanzadores: `prod_init`, `prod_entrenar`, `prod_run`, `prod_vigilar`, `prod_actualizar_panel`, `tablero_comercial`, `tablero_tecnico`, `prod_panel` |
| `README_PRODUCCION.md` | Uso y resultados (**no actualizado aún con divf**) |

## 4.2 Estado y experimentos (hermanas de `churn_pipeline/`)

| Carpeta | Contenido |
|---|---|
| `prod/` | v1 original |
| `prod2/` | v1 reprocesada |
| `prod3/` | Prueba v2 (catálogo congelado), con divf como retador |
| `produccion/` | Destino de la entrega; **no corrida** |
| `prod_val/` | Validación 2019 |
| `exp19/` | Folds 2019 (`experimentos.md` reúne todo) |
| `exp19e/` | Prueba de estrés |
| `exp20/` | Folds 2020 (`estrategias.md`) |

## 4.3 Configuración de entrega

```yaml
catalogo: {train: [201903..201910], inter: [201911], mes_referencia: 201912}
champion: divf
models:
  campeon:     H1 = 3 miembros, lags/deltas 1-2, hist6 (n=6, 30 variables)
  divf:        H1 + fechas: true + params {num_leaves: 127, learning_rate: 0.03, min_data_in_leaf: 300,
               feature_fraction: 0.5, bagging_fraction: 0.8}
  base_simple: 1 miembro, sin lags
  reentrena:   H1 reentrenado cada mes (3 meses) sin variables rotas — retador y respaldo
train: {undersample: 0.1, rounds: 275, seeds: 10, params base: C01}
business: {k_frac: 0.035, k_range: [4000, 15000]}
adapt: {respaldo_rotas: reentrena, umbral_peso: 0.15}
```

---

# 5. Experimentos y evidencia

## 5.1 Folds 2019 (201907–201910, contra H1; meseta 6–10 mil)

Fuente: `exp19/experimentos.md`.

| Variante | Δ meseta | Folds ganados | Estado |
|---|---|---|---|
| **DIVF** (fechas + árboles grandes) | **+6,12** | 4/4 | Δ/ruido 9,5; **elegida** |
| DIV (árboles grandes) | +4,03 | 4/4 | Δ/ruido 7,1 |
| FECHAS (días relativos + mora + "pasó a cero") | +3,30 | 4/4 | Δ/ruido 6,9 |
| SL13 (lags 1 y 3 del puntaje + delta; 1 fold) | +2,73 | 1/1 | No confirmada |
| ROTAS (sin variables rotas; solo 201910) | +2,7 | 1/1 | Usada en `reentrena` |
| B3 (miembro BAJA+3) | +1,73 | 4/4 | No confirmada en 2020 |
| PERF (perfiles) | +1,54 | 3/4 | Descartada |
| SL1 (lag 1 del puntaje; 3 folds) | +1,46 | 3/3 | No confirmada |
| BAL (balance activo/pasivo) | +1,0 | 3/4 | Descartada |
| SUELDO (modelo para clientes con sueldo) | +0,45 / +0,98 | — | Descartada |
| W6 (ventana de 6 meses; 2 folds) | −0,23 | 1/2 | Va a la consulta a la cátedra |
| VEL (velocidad) | −0,35 | 1/4 | Descartada |
| IPC (pesos constantes) | −3,38 | 0/4 | Descartada |
| RANKM (percentil mensual) | −4,38 | 0/4 | Descartada |
| ET (extra_trees) | −5,55 | 0/4 | Descartada |
| REG (regularización fuerte) | −11,21 | 0/4 | Descartada |

**Combinaciones en 2019** (promedio de rankings, K = 3,5 %, total de 4 meses):

| Combinación | Ganancia |
|---|---|
| **DIVF solo** | **1.017,1** |
| DIVF+DIV | 1.007,2 |
| DIVF+FECHAS | 1.003,9 |
| DIVF+PERF | 1.001,7 |
| DIVF+BAL | 996,2 |
| H1+PERF+BAL+B3 (ensamble anterior) | 989,6 |
| H1 | 977,5 |

**[DECISIÓN] DIVF solo.**

## 5.2 Confirmación en 2020 (201911–202004, ventana de 3 meses, contra H1 de prod2)

| Variante | Δ meseta | Meses ganados |
|---|---|---|
| **DIVF** | **+9,96** | **6/6** |
| DIV | +5,00 | 6/6 |
| FECHAS | +2,75 | 4/6 |
| W6 | +1,84 | 6/6 |
| BAL | +1,22 | 5/6 |
| B3 | +0,43 | 3/6 |
| SL13 | −0,03 | 3/6 |
| VEL | −0,12 | 3/6 |
| SL137 (lags 1, 3, 7) | −0,33 | 2/3 |
| FIJO (congelado, 3 meses) | −0,60 | 1/6 |
| FIJO + percentil | −7,30 | 0/6 |
| SINCUAR (sin etiquetas de cuarentena; solo 202004) | −3,54 | 0/1 |

Ganancia total con K = 3,5 %:

| Modelo | Ganancia |
|---|---|
| **DIVF** | **1.247,0** |
| FECHAS+DIVF | 1.230,5 |
| DIV | 1.218,4 |
| FECHAS | 1.211,8 |
| W6 | 1.197,5 |
| Ensamble anterior | 1.183,2 |
| H1 | 1.170,0 |
| Óptimo de H1 | 1.267,8 |

## 5.3 Reglas de K

Fuente: `exp20/estrategias.md`.

| Regla (con H1) | 2019 | 2020 |
|---|---|---|
| 1,25·K0 | 986,7 | 1.136,0 |
| Fracción fija 3,75 % (grilla 2,0–5,5 % sobre 2019) | 986,2 | 1.162,3 |
| Mediana de 3 reglas | — | 1.151,6 |
| K óptimo de M−2 | — | 1.129,9 |
| Recalibración Platt con M−2 | — | 1.088,6 |
| Corrección por tasa de BAJA+1 | −12,1 vs 1,5·K0 | +3,7 |

El 3,5 % se fijó con la combinación del ensamble en 2019. Las fracciones vecinas rinden casi igual.

## 5.4 Prueba de estrés de variables rotas (solo 2019)

Fuente: `exp19/experimentos.md`, `scripts/estres_eval.py`.
- Folds 201909–201910, 5 semillas.
- Se anulan en T 15, 30 o 50 variables: las más fuertes por AUC univariado 2019, o elegidas al azar.
- Se comparan tres modelos: H1 congelado, H1 reentrenado sin esas variables y H1 "robusto" (20 % de variables anuladas al azar al entrenar).

| Peso de las variables rotas | Escenarios | Reentrenar − congelado (M por mes) |
|---|---|---|
| 8–15 % | 2 | +2,2 / −2,2 |
| 21–31 % | 4 | +2,2 a +11,0 |
| 50–74 % | 6 | +2,2 a +48,4 (media +28) |

- Reentrenar gana en 11 de 12 escenarios.
- El modelo robusto no protege (igual o peor que el congelado).
- **[DECISIÓN] umbral de peso del 15 %.**

## 5.5 Estado de tarjetas cerca del corte (tabulación, sin entrenar)

Folds 2019, ranking H1, K = 3,5 %.
- Los clientes con todas sus tarjetas en cierre ya están arriba del ranking: posición mediana ~400, BAJA+2 15,6 %, BAJA+1 31,5 %.
- Cerca del corte son pocos (~30 por mes) y se van antes: tasa de BAJA+2 de 0,8–1,3 %, debajo del 2,5 % de equilibrio.
- **No se agregan variables derivadas del estado.**

## 5.6 Cuarentena 2020

- Las salidas de abril de 2020 cayeron a 0,14 % (lo normal es ≈ 0,5 %).
- Las transacciones en caja de sucursal pasaron de 32 % (201912) a 3,5 % (202004). Home banking quedó estable.
- La comisión de mantenimiento subió 25 % en 202001 y luego se congeló.
- Regulación (fuentes secundarias):
  - Comunicación A 6942: sucursales cerradas hasta el 12/4/2020.
  - Comunicación A 6949: postergación de cuotas.
  - DNU 312/2020 y Decreto 544/2020: suspensión de cierres de cuentas (Ley 25.730) hasta el 31/12/2020.
  - Fuentes: https://www.marval.com/publicacion/el-banco-central-adopta-medidas-de-emergencia-para-la-cuarentena-13622 · https://blogdelcontador.com.ar/el-bcra-extendio-la-vigencia-de-medidas-sobre-el-funcionamiento-del-sistema-financiero · https://www.boletinoficial.gob.ar/pdf/aviso/primera/227121/20240809
- Conclusión: el mes atípico 202002 (salidas de abril) no era previsible con datos de febrero.

---

# 6. Decisiones

| # | Decisión | Evidencia | Estado |
|---|---|---|---|
| D1 | Parámetros base C01; Optuna con 2019 no los superó | §5.1 | Vigente para H1 |
| D2 | K = 3,5 % de la cartera | §5.3 | Vigente |
| D3 | Ensamble H1+PERF+BAL+B3 | §5.1 | **Reemplazado por D9** |
| D4 | Dos pipelines (catálogo congelado) | Slides de la cátedra; FIJO −0,6 M; corre en minutos | Vigente |
| D5 | Catálogo con 8 meses (201903–201910) | Usar todos los meses etiquetados permitidos. Ver [R1] | Vigente |
| D6 | Contingencia: peso de las rotas ≥ 15 % → se entrega `reentrena` | §5.4 | Vigente; activa en 202006 (26 %) |
| D7 | Descartados: VEL, SUELDO, IPC, RANKM, REG, ET, lags del puntaje, Platt, corrección por tasa, sin cuarentena, modelo robusto, derivadas del estado de tarjetas | §5 | Cerrado |
| D8 | Alerta de caída de salidas (< 50 % de la mediana de 6 meses) | Marca 202004 | Vigente |
| **D9** | **Campeón divf solo, sin ensamble** | 2019: mejor variante (+6,12, 4/4) y mejor combinación (1.017,1). 2020: +9,96 (6/6). Congelado: 898,6 vs 850,2 | **Vigente** |

---

# 7. Resultados con el catálogo congelado (`prod3/`, 201912–202004)

Ganancia real (M) por mes. Fuente: `prod3/state/results.parquet`.

| Mes | divf | ensamble anterior | campeon (H1) | reentrena | base_simple |
|---|---|---|---|---|---|
| 201912 | 291,4 | 276,0 | 276,0 | 268,3 | 262,8 |
| 202001 | 249,6 | 241,9 | 241,9 | 225,4 | 222,1 |
| 202002 | 14,4 | 0,1 | 0,1 | −2,1 | −5,4 |
| 202003 | 152,0 | 148,7 | 145,4 | 145,4 | 115,7 |
| 202004 | 191,2 | 183,5 | 184,6 | 180,2 | 142,8 |
| **Total** | **898,6** | 850,2 | 848,0 | 817,2 | 738,0 |
| Óptimo total | 963,7 | 910,7 | 906,3 | 895,4 | 838,1 |
| AUC medio | 0,941 | 0,938 | 0,937 | 0,938 | 0,933 |

- **Degradación de divf** (meseta contra `reentrena`, de 1 a 5 meses después del entrenamiento): +20,0 · +14,6 · +6,1 · +3,8 · +5,4. Pierde ventaja con el tiempo, pero sigue arriba del umbral de reentrenamiento (−5 M dos meses seguidos).
- **Calibración del ensamble anterior** (tasa prometida contra real entre los contactados): 202001 7,1 % / 6,9 %; 202003 7,5 % / 5,1 %; 202004 7,3 % / 5,7 %. En 2020 promete de más.
- **Segmentos:** los clientes con sueldo y más de 50 transacciones son 6 % de las bajas, con 23 % de cobertura. Es el punto ciego.

---

# 8. Tableros

| Tablero | Lanzador | Contenido |
|---|---|---|
| Comercial | `windows\tablero_comercial.bat` | A quién contactar (lista descargable, urgentes, persistentes, perfiles), cómo salió cada campaña, dónde rinde |
| Técnico | `windows\tablero_tecnico.bat` | Semáforo de 11 indicadores con umbrales, alertas, rendimiento, modelos y degradación, datos, K y calibración, operación |
| Panel completo | `windows\prod_panel.bat` | 18 vistas, con guía de lectura en cada una |

`python -m churn.prod panel <config>` reconstruye las tablas y completa puntajes y evaluaciones que falten.

---

# 9. Riesgos y amenazas a la validez

- **R1 — Información de 2020 en el diseño.** La ventana de 8 meses y la arquitectura congelada se adoptaron después de ver resultados de 2020 (W6, FIJO). Los parámetros elegidos (divf, el 3,5 %, el umbral de 15 %) sí salen de 2019.
- **R2 — Comparación múltiple.** Hay ~25 variantes evaluadas sobre los mismos 4 folds de 2019, con un Δ/ruido que solo considera semillas. B3 (4/4 en 2019) no se sostuvo en 2020. DIVF sí, con un efecto mayor (+6 / +10 M).
- **R3 — Resolución.** 1 BAJA+2 = 1,07 M. Diferencias de 1 o 2 M por mes no se distinguen.
- **R4 — Contingencia calibrada con H1, no con divf**, y con roturas simuladas (2 folds, 5 semillas). Falta confirmarla con las etiquetas de 202006.
- **R5 — Atajos en prod3.**
  - `reentrena` usa puntajes copiados de prod2.
  - El `entregado` de 202006 se corrigió a mano en `history.parquet`.
  - El campeón de prod3 sigue siendo el ensamble, así que divf se evaluó como retador sobre los mismos meses.
  - Durante una prueba de la configuración nueva se sobrescribió y luego **se restauró** la fila 202005 de `puntajes_historicos.parquet`.
- **R6 — Tiempos medidos en una VM de 2 núcleos**, no en Windows. divf tiene árboles más grandes: el puntaje tardó hasta ~80 s por mes en la VM.
- **R7 — Calibración.** En 2020 la probabilidad promete de más; `ganancia_esperada` sobrestima.
- **R8 — Meseta con rangos distintos** según el script (§2).
- **R9 — "Falsa alarma que se fue después"** da 0 en el último mes evaluado.
- **R10 — Supuestos de negocio** sin confirmar.
- **R11 — Regulación BCRA** de fuentes secundarias.
- **R12 — Documentación desactualizada.** `README_PRODUCCION.md` y la guía de lectura del panel todavía describen el ensamble anterior.

---

# 10. Pendientes

1. En la notebook: `prod_init.bat` (historia, entrenamiento de divf y retadores, calentamiento en `produccion/`), luego 202001–202006 con `prod_vigilar.bat`. Medir `segundos_desde_copia` con divf.
2. Abrir los tableros en Windows.
3. Confirmar con la cátedra:
   - Ganancia, costo y `k_range`.
   - Si se permite reentrenar con 2020 (ventana expansiva) cuando dispara la degradación.
   - Si se permiten umbrales en línea.
4. Repo de GitHub y actualización de `README_PRODUCCION.md` con divf.
5. Con las etiquetas de 202005–202006 (llegan en clase): confirmar la contingencia y la degradación de divf.
6. Unificar el rango de la meseta.
7. Opcional: recalibrar la contingencia con divf (repetir §5.4 usando DIVF).

---

# 11. Cómo reproducir

```bash
cd churn_pipeline
# Entrega (carpeta nueva)
python -m churn.prod init  config/prod.yaml        # historia + entrenar catálogo + calentamiento
python -m churn.prod run   config/prod.yaml        # por cada input/<M>.csv (o watch)
python -m churn.prod panel config/prod.yaml

# Experimentos 2019 / 2020
python -m churn.backtest run config/c19_sl.yaml --variant DIVF
python -m churn.backtest run config/c20_sl.yaml --variant DIVF --folds 201911,201912,202001,202002,202003,202004
python scripts/exp_puntaje.py ../exp19 FECHAS,DIV,DIVF,ET
python scripts/exp_puntaje.py ../exp20 FECHAS,DIV,DIVF ../prod2/state/frames

# Estrés
PYTHONPATH=. python scripts/estres_config.py && python -m churn.backtest run config/c19_estres.yaml --variant <V> --folds <T>
python scripts/estres_eval.py
```

Las semillas son fijas (`train.seeds`, desde 20260920). Con la misma configuración y los mismos frames, los resultados son deterministas.

---

# 12. Lista de verificación para el auditor

- [ ] `prod3/state/modelos/divf/meta.json`: `train` = 201903–201910 e `inter` = 201911 (ningún mes posterior).
- [ ] `FechaFeats` lee solo el mes m y m−1 (sin futuro); revisar `churn/extras.py`.
- [ ] La salida tiene una fila por cliente, `enviar` en {0,1}, `sum(enviar)` = round(0,035 × clientes) acotado a [4000, 15000], y `probabilidad` monótona con `posicion`.
- [ ] Las etiquetas de M se completan solo con M+1 y M+2.
- [ ] Las cifras de §5–§7 coinciden con `exp19/experimentos.md`, `exp20/estrategias.md` y `prod3/state/results.parquet`.
- [ ] ¿R1 y R2 invalidan la afirmación "definido solo con 2019"? Separar las elecciones a priori de las informadas por 2020.
- [ ] El tiempo por mes en Windows con divf es ≤ 900 s.
