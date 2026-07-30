@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] 打包单文件 BlenderBakeTool.exe ...
pyinstaller --noconfirm BlenderBakeTool.spec
if errorlevel 1 (
  echo 打包失败
  exit /b 1
)
echo [2/2] 复制默认 config.ini 到 dist（用户可写配置）
copy /Y config.ini dist\config.ini >nul
echo.
echo 完成: dist\BlenderBakeTool.exe
echo 首次运行会在 exe 同目录读写 config.ini
pause
