#!/usr/bin/env bash
# En la VM: junta lo que hay que bajar (sin los puntajes grandes) en ~/resultados_nube.zip
cd "$(dirname "$0")/../.."
zip -qr ~/resultados_nube.zip exp_nube/*.md exp_nube/*.csv exp_nube/*.yaml exp_nube/optuna.db exp_nube_conf/*.md exp_nube20/*.md exp_dist/*.md exp_dist/*.csv exp_estres/*.md exp_estres/*.csv exp_grupos/*.md exp_grupos/*.csv exp_dist/*/fold_*.seeds.json exp_nube_conf/*/fold_*.seeds.json \
  churn_pipeline/config/c19_nube_conf.yaml churn_pipeline/config/c20_nube.yaml ~/corrida.log 2>/dev/null
ls -la ~/resultados_nube.zip
