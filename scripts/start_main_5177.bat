@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_app_instance.ps1" -Name main -Port 5177 -Root "%~dp0.." -UseRootOutput -Restart -Open
