# 视频工具：导出音轨 + 外挂字幕（外语 → 中文）

一个工具搞定：**导入视频 → 导出音轨 → 提取文字（转写）→ 翻译 → 外挂字幕**。
- 音轨导出：M4A / MP3 / WAV，可选目录，支持批量
- 转写：本地 faster-whisper（有 N 卡走显卡，没有也能用 CPU）
- 翻译：LLM 批量翻（可选通义千问 / DeepSeek）
- 输出：`视频名.srt`，和视频放同一目录，PotPlayer / mpv / Kodi / Jellyfin / 电视盒子会自动加载

## 三种用法

### A. 一键小界面（推荐）

**双击 `视频处理工具.py`** → 选择视频（可多选）→ 勾选「导出音轨 / 转写 / 翻译」→ 开始。
有进度条、阶段提示和日志。

界面「预设」可选：
- **标准（快）**：`large-v3-turbo` + beam 5，速度快；
- **高质量（慢）**：`large-v3` + beam 10 + 双语字幕 + 关闭 VAD，质量最好（推荐大剧/长视频）。

### B. 只要字幕（老界面）

**双击 `字幕工具.py`** → 选文件 → 选语言/模型 → 点「开始转字幕」。

### B. 命令行

把视频拖到 `一键转字幕.bat` 上，或：
```
python asr.py 视频.mp4
python translate_srt.py 视频.segments.json
```

## 没有 git 怎么拿

直接下打包好的 zip（解压后就是 `video-sub` 文件夹）：

**https://whhold.oss-cn-beijing.aliyuncs.com/tools/video-sub.zip**

解压后双击 `0_装环境.bat` → 填 `config.json` → 双击 `视频处理工具.py`。

## 第一次准备（家里那台）

**双击 `0_装环境.bat`** —— 它会自动检查/安装 Python、ffmpeg、pip 依赖，并生成 config.json。

装完后：
1. 用记事本编辑 `config.json`，填上翻译 key
2. 双击 `视频处理工具.py` 开始用

（如果 `0_装环境.bat` 自动装 Python/ffmpeg 失败，看它里面的提示手动装即可。）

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

- `视频处理工具.py` —— **主界面**：导出音轨 + 转写 + 翻译 + 字幕（推荐）
- `字幕工具.py` —— 仅字幕的老界面
- `asr.py` —— 提取音轨 + 转写（Segments JSON）
- `translate_srt.py` —— 批量翻译 + 生成 SRT
- `一键转字幕.bat` —— 命令行一键跑
- `config.example.json` —— 配置模板（`config.json` 不入库）
