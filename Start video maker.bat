@echo off
title Mount Kenya News video maker
python "%~dp0app\server.py"
if errorlevel 1 pause
