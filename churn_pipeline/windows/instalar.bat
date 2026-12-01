@echo off
REM Instala uv (si falta) y el entorno del pipeline con las versiones fijadas en uv.lock (una sola vez)
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 (
  echo Instalando uv...
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
uv sync --frozen
uv run --frozen python -c "import polars, lightgbm; print('entorno listo:', polars.__version__, lightgbm.__version__)"
echo.
echo Listo. Siguiente paso: windows\prod_init.bat
pause
