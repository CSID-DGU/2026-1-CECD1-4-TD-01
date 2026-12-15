@echo off
set "PYTHON_DIR=C:\Users\baak_jun\Downloads\OnMomHome-Decompile\python-3.12"
set "CLEAN_DIR=C:\Users\baak_jun\Downloads\OnMomHome-Decompile\clean_run"
set "PATH=%PYTHON_DIR%;%PYTHON_DIR%\Scripts;%PATH%"

cd "%CLEAN_DIR%"
"%PYTHON_DIR%\python.exe" -c "import ip_hook; import runpy; runpy.run_module('main', run_name='__main__')"
pause