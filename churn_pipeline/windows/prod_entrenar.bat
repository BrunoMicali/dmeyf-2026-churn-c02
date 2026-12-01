@echo off
REM PIPELINE DE ENTRENAMIENTO (offline): entrena el catalogo de modelos congelados con 2019.
REM Uso: prod_entrenar.bat [config]   (por defecto config\prod.yaml). Se puede cortar y volver a correr: retoma.
cd /d "%~dp0.."
set CFG=%1
if "%CFG%"=="" set CFG=config\prod.yaml
uv run --frozen python -m churn.prod entrenar %CFG%
pause
