@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (
  echo 用法：把视频文件拖到这个 bat 上
  pause
  exit /b 1
)
echo === 1/3 提取音轨 + 转写 ===
python asr.py %1
if errorlevel 1 pause & exit /b 1

set "SEG=%~dpn1.segments.json"
echo === 2/3 翻译 ===
python translate_srt.py "%SEG%"
if errorlevel 1 pause & exit /b 1

echo === 3/3 完成 ===
echo 字幕已生成：%~n1.srt
echo 把它和视频放在同一目录，PotPlayer / mpv / Kodi 会自动加载
pause
