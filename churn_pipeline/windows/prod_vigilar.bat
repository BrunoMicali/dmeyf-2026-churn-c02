@echo off
REM Queda mirando ..\prod\input\ y procesa cada archivo apenas se copia (Ctrl+C para salir)
cd /d "%~dp0.."
uv run --frozen python -m churn.prod watch config\prod.yaml --every 10
