# -*- coding: utf-8 -*-
"""视频/音频 -> 韩语转写 segments.json（faster-whisper + 本地 GPU）。

用法：
    python asr.py 视频文件.mp4
    python asr.py 音频.wav --model medium
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

AUDIO_SUFFIX = {".wav", ".mp3", ".m4a", ".flac", ".aac", ".ogg"}


def extract_audio(src: Path, dst: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
         "-f", "wav", str(dst)],
        check=True,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="视频或音频文件")
    ap.add_argument("--model", default="large-v3-turbo",
                    help="large-v3-turbo / large-v3 / medium / small")
    ap.add_argument("--lang", default="ko", help="ko=韩语, ja=日语, zh=中文")
    ap.add_argument("--out", default="")
    ap.add_argument("--device", default="cuda", help="cuda 或 cpu")
    ap.add_argument("--compute-type", default="int8_float16",
                    help="int8_float16 省显存；显存够可用 float16")
    ap.add_argument("--keep-audio", action="store_true")
    a = ap.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("缺 faster-whisper，先跑：pip install -r requirements.txt")
        sys.exit(1)

    src = Path(a.input)
    if not src.exists():
        print("文件不存在:", src)
        sys.exit(1)

    out = Path(a.out) if a.out else src.with_suffix(".segments.json")
    audio = src if src.suffix.lower() in AUDIO_SUFFIX else src.with_suffix(".16k.wav")

    if audio != src:
        print("[1/2] 提取音轨 ->", audio)
        extract_audio(src, audio)

    print(f"[2/2] 转写中（{a.model} / {a.device} / {a.compute_type} / {a.lang}）...")
    model = WhisperModel(a.model, device=a.device, compute_type=a.compute_type)
    segments, _info = model.transcribe(
        str(audio),
        language=a.lang,
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=True,
    )
    items = [{"start": round(s.start, 3), "end": round(s.end, 3),
              "text": s.text.strip()} for s in segments]
    out.write_text(json.dumps(items, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"完成：{len(items)} 段 -> {out}")

    if audio != src and not a.keep_audio:
        audio.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
