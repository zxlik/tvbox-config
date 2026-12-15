# -*- coding: utf-8 -*-
"""视频/音频 -> 转写 segments.json（faster-whisper + 本地 GPU）。

用法：
    python asr.py 视频文件.mp4
    python asr.py 音频.wav --model medium
被界面调用：from asr import run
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


def run(src, model="large-v3", lang="ko", out="", device="cuda",
        compute_type="int8_float16", keep_audio=False, beam_size=5,
        vad_filter=True, on_progress=None, on_log=None):
    """返回 segments.json 路径。on_progress(0~1, 说明)。"""
    def log(m):
        if on_log:
            on_log(m)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("缺 faster-whisper，先跑：pip install -r requirements.txt")

    src = Path(src)
    if not src.exists():
        raise FileNotFoundError(f"文件不存在: {src}")

    out = Path(out) if out else src.with_suffix(".segments.json")
    audio = src if src.suffix.lower() in AUDIO_SUFFIX else src.with_suffix(".16k.wav")

    if audio != src:
        log(f"提取音轨 -> {audio}")
        extract_audio(src, audio)

    log(f"加载模型 {model}（{device} / {compute_type}）...")
    m = WhisperModel(model, device=device, compute_type=compute_type)
    log(f"开始转写（{lang}）...")

    segments, info = m.transcribe(
        str(audio), language=lang, vad_filter=vad_filter, beam_size=beam_size,
        condition_on_previous_text=True,
    )
    dur = float(getattr(info, "duration", 0) or 0)
    items = []
    for s in segments:
        items.append({"start": round(s.start, 3), "end": round(s.end, 3),
                      "text": s.text.strip()})
        if on_progress:
            p = (s.end / dur) if dur else 0.0
            on_progress(min(1.0, p),
                        f"转写 {s.end/60:.1f} / {dur/60:.1f} 分钟" if dur else "转写中")

    out.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"转写完成：{len(items)} 段 -> {out}")

    if audio != src and not keep_audio:
        audio.unlink(missing_ok=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--lang", default="ko")
    ap.add_argument("--out", default="")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--compute-type", default="int8_float16")
    ap.add_argument("--beam-size", type=int, default=5)
    ap.add_argument("--no-vad", action="store_true")
    ap.add_argument("--keep-audio", action="store_true")
    a = ap.parse_args()
    run(a.input, model=a.model, lang=a.lang, out=a.out, device=a.device,
        compute_type=a.compute_type, keep_audio=a.keep_audio,
        beam_size=a.beam_size, vad_filter=not a.no_vad,
        on_log=print, on_progress=lambda p, m: print(f"  {int(p*100)}% {m}"))


if __name__ == "__main__":
    main()
