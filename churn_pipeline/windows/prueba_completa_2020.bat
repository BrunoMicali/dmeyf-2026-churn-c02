@echo off
REM ENSAYO COMPLETO (como en clase): historia 2019 + catalogo, y despues 202001..202006 de a uno.
REM Mide el tiempo de cada mes (limite 15 min). 202006 activa la contingencia (respaldo reentrenado).
REM Requisitos: windows\instalar.bat y windows\preparar_inputs.bat ya corridos. Se puede volver a correr: retoma.
cd /d "%~dp0.."
uv run --frozen python -m churn.prod init config\prod.yaml
if errorlevel 1 goto error
if not exist ..\produccion\input mkdir ..\produccion\input
for %%m in (202001 202002 202003 202004 202005 202006) do (
  if not exist ..\produccion\input_procesados\%%m.csv (
    copy /Y ..\prod\input_simulado\%%m.csv ..\produccion\input\%%m.csv >nul
    echo === %%m copiado a input, procesando...
    uv run --frozen python -m churn.prod run config\prod.yaml
    if errorlevel 1 goto error
  )
)
echo.
echo === Resumen (segundos por mes desde la copia, contingencia, ganancia cuando se conoce):
uv run --frozen python -m churn.prod status config\prod.yaml
pause
exit /b 0
:error
echo.
echo *** Hubo un error: copia el mensaje de arriba y pasamelo.
pause
exit /b 1
