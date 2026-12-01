@echo off
REM Arma los archivos de prueba 202001..202006 (sin clase) en ..\prod\input_simulado\
cd /d "%~dp0.."
uv run --frozen python scripts\make_inputs.py ..\data\parquet_c02 202001 202006 --out ..\prod\input_simulado
pause
