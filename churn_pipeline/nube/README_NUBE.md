# Corrida en la nube (Google Cloud)

Qué corre `nube/correr_todo.sh`, en orden. Las reglas para decidir entre una etapa y otra están en `nube/elegir.py` y se fijaron antes de ver resultados. **Todas las decisiones usan sólo 2019** (consigna: modelos y estrategias definidos con 201901–201912); 2020 sólo se mira como resultado de la ejecución mensual simulada.

| Etapa | Qué hace | Tiempo estimado (16 vCPU) |
|---|---|---|
| 1. Variables, BAJA+1/BAJA+3, calidad y actualización | divf (2 miembros) contra unas 20 variantes: variables nuevas, historia del puntaje, descartes de BAJA+1/BAJA+3, correcciones de datos, ventanas y normalización. 20 semillas, folds 2019 | 1,5–2 h |
| 2. Optuna | 80 pruebas, 3 semillas, miembro base. Objetivo: meseta 2,5–4,5 % en 201907–201910 | 1–1,5 h |
| 3. Confirmación | Las 3 mejores contra la base, con 30 semillas y 2 miembros (base + baja12) | ~40 min |
| 4. 2020 (informativa) | El ganador contra divf en 201911–202004, con 20 semillas. **No decide nada**: las decisiones usan sólo 2019 | ~20 min |
| 5. Distribución | base simple, H1, divf y el ganador con 20 semillas en 10 folds (2019 + 2020): ganancia por semilla, total pareado y semillerío → `exp_dist/distribucion.md` | ~1–1,5 h |
| 6. Estrés ampliado | rotas vacías vs valor del mes anterior vs respaldo vs promedio, 5 escenarios (incluye el patrón de rotura de 202006) en los 4 folds de 2019, 20 semillas → `exp_estres/estres_ampliado.md` | ~1,5 h |
| 7. Grupos de variables | divf completo contra divf sin cada uno de 25 bloques (23 grupos por nombre, sin fechas, sin historia de 6 meses), 20 semillas, folds 2019 → `exp_grupos/grupos.md`. Si ningún bloque resta, no se hace algoritmo genético | ~2–2,5 h |

En total ~9–10 h con 16 vCPU (~5 h con 32 vCPU si la cuota lo permite). Costo total: pocos dólares con spot. Todas las comparaciones se reportan como distribución de 20 semillas (`*_distribucion.md`).

## 1. Crear la VM (consola de Google Cloud → Compute Engine → Crear instancia)
- Máquina: **n2-standard-16** (o n2-standard-32). Región us-central1.
- Disco: Ubuntu 24.04 LTS, 50 GB.
- Opciones avanzadas → Administración → Modelo de aprovisionamiento: **Spot** (más barato; si la apagan, se reinicia y se vuelve a lanzar el script, que retoma donde quedó).

## 2. Subir el paquete
Desde Windows, con el SDK de Google Cloud instalado (en la carpeta del proyecto):
```
gcloud compute scp paquete_nube_listo.zip NOMBRE_VM:~ --zone us-central1-a
```
Otra opción: el botón "Subir archivo" de la ventana SSH de la consola (1,1 GB).

## 3. Preparar y lanzar (en la ventana SSH de la VM)
```
unzip -q paquete_nube_listo.zip -d churn
unzip -oq paquete_nube_parche.zip -d churn     # parche 2026-11-16: BAJA+1 descartadas + puntajes S0 (subirlo también)
cd churn
bash churn_pipeline/nube/setup.sh
tmux new -s churn 'bash churn_pipeline/nube/correr_todo.sh 2>&1 | tee -a ~/corrida.log'
```
Para salir sin cortar la corrida: `Ctrl+B` y después `D`. Para volver a verla: `tmux attach -t churn`. Si la VM spot se apagó: encenderla, `cd churn` y volver a lanzar la línea de `tmux`; retoma lo hecho.

Opciones (antes del comando): `TRIALS=120 OPT_SEEDS=5 bash churn_pipeline/nube/correr_todo.sh ...`

## 4. Bajar los resultados y apagar
```
bash churn_pipeline/nube/resultados.sh        # en la VM → ~/resultados_nube.zip
gcloud compute scp NOMBRE_VM:~/resultados_nube.zip . --zone us-central1-a   # en Windows
```
Después **borrar la VM** (o detenerla) para que no siga cobrando. Los resultados quedan en:
- `exp_nube/etapa1_variables.md`
- `exp_nube/optuna_<base>.md`
- `exp_nube_conf/etapa3_confirmacion.md`
- `exp_nube20/etapa4_2020.md`

Pasame esos archivos o el zip y lo integro.
