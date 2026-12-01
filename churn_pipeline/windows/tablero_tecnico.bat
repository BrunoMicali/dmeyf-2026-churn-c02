@echo off
REM Tablero tecnico. Uso: tablero_tecnico.bat [config]  (por defecto config\prod.yaml)
cd /d "%~dp0.."
set CFG=%1
if "%CFG%"=="" set CFG=config\prod.yaml
uv run --frozen python -m streamlit run dashboard\tecnico.py -- --config %CFG%
