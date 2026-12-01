#!/usr/bin/env bash
# Etapa 6: todas las variantes del estrés ampliado de un mes T, en orden (primero el modelo congelado, que reutilizan NA/ARR).
cd "$(dirname "$0")/.."
T=$1
L="CONG_$T"; for sc in azar15 azar30 imp15 imp30 jun20; do L="$L NA_${sc}_$T ARR_${sc}_$T"; done
for sc in azar15 azar30 imp15 imp30 jun20; do L="$L REL_${sc}_$T"; done
for v in $L; do
  ~/venv/bin/python -m churn.backtest run config/c_estres_amp.yaml --variant "$v" --folds "$T" --max-seconds 1e9 2>&1 | grep -v Warning | sed "s/^/[$v] /"
done
