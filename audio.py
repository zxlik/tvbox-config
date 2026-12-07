# -*- coding: utf-8 -*-
"""听书推荐：读配置 → 每天挑一批 → 生成 audio-recommend.json（App 拉这个）。"""

import json
import random
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import build

CFG = build.ROOT / "audio-recommend-config.json"
VOICE = build.ROOT / "voice-config.json"


def pick_daily(slots, day):
    """按日期稳定地每天换一批（不随机，保证同一天一致）。"""
    rng = random.Random(day)
    out = []
    for s in slots:
        kws = s.get("keywords") or []
        if not kws:
            continue
        out.append({
            "id": s["id"],
            "title": s["title"],
            "desc": s.get("desc", ""),
            "cat": s.get("cat", ""),
            "keyword": kws[day % len(kws)] if len(kws) == 1 else rng.choice(kws),
            "keywords": kws,
        })
    return out


def fetch_cover(keyword):
    """去 B 站搜一下，拿第一条的封面（拿不到就空）。"""
    try:
        q = urllib.parse.urlencode({
            'search_type': 'video', 'keyword': keyword,
            'page': 1, 'page_size': 10, 'platform': 'pc',
        })
        url = "https://api.bilibili.com/x/web-interface/search/type?" + q
        raw = build.fetch(url, timeout=15, retries=2).decode("utf-8", "ignore")
        d = json.loads(raw)
        for it in (d.get("data", {}) or {}).get("result") or []:
            pic = str(it.get("pic") or "").strip()
            if pic:
                return "https:" + pic if pic.startswith("//") else pic
    except Exception:
        pass
    return ""


def qwen_line(prompt, key):
    """让千问写一句推荐语（失败就返回空）。"""
    try:
        body = json.dumps({
            "model": "qwen-turbo",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.8,
        }).encode()
        req = urllib.request.Request(
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            data=body, method="POST",
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode())
        return d["choices"][0]["message"]["content"].strip()
    except Exception:
        return ""


def enrich(daily):
    """给每个推荐配一句大白话（可选，失败不影响）。"""
    m = re.search(r'"qkey"\s*:\s*"([^"]+)"', VOICE.read_text(encoding="utf-8"))
    if not m or not m.group(1) or m.group(1).startswith("（"):
        return daily
    key = m.group(1)
    for d in daily:
        line = qwen_line(
            f"给老人写一句推荐{d['title']}的大白话，15字以内，口语，不要解释。",
            key)
        if line:
            d["line"] = line.strip("。.\n")[:40]
    return daily


def run(outdir):
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    day = int(time.strftime("%Y%m%d", time.localtime()))
    daily = pick_daily(cfg.get("slots") or [], day)
    daily = enrich(daily)
    home = []
    for it in (cfg.get("home", {}).get("items") or []):
        it = dict(it)
        it["pic"] = fetch_cover(it.get("keyword", ""))
        home.append(it)
        time.sleep(0.6)
    for s in daily:
        s["pic"] = fetch_cover(s.get("keyword", ""))
        time.sleep(0.6)
    data = {
        "time": time.strftime("%Y-%m-%d %H:%M", time.localtime()),
        "home": home,
        "slots": daily,
    }
    (outdir / "audio-recommend.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[audio] 推荐 {len(daily)} 个时段 + 首页 {len(data['home'])} 个")


if __name__ == "__main__":
    run(build.DIST)
