@echo off
REM Prueba de la version 2 (dos pipelines) en la carpeta prod3: termina de entrenar el catalogo.
cd /d "%~dp0.."
uv run --frozen python -m churn.prod entrenar config\prod3.yaml
pause
