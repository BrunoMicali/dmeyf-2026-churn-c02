# Etapa 7 — eliminación hacia atrás por grupos de variables

Qué hace: divf completo (G_REF) contra divf sin cada bloque de variables (25 variantes: 23 grupos por nombre, sin
fechas relativas y sin la historia de 6 meses). Cada bloque sale con sus lags, deltas e historia. 20 semillas, folds
201907-201910, decisiones sólo con 2019.

Tiempo: ~2-2,5 h con 16 vCPU. Resultados: `exp_grupos/grupos.md` (Δ y meses ganados) y `grupos_distribucion.md`
(distribución de 20 semillas), en `~/resultados_grupos.zip`.

Ya está integrada en correr_todo.sh (corre después de la etapa 6). Para correrla sola:

    bash churn_pipeline/nube/etapa7_grupos.sh 2>&1 | tee -a ~/corrida.log

Lectura: un grupo cuya salida GANA (Δ > 0 en 3-4/4 meses, por encima del ruido) le resta al modelo. Si ninguno gana,
el algoritmo genético no se justifica; si alguno gana, el genético (con aptitud que premia también robustez ante
roturas) pasa a ser la etapa 8.
