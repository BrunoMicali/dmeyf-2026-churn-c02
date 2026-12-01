#!/usr/bin/env bash
# Etapa 7: eliminación hacia atrás por grupos de variables (20 semillas, folds 2019). Reanudable.
# Lanzar después de correr_todo.sh, por ejemplo:
#   tmux new -s churn 'bash churn_pipeline/nube/correr_todo.sh 2>&1 | tee -a ~/corrida.log; bash churn_pipeline/nube/etapa7_grupos.sh 2>&1 | tee -a ~/corrida.log'
set -e
cd "$(dirname "$0")/.."            # churn_pipeline
PY=~/venv/bin/python
NC=$(nproc); JOBS=$(( NC / 4 > 0 ? NC / 4 : 1 )); TH=4
echo "== $(date) · Etapa 7: grupos de variables · $JOBS procesos x $TH hilos"
$PY scripts/grupos_config.py
sed -i "s/^threads: .*/threads: $TH/" config/c19_grupos.yaml
VARS=$($PY -c "import yaml; print(' '.join(yaml.safe_load(open('config/c19_grupos.yaml'))['variants']))")
L=(); for v in $VARS; do for T in 201907 201908 201909 201910; do L+=("config/c19_grupos.yaml $v $T"); done; done
printf '%s\n' "${L[@]}" | xargs -P "$JOBS" -L 1 sh -c '~/venv/bin/python -m churn.backtest run "$0" --variant "$1" --folds "$2" --max-seconds 1e9 2>&1 | grep -v Warning | sed "s/^/[$1 $2] /"'
SIN=$(echo $VARS | tr ' ' '\n' | grep -v '^G_REF$' | paste -sd, -)
$PY scripts/exp_puntaje.py ../exp_grupos "$SIN" ../prod_val/state/frames G_REF | tee ../exp_grupos/grupos.md
$PY scripts/distribucion_semillas.py ../exp_grupos "G_REF,$SIN" ../prod_val/state/frames G_REF | tee ../exp_grupos/grupos_distribucion.md
cd .. && zip -qr ~/resultados_grupos.zip exp_grupos/*.md exp_grupos/*.csv exp_grupos/*/fold_*.seeds.json churn_pipeline/config/c19_grupos.yaml
echo "== $(date) · etapa 7 lista: ~/resultados_grupos.zip"
echo "Lectura: un grupo cuya salida GANA (Δ > 0) en 3-4/4 meses resta al modelo; si ninguno gana, el algoritmo genético no se justifica."
