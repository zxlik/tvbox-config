# -*- coding: utf-8 -*-
"""segments.json -> 中文字幕 SRT（LLM 批量翻译，保留时间轴）。

用法：
    python translate_srt.py 视频.segments.json
    python translate_srt.py 视频.segments.json --bilingual
"""
import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = HERE / "config.json"

SYS = ("你是专业的影视字幕翻译引擎。把给定的外语台词翻译成简体中文。\n"
       "要求：\n"
       "1. 口语化、自然，像真人说话，符合中文表达习惯；\n"
       "2. 每句尽量简短（一行不超过 20 个字），方便字幕阅读；\n"
       "3. 结合上下文保持语气、人称、称呼一致；人名、地名、专有名词全片统一；\n"
       "4. 不要翻译腔：避免“被”字句、欧化长句、逐字直译；\n"
       "5. 不要加解释、不要加引号、不要加括号注释；\n"
       "6. 严格按行输出，每行格式：序号|译文。")

LINE_RE = re.compile(r"^\s*(\d+)\s*[|｜]\s*(.+?)\s*$")


def load_cfg():
    if not CFG.exists():
        print("缺 config.json，先 copy config.example.json config.json 并填 key")
        sys.exit(1)
    c = json.loads(CFG.read_text(encoding="utf-8"))
    prov = c.get("provider", "qwen")
    p = c.get(prov) or {}
    return {
        "base": p.get("base_url", ""),
        "model": c.get("model") or p.get("model", "qwen-turbo"),
        "key": c.get("key", ""),
    }


def call(cfg, prompt):
    body = json.dumps({
        "model": cfg["model"],
        "messages": [{"role": "system", "content": SYS},
                     {"role": "user", "content": prompt}],
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(cfg["base"], data=body, method="POST",
                                 headers={"Authorization": f"Bearer {cfg['key']}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode("utf-8"))
    return d["choices"][0]["message"]["content"]


def parse(text, idxs):
    got = {}
    for line in text.splitlines():
        m = LINE_RE.match(line)
        if m:
            n = int(m.group(1))
            if n in idxs:
                got[n] = m.group(2).strip()
    return got


def batch_prompt(items, i, batch, total):
    ctx = ""
    if i > 0:
        prev = items[max(0, i - 5):i]
        ctx = "上文（只供语气参考，不要翻译）：\n" + \
              "\n".join(f"{j+1}|{items[j]['text']}" for j in range(max(0, i - 5), i)) + "\n\n"
    lines = "\n".join(f"{k+1}|{items[k]['text']}" for k in range(i, min(i + batch, total)))
    return (ctx + f"翻译第 {i+1}~{min(i+batch, total)} 行，共 {total} 行：\n" + lines)


def _items_sig(items):
    return hashlib.md5(json.dumps([s.get("text", "") for s in items],
                                  ensure_ascii=False).encode("utf-8")).hexdigest()


def translate_all(cfg, items, batch, on_progress=None, cache_path=None):
    total = len(items)
    results = {}
    sig = _items_sig(items)
    if cache_path and Path(cache_path).exists():
        try:
            c = json.loads(Path(cache_path).read_text(encoding="utf-8"))
            if c.get("sig") == sig:
                results = {int(k): v for k, v in c.get("results", {}).items()}
        except Exception:  # noqa: BLE001
            results = {}

    def save_cache():
        if cache_path:
            Path(cache_path).write_text(
                json.dumps({"sig": sig, "results": results}, ensure_ascii=False),
                encoding="utf-8")

    for i in range(0, total, batch):
        chunk = list(range(i, min(i + batch, total)))
        if all((k + 1) in results for k in chunk):
            if on_progress:
                on_progress(min(1.0, min(i + batch, total) / total),
                            f"翻译 {min(i+batch,total)}/{total}（已缓存）")
            continue
        idxs = set(k + 1 for k in chunk)
        prompt = batch_prompt(items, i, batch, total)
        for attempt in range(2):
            try:
                got = parse(call(cfg, prompt), idxs)
            except Exception as e:  # noqa: BLE001
                print(f"  批次 {i+1}-{min(i+batch,total)} 出错：{e}")
                got = {}
            if len(got) >= len(chunk):
                results.update(got)
                break
            time.sleep(1)
        else:
            for k in chunk:
                results[k + 1] = items[k]["text"]  # 翻不了就保留原文
        save_cache()
        if on_progress:
            on_progress(min(1.0, min(i + batch, total) / total),
                        f"翻译 {min(i+batch,total)}/{total}")
    return results


def srt_time(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(items, tr, out, bilingual=False):
    lines = []
    for n, s in enumerate(items, 1):
        zh = tr.get(n, s["text"])
        body = f"{zh}\n{s['text']}" if bilingual else zh
        lines.append(f"{n}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{body}\n")
    Path(out).write_text("\n".join(lines), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segments")
    ap.add_argument("--provider", default="", help="覆盖 config 里的 provider")
    ap.add_argument("--model", default="")
    ap.add_argument("--batch", type=int, default=30)
    ap.add_argument("--bilingual", action="store_true", help="中文+原文双行")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    cfg = load_cfg()
    if a.model:
        cfg["model"] = a.model

    seg = json.loads(Path(a.segments).read_text(encoding="utf-8"))
    items = [s for s in seg if s.get("text")]
    print(f"共 {len(items)} 句，开始翻译（{cfg['model']}）...")
    tr = translate_all(cfg, items, a.batch,
                       on_progress=lambda p, m: print(f"  {int(p*100)}% {m}"))

    out = Path(a.out) if a.out else Path(a.segments).with_suffix(".srt")
    write_srt(items, tr, out, a.bilingual)
    print("完成 ->", out)


if __name__ == "__main__":
    main()
