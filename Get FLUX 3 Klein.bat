@echo off
title Get FLUX 3 Image Klein
cd /d "%~dp0"
"ComfyUI_py312\python_embeded\python.exe" -s tools\get_flux3.py
echo.
pause
