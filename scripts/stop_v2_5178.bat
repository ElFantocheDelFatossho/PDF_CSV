@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_app_instance.ps1" -Name v2 -Root "D:\PDF CSV v2" -UseRootOutput
