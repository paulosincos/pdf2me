@echo off
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
"%~dp0venv\Scripts\python.exe" -m pdf2md %*
