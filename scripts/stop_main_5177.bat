@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_app_instance.ps1" -Name main -Root "%~dp0.." -UseRootOutput
