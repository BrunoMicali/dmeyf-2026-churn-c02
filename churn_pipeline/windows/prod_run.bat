@echo off
REM Procesa los archivos nuevos que haya en ..\prod\input\ (cada uno una sola vez)
cd /d "%~dp0.."
uv run --frozen python -m churn.prod run config\prod.yaml
pause
