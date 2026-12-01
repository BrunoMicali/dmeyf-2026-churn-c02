@echo off
REM Tablero comercial. Uso: tablero_comercial.bat [config]  (por defecto config\prod.yaml)
cd /d "%~dp0.."
set CFG=%1
if "%CFG%"=="" set CFG=config\prod.yaml
uv run --frozen python -m streamlit run dashboard\comercial.py -- --config %CFG%
