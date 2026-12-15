@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   视频转字幕工具 · 一键装环境
echo ============================================
echo.

echo [1/4] 检查 Python ...
where python >nul 2>nul
if errorlevel 1 (
  echo   没检测到 Python，尝试用 winget 安装 ...
  where winget >nul 2>nul
  if errorlevel 1 (
    echo   [需要手动] 请下载安装 Python 3.12:
    echo     https://www.python.org/downloads/windows/
    echo     安装时务必勾选 "Add Python to PATH"
    pause & exit /b 1
  )
  winget install -e --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements
) else (
  echo   OK
)

echo [2/4] 检查 ffmpeg ...
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo   没检测到 ffmpeg，开始下载到本目录 ...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' -OutFile 'ffmpeg.zip'"
  powershell -NoProfile -Command "Expand-Archive -Path 'ffmpeg.zip' -DestinationPath 'ffmpeg' -Force"
  del /q ffmpeg.zip
  echo   ffmpeg 已解压到 ffmpeg\ 目录
  echo   建议手动把它加进 PATH：ffmpeg\ffmpeg-master-latest-win64-gpl\bin
  echo   （或者重启电脑后运行：setx PATH "%%PATH%%;%%cd%%\ffmpeg\ffmpeg-master-latest-win64-gpl\bin"）
) else (
  echo   OK
)

echo [3/4] 安装 Python 依赖 ...
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo   装依赖失败，检查网络后重跑
  pause & exit /b 1
)

echo [4/4] 生成配置文件 ...
if not exist config.json (
  copy /y config.example.json config.json >nul
  echo   已生成 config.json，请用记事本打开填上翻译 key
) else (
  echo   config.json 已存在，跳过
)

echo.
echo ============================================
echo   装好了
echo   下一步：编辑 config.json 填 key，然后双击 视频处理工具.py
echo ============================================
pause
