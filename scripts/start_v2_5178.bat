@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_app_instance.ps1" -Name v2 -Port 5178 -Root "D:\PDF CSV v2" -UseRootOutput -Restart -Open
