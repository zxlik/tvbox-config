# -*- coding: utf-8 -*-
"""采集站榜单：并发探测每个源，按 可用性/延迟/资源量/命中率 打分排名，生成 HTML。"""

import html
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import build

KEYWORDS = ["三国演义", "亮剑", "西游记"]


def probe(name, cms):
    ok = False
    lat = 0
    total = None
    try:
        url = cms + "?ac=list&limit=1"
        t0 = time.time()
        d = json.loads(build.fetch(url, timeout=8, retries=1).decode("utf-8", "ignore"))
        lat = int((time.time() - t0) * 1000)
        ok = True
        total = d.get("total")
    except Exception:
        pass

    hits = 0
    tries = 0
    for kw in KEYWORDS:
        try:
            d = json.loads(build.fetch(cms + "?wd=" + urllib.parse.quote(kw),
                                     timeout=8, retries=0).decode("utf-8", "ignore"))
            tries += 1
            if d.get("list"):
                hits += 1
        except Exception:
            pass

    score = 0
    if ok:
        score += 50
    if lat:
        score += 30 if lat < 300 else 20 if lat < 800 else 10 if lat < 1500 else 5
    if tries:
        score += int(hits / tries * 20)

    return {
        "name": name, "cms": cms, "ok": ok, "lat": lat,
        "total": total, "hits": hits, "tries": tries, "score": score,
    }


def generate(sites, outdir):
    tasks = [(s.get("name") or s.get("api"), s.get("api"))
             for s in sites
             if isinstance(s.get("api"), str) and s["api"].startswith("http")]
    results = []
    with ThreadPoolExecutor(max_workers=24) as ex:
        futs = [ex.submit(probe, n, c) for n, c in tasks]
        for f in futs:
            try:
                results.append(f.result())
            except Exception:
                pass

    results.sort(key=lambda r: (-r["score"], r["lat"] or 99999))
    ok_cnt = sum(1 for r in results if r["ok"])
    now = time.strftime("%Y-%m-%d %H:%M", time.localtime())

    rows = []
    for i, r in enumerate(results, 1):
        badge = "<span class='ok'>可用</span>" if r["ok"] else "<span class='bad'>超时/失败</span>"
        total = r["total"] if r["total"] not in (None, "") else "—"
        rows.append(
            "<tr>"
            f"<td class='rank'>{i}</td>"
            f"<td class='name'>{html.escape(str(r['name']))}"
            f"<div class='cms'>{html.escape(r['cms'])}</div></td>"
            f"<td>{r['lat'] or '—'}</td>"
            f"<td>{total}</td>"
            f"<td>{r['hits']}/{r['tries']}</td>"
            f"<td>{badge}</td>"
            f"<td class='score'>{r['score']}</td>"
            "</tr>"
        )

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>采集站榜单</title>
<style>
  body {{ margin:0; padding:20px; background:#f4f6f8; color:#111;
         font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }}
  h1 {{ font-size:26px; margin:0 0 4px; }}
  .sub {{ color:#666; font-size:15px; margin-bottom:16px; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; border-radius:12px; overflow:hidden;
          box-shadow:0 1px 4px rgba(0,0,0,.08); font-size:18px; }}
  th,td {{ padding:12px 10px; text-align:left; border-bottom:1px solid #eee; }}
  th {{ background:#f0f3f7; font-size:15px; color:#555; }}
  td.rank {{ width:44px; color:#999; font-weight:700; }}
  td.name {{ font-weight:700; font-size:18px; }}
  td .cms {{ font-weight:400; font-size:12px; color:#999; word-break:break-all; }}
  td.score {{ font-weight:800; color:#1a73e8; }}
  .ok {{ color:#2e7d32; font-weight:700; }}
  .bad {{ color:#c0392b; font-weight:700; }}
  tr:nth-child(-n+3) td.name {{ color:#1a73e8; }}
</style>
</head>
<body>
  <h1>采集站榜单</h1>
  <div class="sub">生成时间：{now}　共 {len(results)} 个源，可用 {ok_cnt} 个　打分＝可用50＋延迟30＋命中率20</div>
  <table>
    <tr><th>#</th><th>源</th><th>延迟ms</th><th>资源量</th><th>命中</th><th>状态</th><th>分</th></tr>
    {''.join(rows)}
  </table>
</body>
</html>
"""
    (outdir / "rank.html").write_text(doc, encoding="utf-8")
    (outdir / "rank.json").write_text(json.dumps(
        {"time": now, "ok": ok_cnt, "total": len(results), "list": results},
        ensure_ascii=False), encoding="utf-8")
    print(f"[rank] {len(results)} 个源，可用 {ok_cnt}，已生成 rank.html / rank.json")


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else "config.self.json"
    d = json.loads((build.DIST / src).read_text(encoding="utf-8"))
    generate(d["sites"], build.DIST)
