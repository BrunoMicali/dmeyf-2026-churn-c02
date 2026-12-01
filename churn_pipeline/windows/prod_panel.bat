@echo off
REM Abre el panel de seguimiento en el navegador
cd /d "%~dp0.."
uv run --frozen python -m streamlit run dashboard\prod_app.py -- --config config\prod.yaml
