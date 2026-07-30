@echo off
:: 作者：晦冥
:: 切换到当前批处理文件所在的目录
cd /d "%~dp0"
start "" pythonw.exe bake_launcher_gui.py
exit