@echo off
REM Una sola vez: historia 201901-201912, entrena el catalogo de modelos (2019) y puntua 201912 (calentamiento)
cd /d "%~dp0.."
uv run --frozen python -m churn.prod init config\prod.yaml
pause
