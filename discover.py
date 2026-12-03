# -*- coding: utf-8 -*-
"""发现其他多仓聚合地址：逐个抓取，统计源数、判断类型、抽样测可用率。"""

import json
from concurrent.futures import ThreadPoolExecutor

import build

ADULT_KW = ["成人", "福利", "激情", "里番", "麻豆", "探花", "网红", "三级", "色", "H漫", "女优"]
PAN_KW = ["网盘", "阿里", "夸克", "云盘", "迅雷", "百度", "115", "天翼", "蓝奏", "UC"]


def detect_type(sites):
    adult = pan = cms = spider = 0
    for s in sites:
        name = str(s.get("name") or "")
        api = str(s.get("api") or "")
        t = str(s.get("type"))
        if t == "3" or api.startswith("csp_") or api.endswith(".jar") or "spider" in api:
            spider += 1
        elif t in ("0", "1", "9", "10"):
            cms += 1
        if any(k in name for k in ADULT_KW):
            adult += 1
        if any(k in name for k in PAN_KW):
            pan += 1
    n = len(sites) or 1
    if adult >= max(2, n * 0.3):
        return "成人"
    if cms and spider:
        return "混合"
    if cms:
        return "采集站"
    if spider:
        return "网盘" if pan >= max(2, n * 0.5) else "爬虫源"
    return "未知"


def counts(sites):
    cms = spider = 0
    for s in sites:
        api = str(s.get("api") or "")
        t = str(s.get("type"))
        if t == "3" or api.startswith("csp_") or api.endswith(".jar") or "spider" in api:
            spider += 1
        elif t in ("0", "1", "9", "10"):
            cms += 1
    return cms, spider


def cms_apis(sites, limit=12):
    out = []
    for s in sites:
        api = s.get("api") or ""
        if api.startswith("http") and "provide/vod" in api:
            out.append(api)
        if len(out) >= limit:
            break
    return out


def _alive(api):
    sep = "&" if "?" in api else "?"
    url = build.normalize_probe_url(api + sep + "ac=list&limit=1")
    try:
        build.fetch(url, timeout=8, retries=0)
        return True
    except Exception:
        return False


def availability(sites, sample=12):
    """抽样探测直连源，返回 (可用率, 抽样数)。"""
    apis = cms_apis(sites, sample)
    if not apis:
        return None, 0
    with ThreadPoolExecutor(max_workers=12) as ex:
        res = list(ex.map(_alive, apis))
    return round(sum(res) / len(res), 3), len(res)


def probe(url):
    try:
        raw = build.fetch(url, timeout=12, retries=1)
        d = json.loads(raw.decode("utf-8", "ignore"))
        sites = d.get("sites") or []
        cms, spider = counts(sites)
        return {
            "url": url, "ok": True, "count": len(sites),
            "type": detect_type(sites), "cms": cms, "spider": spider,
            "has_spider": bool(d.get("spider")), "sites": sites,
            "lives": len(d.get("lives") or []),
        }
    except Exception:
        return {"url": url, "ok": False, "count": 0, "type": "未知",
                "cms": 0, "spider": 0, "has_spider": False, "sites": [], "lives": 0}


def probe_all(urls, workers=10):
    out = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(probe, u) for u in urls]
        for f in futs:
            try:
                out.append(f.result())
            except Exception:
                pass
    for r in out:
        if r["ok"]:
            rate, n = availability(r["sites"])
            r["avail"] = rate
            r["avail_n"] = n
    out.sort(key=lambda r: (not r["ok"], -(r.get("avail") or 0), -r["count"]))
    return out


if __name__ == "__main__":
    urls = build.load_upstreams(build.ROOT / "upstreams-extra.txt")
    for r in probe_all(urls):
        av = f"{int(r['avail']*100)}%" if r.get("avail") is not None else "—"
        print(f"{'OK ' if r['ok'] else 'BAD'} {r['type']:6} 可用{av:4} 源{r['count']:5}  {r['url']}")
