@echo off
REM Corre variantes de la escalera (todas si no se pasan argumentos) y genera el informe.
setlocal enabledelayedexpansion
set CFG=config\c02_ladder_win.yaml
set VARS=%*
if "%VARS%"=="" set VARS=E0 E0r E1 E2 E3 E4 E6 E7 Q1 D1 C1 C2 M1 M2
for %%v in (%VARS%) do (
  echo ==== %%v ====
  uv run --frozen python -m churn.backtest run %CFG% --variant %%v --max-seconds 999999
)
uv run --frozen python scripts\ladder.py %CFG%
pause
