#!/usr/bin/env bash
# Prepara una VM Ubuntu nueva (22.04/24.04). Uso: bash churn_pipeline/nube/setup.sh   (desde la carpeta del paquete)
set -e
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-pip unzip zip tmux
python3 -m venv ~/venv
~/venv/bin/pip install -q "polars==2.0.0" "lightgbm==4.7.0" "optuna==5.0.0" "numpy==2.2.6" "pyyaml==6.0.3" "pyarrow==25.0.1"
~/venv/bin/python -c "import polars, lightgbm, optuna; print('ok', polars.__version__, lightgbm.__version__, optuna.__version__)"
echo "núcleos: $(nproc) · memoria: $(free -g | awk '/Mem/{print $2}') GB"
