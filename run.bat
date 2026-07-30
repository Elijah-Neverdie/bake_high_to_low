@echo off
:: 作者：晦冥
:: 从仓库根目录启动桌面 GUI
cd /d "%~dp0"
start "" pythonw.exe "%~dp0src\bake_launcher_gui.py"
exit
