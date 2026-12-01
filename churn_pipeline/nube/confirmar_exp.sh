#!/bin/bash
# Confirmación de la ventana creciente (DIVF_EXP), reanudable. Se corre DENTRO de la VM, en ~/churn:
#   tmux new -d -s exp 'bash churn_pipeline/nube/confirmar_exp.sh 2>&1 | tee -a ~/exp.log'
# A (decide, 2019): EXP30 = DIVF_EXP con 30 semillas contra REF (divf, 30 semillas, ya corrido en etapa 3).
#    Regla fijada antes: se adopta con Δ meseta >= 1,0 M/mes y >= 3/4 folds (la misma de la etapa 3).
#    201907 es idéntico (la ventana todavía no creció): en la práctica tiene que ganar 201908, 201909 y 201910.
# B (informativa, 2020, 20 semillas): EXP20 (creciente, reentrena cada mes) y CAT20 (catálogo congelado de producción:
#    201903-201910 + inter 201911, nunca se actualiza) contra REF (divf móvil de 3 meses) en 202001-202004.
cd ~/churn/churn_pipeline
PY=~/venv/bin/python
NC=$(nproc); JOBS=$(( NC / 4 > 0 ? NC / 4 : 1 )); TH=4
$PY - <<'P'
import yaml, copy
c19 = yaml.safe_load(open("config/c19_nube.yaml")); conf = yaml.safe_load(open("config/c19_nube_conf.yaml"))
c20 = yaml.safe_load(open("config/c20_nube.yaml"))
exp = c19["variants"]["DIVF_EXP"]
conf["variants"]["EXP30"] = {**copy.deepcopy(exp), "seeds": 30}
yaml.safe_dump(conf, open("config/c19_nube_conf.yaml", "w"), allow_unicode=True, sort_keys=False)
divf = copy.deepcopy(c19["variants"]["DIVF"])
c20["variants"]["EXP20"] = {**copy.deepcopy(exp), "seeds": 20}
c20["variants"]["CAT20"] = {**divf, "seeds": 20, "train_fijo": [201903, 201904, 201905, 201906, 201907, 201908, 201909, 201910], "inter_fijo": [201911]}
yaml.safe_dump(c20, open("config/c20_nube.yaml", "w"), allow_unicode=True, sort_keys=False)
P
sed -i "s/^threads: .*/threads: $TH/" config/c19_nube_conf.yaml config/c20_nube.yaml
echo "== $(date) · A: EXP30 (2019) y B: EXP20 / CAT20 (2020) · $JOBS procesos"
L=()
for T in 201910 201909 201908 201907; do L+=("config/c19_nube_conf.yaml EXP30 $T"); done
for T in 202004 202003 202002 202001; do L+=("config/c20_nube.yaml EXP20 $T"); done
for T in 202001 202002 202003 202004; do L+=("config/c20_nube.yaml CAT20 $T"); done
printf '%s\n' "${L[@]}" | xargs -P "$JOBS" -L 1 sh -c '~/venv/bin/python -m churn.backtest run "$0" --variant "$1" --folds "$2" --max-seconds 1e9 2>&1 | grep -v Warning | sed "s/^/[$1 $2] /"'
mkdir -p ../exp_conf_exp
$PY scripts/exp_puntaje.py ../exp_nube_conf EXP30 ../prod_val/state/frames REF | tee ../exp_conf_exp/A_confirmacion_2019.md
$PY scripts/distribucion_semillas.py ../exp_nube_conf REF,EXP30 ../prod_val/state/frames REF | tee ../exp_conf_exp/A_distribucion_2019.md
$PY scripts/exp_puntaje.py ../exp_nube20 EXP20,CAT20 ../prod2/state/frames REF | tee ../exp_conf_exp/B_2020.md
grep -h "fold 20" ~/exp.log > ../exp_conf_exp/tiempos.txt 2>/dev/null
cd ~/churn && tar czf ~/resultados_exp.tgz exp_conf_exp && echo "== $(date) · LISTO: ~/resultados_exp.tgz"
