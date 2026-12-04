# 视频外挂字幕（韩语 → 中文）

把视频（直播录播）转成**中文字幕文件（.srt）**，播放器挂字幕用，不用烧进画面。

- 转写：本地 faster-whisper（走 4060Ti，免费）
- 翻译：LLM 批量翻（便宜，可选通义千问 / DeepSeek）
- 输出：`视频名.srt`，和视频放同一目录，PotPlayer / mpv / Kodi / Jellyfin / 电视盒子会自动加载

## 第一次准备（家里那台）

1. 装 **ffmpeg**，并加到 PATH（`ffmpeg -version` 能跑就行）
2. 装 Python 依赖：
   ```
   pip install -r requirements.txt
   ```
3. 建配置文件（放你的翻译 API key）：
   ```
   copy config.example.json config.json
   ```
   然后编辑 `config.json` 填 key。

## 用法

把视频**拖到 `一键转字幕.bat`** 上（或命令行 `python asr.py 视频文件`）。

流程：
```
提取音轨(16k 单声道) → 本地转写韩语 → 批量翻译中文 → 生成 .srt
```

## 说明

- **2 小时 / 6G 的视频**：转写大约 **10~25 分钟**（4060Ti，large-v3-turbo，int8）
- **显存**：8G 用 `large-v3-turbo` + `int8_float16`；如果爆显存，把 `asr.py` 的 `--model` 改成 `medium`
- **翻译钱**：2 小时约 2000~4000 句，qwen-turbo / DeepSeek 也就几毛钱
- **字幕双语**：`translate_srt.py xxx.segments.json --bilingual` 出「中文 / 原文」双行
- **直播**：实时直播没法这样弄；**录播**没问题

## 文件

- `asr.py` —— 提取音轨 + 转写（Segments JSON）
- `translate_srt.py` —— 批量翻译 + 生成 SRT
- `一键转字幕.bat` —— 拖视频上来一键跑
- `config.example.json` —— 配置模板（`config.json` 不入库）
