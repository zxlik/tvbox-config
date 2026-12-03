# -*- coding: utf-8 -*-
"""榜单页：1) 我们在用的上游仓库；2) 自动发现的其他多仓聚合地址（类型/源数/状态）。"""

import html
import json
import re
import time

TYPE_LABEL = {"general": "采集站", "adult": "成人", "pan": "网盘"}


def short_name(url):
    m = re.search(r"githubusercontent\.com/([^/]+/[^/]+)", url)
    if m:
        return m.group(1)
    m = re.search(r"github\.io/([^/]+)", url)
    if m:
        return m.group(1)
    m = re.search(r"([a-z0-9.-]+\.(?:cn|com|vip|top|org|net|cc|dev))/", url)
    if m:
        return m.group(1)
    return url


def _avail(r):
    v = r.get("avail")
    if v is None:
        return "—"
    return f"{int(v * 100)}%"


def _badge(ok):
    if ok is True:
        return "<span class='ok'>可用</span>"
    if ok is False:
        return "<span class='bad'>不可用</span>"
    return "<span class='unk'>未测</span>"


def generate_repos(repos, extras, base_url, outdir):
    rows = []
    ok_cnt = 0
    for i, r in enumerate(repos, 1):
        name = short_name(r["url"])
        typ = TYPE_LABEL.get(r.get("type"), r.get("type") or "未知")
        ok = r.get("ok")
        if ok:
            ok_cnt += 1
        added = r.get("added")
        rows.append(
            "<tr>"
            f"<td class='rank'>{i}</td>"
            f"<td class='name'>{html.escape(name)}"
            f"<div class='url'><a href='{html.escape(r['url'])}' target='_blank' rel='noopener'>"
            f"{html.escape(r['url'])}</a></div></td>"
            f"<td>{typ}</td>"
            f"<td>{_badge(ok)}</td>"
            f"<td>{added if added is not None else '—'}</td>"
            "</tr>"
        )

    erows = []
    for i, r in enumerate(extras, 1):
        erows.append(
            "<tr>"
            f"<td class='rank'>{i}</td>"
            f"<td class='name'>{html.escape(short_name(r['url']))}"
            f"<div class='url'><a href='{html.escape(r['url'])}' target='_blank' rel='noopener'>"
            f"{html.escape(r['url'])}</a></div></td>"
            f"<td>{html.escape(r.get('type') or '未知')}"
            f"<div class='cmp'>采集 {r.get('cms', 0)} / 爬虫 {r.get('spider', 0)}</div></td>"
            f"<td>{r.get('count') if r.get('ok') else '—'}</td>"
            f"<td>{_avail(r)}</td>"
            f"<td>{_badge(r.get('ok'))}</td>"
            "</tr>"
        )

    links = "".join(
        f"<li><a href='{base_url}{n}' target='_blank' rel='noopener'>{base_url}{n}</a>"
        f"<span class='tag'>{label}</span></li>"
        for n, label in [
            ("config.lite.json", "老人版·多仓聚合"),
            ("config.self.json", "自用版·多仓聚合"),
            ("config.adult.json", "成人版"),
            ("config.pan.json", "网盘版"),
        ]
    )

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>上游仓库榜单</title>
<style>
  body {{ margin:0; padding:20px; background:#f4f6f8; color:#111;
         font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }}
  h1 {{ font-size:26px; margin:0 0 4px; }}
  h2 {{ font-size:20px; margin:26px 0 8px; }}
  .sub {{ color:#666; font-size:15px; margin-bottom:16px; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; border-radius:12px; overflow:hidden;
          box-shadow:0 1px 4px rgba(0,0,0,.08); font-size:17px; }}
  th,td {{ padding:12px 10px; text-align:left; border-bottom:1px solid #eee; }}
  th {{ background:#f0f3f7; font-size:15px; color:#555; }}
  td.rank {{ width:40px; color:#999; font-weight:700; }}
  td.name {{ font-weight:700; }}
  td .url {{ font-weight:400; font-size:12px; }}
  td .url a {{ color:#1a73e8; text-decoration:none; word-break:break-all; }}
  td .cmp {{ font-weight:400; font-size:12px; color:#999; }}
  .ok {{ color:#2e7d32; font-weight:700; }}
  .bad {{ color:#c0392b; font-weight:700; }}
  .unk {{ color:#999; font-weight:700; }}
  ul {{ list-style:none; padding:0; margin:0; background:#fff; border-radius:12px;
       box-shadow:0 1px 4px rgba(0,0,0,.08); }}
  li {{ padding:12px 14px; border-bottom:1px solid #eee; font-size:15px; }}
  li a {{ color:#1a73e8; text-decoration:none; word-break:break-all; }}
  .tag {{ display:inline-block; margin-left:8px; padding:2px 8px; border-radius:10px;
         background:#eef3fb; color:#555; font-size:13px; }}
</style>
</head>
<body>
  <h1>上游仓库榜单</h1>
  <div class="sub">生成时间：{time.strftime("%Y-%m-%d %H:%M", time.localtime())}　·　每天 03:17 自动更新　·　自用上游客 {len(repos)} 个（可用 {ok_cnt}）　·　发现其他聚合 {len(extras)} 个</div>

  <h2>① 我们在用的上游仓库</h2>
  <table>
    <tr><th>#</th><th>仓库（点链接打开源）</th><th>类型</th><th>状态</th><th>源数</th></tr>
    {''.join(rows)}
  </table>

  <h2>② 其他多仓聚合地址（自动发现）</h2>
  <table>
    <tr><th>#</th><th>地址</th><th>类型</th><th>源数</th><th>可用率</th><th>状态</th></tr>
    {''.join(erows)}
  </table>

  <h2>③ 多仓配置（把上面多个仓库聚合成一份）</h2>
  <ul>{links}</ul>
</body>
</html>
"""
    (outdir / "rank.html").write_text(doc, encoding="utf-8")
    (outdir / "rank.json").write_text(json.dumps(
        {"time": time.strftime("%Y-%m-%d %H:%M", time.localtime()),
         "repos": repos, "extras": [{k: v for k, v in e.items() if k != "sites"} for e in extras]},
        ensure_ascii=False), encoding="utf-8")
    print(f"[rank] 自用 {len(repos)} 仓库（可用 {ok_cnt}）+ 发现 {len(extras)} 个聚合，已生成 rank.html")
