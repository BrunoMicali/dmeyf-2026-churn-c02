@echo off
REM Completa puntajes/evaluaciones que falten (p. ej. un modelo nuevo del catalogo) y reconstruye las tablas del panel y los reportes.
cd /d "%~dp0.."
set CFG=%1
if "%CFG%"=="" set CFG=config\prod.yaml
uv run --frozen python -m churn.prod panel %CFG%
pause
