#!/usr/bin/env bash
# Corre las 4 etapas en orden; es reanudable (lo ya hecho se saltea). Lanzar dentro de tmux:
#   tmux new -s churn 'bash churn_pipeline/nube/correr_todo.sh 2>&1 | tee -a ~/corrida.log'
# Variables: TRIALS (80), OPT_SEEDS (3), OPT_MEMBERS (base), CONF_SEEDS (30).
set -e
cd "$(dirname "$0")/.."            # churn_pipeline
PY=~/venv/bin/python
NC=$(nproc); JOBS=$(( NC / 4 > 0 ? NC / 4 : 1 )); TH=4
TRIALS=${TRIALS:-80}; OPT_SEEDS=${OPT_SEEDS:-3}; OPT_MEMBERS=${OPT_MEMBERS:-base}; CONF_SEEDS=${CONF_SEEDS:-30}
echo "== $(date) · $NC núcleos → $JOBS procesos x $TH hilos"
sed -i "s/^threads: .*/threads: $TH/" config/c19_nube.yaml

corre () {   # corre (variante, fold) en paralelo: lista de "config variante fold"
  printf '%s\n' "$@" | xargs -P "$JOBS" -L 1 sh -c '~/venv/bin/python -m churn.backtest run "$0" --variant "$1" --folds "$2" --max-seconds 1e9 2>&1 | grep -v Warning | sed "s/^/[$1 $2] /"'
}

echo "== Etapa 1: variables nuevas y BAJA+1 descartadas sobre divf (10 semillas, folds 2019)"
L=(); for v in DIVF DIVF3 DIVF_CIERRE DIVF_R6 DIVF_CR DIVF_EXP DIVF_FIJO NORM_ESC NORM_Z FIJO_ESC FIJO_Z HIST_SC B1X_TODAS B1X_INACT B1X_CONF B3X BFX B3M TIMING CAL_TRF CAL_HB CAL_MFL CAL_INTERP CAL_SINRENT; do for T in 201907 201908 201909 201910; do L+=("config/c19_nube.yaml $v $T"); done; done
corre "${L[@]}"
$PY scripts/exp_puntaje.py ../exp_nube DIVF3,DIVF_CIERRE,DIVF_R6,DIVF_CR,DIVF_EXP,DIVF_FIJO,NORM_ESC,NORM_Z,FIJO_ESC,FIJO_Z,HIST_SC,B1X_TODAS,B1X_INACT,B1X_CONF,B3X,BFX,B3M,CAL_TRF,CAL_HB,CAL_MFL,CAL_INTERP,CAL_SINRENT ../prod_val/state/frames DIVF | tee ../exp_nube/etapa1_variables.md
$PY scripts/exp_puntaje.py ../exp_nube FIJO_ESC,FIJO_Z ../prod_val/state/frames DIVF_FIJO | tee ../exp_nube/etapa1_normalizacion_congelado.md
$PY scripts/distribucion_semillas.py ../exp_nube DIVF,DIVF3,DIVF_CIERRE,DIVF_R6,DIVF_CR,DIVF_EXP,DIVF_FIJO,NORM_ESC,NORM_Z,FIJO_ESC,FIJO_Z,HIST_SC,B1X_TODAS,B1X_INACT,B1X_CONF,B3X,BFX,B3M,CAL_TRF,CAL_HB,CAL_MFL,CAL_INTERP,CAL_SINRENT ../prod_val/state/frames DIVF | tee ../exp_nube/etapa1_distribucion.md
$PY scripts/combinaciones_offline.py ../exp_nube ../prod_val/state/frames | tee ../exp_nube/etapa1_combinaciones.md
BASE=$($PY nube/elegir.py etapa1)
echo "== variante base para Optuna: $BASE"

echo "== Etapa 2: Optuna ($TRIALS pruebas, $OPT_SEEDS semillas, miembros $OPT_MEMBERS)"
$PY scripts/optuna_divf.py config/c19_nube.yaml --variant "$BASE" --trials "$TRIALS" --seeds "$OPT_SEEDS" --members "$OPT_MEMBERS" --jobs 4 --threads $(( NC / 4 > 0 ? NC / 4 : 1 )) --db ../exp_nube/optuna.db

echo "== Etapa 3: confirmación de las 3 mejores contra $BASE con $CONF_SEEDS semillas y 3 miembros"
$PY nube/elegir.py confirmacion "$BASE" "$CONF_SEEDS"
CONF=$($PY -c "import yaml; print(' '.join(yaml.safe_load(open('config/c19_nube_conf.yaml'))['variants']))")
CONF_CSV=$(echo $CONF | tr ' ' ',')
L=(); for v in $CONF; do for T in 201907 201908 201909 201910; do L+=("config/c19_nube_conf.yaml $v $T"); done; done
corre "${L[@]}"
$PY scripts/exp_puntaje.py ../exp_nube_conf OPT1,OPT2,OPT3 ../prod_val/state/frames REF | tee ../exp_nube_conf/etapa3_confirmacion.md
$PY scripts/distribucion_semillas.py ../exp_nube_conf $CONF_CSV ../prod_val/state/frames REF | tee ../exp_nube_conf/etapa3_distribucion.md
GAN=$($PY nube/elegir.py ganador)
echo "== ganador 2019: $GAN"

echo "== Etapa 4 (informativa): 2020 (201911-202004, 20 semillas) del ganador contra divf"
$PY nube/elegir.py config2020 "$GAN"
L=(); for v in REF GAN; do for T in 201911 201912 202001 202002 202003 202004; do L+=("config/c20_nube.yaml $v $T"); done; done
corre "${L[@]}"
$PY scripts/exp_puntaje.py ../exp_nube20 GAN ../prod2/state/frames REF | tee ../exp_nube20/etapa4_2020.md
echo "== Etapa 5: distribución de ganancias por semilla (${DIST_SEEDS:-20} semillas): base simple, H1, divf y ganador, 10 folds"
$PY nube/elegir.py distribucion "$GAN" "${DIST_SEEDS:-20}"
L=(); for v in BASE_SIMPLE H1 DIVF GANADOR; do for T in 201907 201908 201909 201910 201911 201912 202001 202002 202003 202004; do L+=("config/c_dist.yaml $v $T"); done; done
corre "${L[@]}"
$PY scripts/distribucion_semillas.py ../exp_dist BASE_SIMPLE,H1,DIVF,GANADOR ../prod2/state/frames | tee ../exp_dist/distribucion.md
echo "== Etapa 6: estrés ampliado (rotas vacías vs mes anterior vs respaldo), folds 2019, 20/10 semillas"
$PY scripts/estres_ampliado_config.py
sed -i "s/^threads: .*/threads: $TH/" config/c_estres_amp.yaml
printf '%s\n' 201907 201908 201909 201910 | xargs -P "$JOBS" -I{} bash nube/estres_T.sh {}
$PY scripts/estres_ampliado_eval.py ../exp_estres ../prod_val/state/frames | tee ../exp_estres/estres_ampliado.md
bash nube/etapa7_grupos.sh   # eliminación hacia atrás por grupos de variables (20 semillas)
echo "== $(date) · listo. Resultados: exp_nube/ exp_nube_conf/ exp_nube20/ exp_dist/ exp_estres/ exp_grupos/ (bajar con nube/resultados.sh)"
