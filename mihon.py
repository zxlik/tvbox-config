# -*- coding: utf-8 -*-
"""Mihon 扩展：抓 Keiyoushi 索引 → 分类 → 探活 → 出清单页 + 自建扩展仓库。"""

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

import build

INDEX_URL = "https://cdn.jsdelivr.net/gh/keiyoushi/extensions@main/index.json"

# APK 托管在 Pages（OSS 公网禁止分发 .apk）；图标放 OSS（国内稳）
PAGES_ROOT = "https://zxlik.github.io/tvbox-config/"
OSS_ROOT = "https://whhold.oss-cn-beijing.aliyuncs.com/"
PAGES_BASE = PAGES_ROOT + "mihon/"
OSS_ICON_BASE = OSS_ROOT + "mihon/icon/"
# 兵怫签名指纹（我们转宿的是 Keiyoushi 的 APK，必须用他们的）
KEYIOUSHI_FP = "9add655a78e96c4ec7a53ef89dccb557cb5d767489fac5e785d671a5a75d4da2"

# 自建仓库最多托管多少个扩展（APK 要下载托管，太多会拖慢构建）
REPO_LIMIT = 200
PROBE_SAMPLE = 2
PROBE_TIMEOUT = 5
PROBE_WORKERS = 24

CAT_JA = "日漫"
CAT_KO = "韩漫"
CAT_ZH = "国漫"
CAT_NSFW = "18+"

# 分类配额：日漫 > 韩漫 > 18+ > 国漫
REPO_QUOTA = [(CAT_JA, 80), (CAT_KO, 40), (CAT_NSFW, 60), (CAT_ZH, 20)]

# 语言字段全是 all 时，用名字/域名猜分类（具体关键词在前，泛化在后）
KO_KW = ["manhwa", "webtoon", "hanman", "kaver", "naver", "kakao", "lezhin",
         "tapas", "bomtoon", "ridibooks", "toonkor", "toonlove", "manatoki",
         "newtoki", "mangaju", "manhuaga", "korean", "mangaen", "manhwaga"]
JA_KW = ["jmanga", "piccoma", "bookwalker", "ebookjapan", "alphapolis",
         "comic-action", "bigcomics", "sunday", "champion", "morning",
         "evening", "shonen", "shounen", "kodansha", "shueisha", "mangadex"]
ZH_KW = ["manhua", "dongman", "guoman", "bilibili", "ac.qq", "kuaikan",
         "u17", "yaoman", "mangatoon", "dajiaochong", "manhuaren", "copymanga",
         "dmzj", "imanhua", "xmanhua", "ohmanhua", "guomanhua", "manhuajia"]


def fetch_index():
    raw = build.fetch(INDEX_URL, timeout=90, retries=2)
    d = json.loads(raw.decode("utf-8", "ignore"))
    return d.get("extensionList", {}).get("extensions") or []


def langs_of(e):
    return {str(s.get("language") or "") for s in (e.get("sources") or [])}


def classify(e):
    langs = langs_of(e)
    cw = e.get("contentWarning") or ""
    cats = []
    if "ja" in langs:
        cats.append(CAT_JA)
    if "ko" in langs:
        cats.append(CAT_KO)
    if langs & {"zh", "zh-Hans", "zh-Hant"}:
        cats.append(CAT_ZH)
    if not cats:  # 语言全是 all，用名字/域名猜
        text = (str(e.get("name") or "") + " " + " ".join(
            str(s.get("homeUrl") or "") for s in (e.get("sources") or []))).lower()
        if any(k in text for k in KO_KW):
            cats.append(CAT_KO)
        elif any(k in text for k in ZH_KW):
            cats.append(CAT_ZH)
        elif any(k in text for k in JA_KW):
            cats.append(CAT_JA)
    if cw == "CONTENT_WARNING_NSFW":
        cats.append(CAT_NSFW)
    return cats


def primary_lang(e):
    langs = langs_of(e) - {"all"}
    if len(langs) == 1:
        return langs.pop()
    return "all"


def probe_url(url):
    """探活：要求源站返回真实页面（不是一片空白/错误页）。"""
    try:
        req = Request(url, headers={
            "User-Agent": build.UA, "Accept": "*/*", "Connection": "close"})
        with urlopen(req, timeout=PROBE_TIMEOUT, context=build._PROBE_SSL) as resp:
            body = resp.read(8192)
        return len(body) >= 100
    except Exception:
        return False


def probe_sources(sources):
    """抽样探测源站是否在线。返回 (在线数, 探测数)。"""
    urls = []
    for s in sources or []:
        u = s.get("homeUrl") or s.get("baseUrl") or ""
        if u.startswith("http"):
            urls.append(u)
        if len(urls) >= PROBE_SAMPLE:
            break
    if not urls:
        return None, 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(probe_url, urls))
    return sum(res), len(res)


def keiyoushi_fingerprint():
    try:
        d = json.loads(build.fetch(
            "https://cdn.jsdelivr.net/gh/keiyoushi/extensions@main/repo.json",
            timeout=30, retries=1).decode("utf-8", "ignore"))
        return (d.get("meta") or {}).get("signingKeyFingerprint") or KEYIOUSHI_FP
    except Exception:
        return KEYIOUSHI_FP


def build_list():
    exts = fetch_index()
    out = []
    for e in exts:
        res = e.get("resources") or {}
        apk = res.get("apkUrl") or ""
        srcs = e.get("sources") or []
        cats = classify(e)
        out.append({
            "name": e.get("name") or "",
            "pkg": e.get("packageName") or "",
            "apk": apk,
            "icon": res.get("iconUrl") or "",
            "version": e.get("versionName") or "",
            "code": e.get("versionCode") or 0,
            "lang": primary_lang(e),
            "cats": cats,
            "nsfw": 1 if (e.get("contentWarning") or "") == "CONTENT_WARNING_NSFW" else 0,
            "cw": e.get("contentWarning") or "CONTENT_WARNING_SAFE",
            "sources": srcs[:4],
        })
    # 探活
    with ThreadPoolExecutor(max_workers=PROBE_WORKERS) as ex:
        futs = {ex.submit(probe_sources, x["sources"]): i for i, x in enumerate(out)}
        for f in futs:
            i = futs[f]
            try:
                ok, n = f.result()
            except Exception:
                ok, n = None, 0
            out[i]["alive"] = ok
            out[i]["alive_n"] = n
    out.sort(key=lambda x: (-(x["alive"] or 0), -(len(x["cats"]) > 0), x["name"]))
    return out


def render_html(items, hosted=None):
    hosted = hosted or {}
    total = len(items)
    alive = sum(1 for x in items if x.get("alive"))
    nsfw = sum(1 for x in items if x["nsfw"])
    cats = ["日漫", "韩漫", "国漫", "18+"]
    cnt = {c: sum(1 for x in items if c in x["cats"]) for c in cats}

    rows = []
    for x in items:
        tag = "".join(f"<span class='tag {'t18' if c==CAT_NSFW else ''}'>{c}</span>" for c in x["cats"]) or "<span class='tag'>其他</span>"
        if x.get("alive") is None:
            st = "<span class='unk'>未测</span>"
        elif x["alive"]:
            st = "<span class='ok'>在线</span>"
        else:
            st = "<span class='bad'>离线</span>"
        src = x["sources"][0] if x["sources"] else {}
        home = src.get("homeUrl") or src.get("baseUrl") or ""
        home_html = f"<a href='{html.escape(home)}' target='_blank' rel='noopener'>{html.escape(home)}</a>" if home else "—"
        apk_name = x["apk"].rsplit("/", 1)[-1]
        if x["pkg"] in hosted:
            apk_url = f"{PAGES_BASE}apk/{apk_name}"
            install = f"<a class='apk' href='{html.escape(apk_url)}' target='_blank' rel='noopener'>下载</a>"
        else:
            install = (f"<a class='apk proxy' href='{html.escape(x['apk'])}' target='_blank' rel='noopener'>"
                       f"下载·代理</a>") if x["apk"] else "—"
        icon = (f"<img class='ic' src='{html.escape(OSS_ICON_BASE + x['pkg'] + '.png')}' loading='lazy' alt=''>"
                if x["pkg"] in hosted else "")
        rows.append(
            "<tr class='row' data-cats='" + " ".join(x["cats"]) + "' data-alive='" +
            ("1" if x.get("alive") else ("0" if x.get("alive") is not None else "x")) + "'>"
            f"<td class='name'>{icon}{html.escape(x['name'])}"
            f"<div class='pkg'>{html.escape(x['pkg'])}</div></td>"
            f"<td>{tag}</td>"
            f"<td class='lang'>{html.escape(x['lang'])}</td>"
            f"<td class='home'>{home_html}</td>"
            f"<td class='ver'>{html.escape(x['version'])}</td>"
            f"<td>{st}</td>"
            f"<td class='src'>{len(x['sources'])}</td>"
            f"<td>{install}</td>"
            "</tr>"
        )

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mihon 扩展清单</title>
<style>
  body {{ margin:0; padding:16px; background:#f4f6f8; color:#111;
         font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }}
  h1 {{ font-size:24px; margin:0 0 4px; }}
  .sub {{ color:#666; font-size:14px; margin-bottom:12px; }}
  .bar {{ margin:10px 0 14px; }}
  .bar button {{ margin:0 6px 6px 0; padding:7px 14px; border:1px solid #d0d7de; background:#fff;
                border-radius:20px; font-size:14px; cursor:pointer; }}
  .bar button.on {{ background:#1a73e8; color:#fff; border-color:#1a73e8; }}
  .bar input {{ padding:8px 12px; border:1px solid #d0d7de; border-radius:8px; font-size:14px; width:220px; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; border-radius:12px; overflow:hidden;
          box-shadow:0 1px 4px rgba(0,0,0,.08); font-size:15px; }}
  th,td {{ padding:10px 8px; text-align:left; border-bottom:1px solid #eee; vertical-align:top; }}
  th {{ background:#f0f3f7; font-size:13px; color:#555; position:sticky; top:0; }}
  td.name {{ font-weight:700; min-width:150px; }}
  td.name .ic {{ width:22px; height:22px; border-radius:5px; vertical-align:-6px; margin-right:6px; }}
  td .pkg {{ font-weight:400; font-size:11px; color:#999; word-break:break-all; }}
  td.home {{ font-size:12px; max-width:220px; word-break:break-all; }}
  td.home a {{ color:#1a73e8; text-decoration:none; }}
  td.ver {{ color:#777; font-size:13px; }}
  td.src {{ color:#777; }}
  .tag {{ display:inline-block; margin:1px 3px 1px 0; padding:1px 7px; border-radius:9px;
         background:#eef3fb; color:#444; font-size:12px; }}
  .tag.t18 {{ background:#fdecef; color:#c0392b; }}
  .ok {{ color:#2e7d32; font-weight:700; }}
  .bad {{ color:#c0392b; font-weight:700; }}
  .unk {{ color:#999; font-weight:700; }}
  a.apk {{ color:#1a73e8; text-decoration:none; font-weight:700; }}
  a.apk.proxy {{ color:#b26a00; }}
  .box {{ background:#fff; border-radius:12px; padding:12px 14px; margin-top:18px;
         box-shadow:0 1px 4px rgba(0,0,0,.08); font-size:14px; }}
  .box code {{ background:#f0f3f7; padding:2px 6px; border-radius:6px; word-break:break-all; }}
</style>
</head>
<body>
  <h1>Mihon 扩展清单</h1>
  <div class="sub">数据源 Keiyoushi　·　生成时间 {time.strftime("%Y-%m-%d %H:%M", time.localtime())}
      　·　共 {total} 个，在线 {alive} 个，18+ {nsfw} 个</div>
  <div class="bar" id="bar">
    <button data-f="all" class="on">全部</button>
    <button data-f="日漫">日漫 {cnt['日漫']}</button>
    <button data-f="韩漫">韩漫 {cnt['韩漫']}</button>
    <button data-f="国漫">国漫 {cnt['国漫']}</button>
    <button data-f="18+">18+ {cnt['18+']}</button>
    <button data-f="alive">在线</button>
    <input id="q" placeholder="搜名字 / 源站…">
  </div>
  <table>
    <tr><th>名称</th><th>分类</th><th>语言</th><th>源站</th><th>版本</th><th>状态</th><th>源数</th><th>安装</th></tr>
    {''.join(rows)}
  </table>
  <div class="box">
    <b>自建仓库（在 Mihon 里添加这一条地址）</b><br>
    <code>{PAGES_BASE}repo.json</code><br>
    添加后 App 内即可浏览/一键装这份精选（约 {REPO_LIMIT} 个）。
  </div>
<script>
  const rows=[...document.querySelectorAll('tr.row')];
  let f='all', q='';
  function apply(){{
    rows.forEach(r=>{{
      const cats=r.dataset.cats, alive=r.dataset.alive;
      let ok = f==='all' ? true : (f==='alive' ? alive==='1' : cats.includes(f));
      if(q && (r.textContent||'').toLowerCase().indexOf(q)<0) ok=false;
      r.style.display = ok?'':'none';
    }});
  }}
  document.getElementById('bar').addEventListener('click',e=>{{
    if(e.target.tagName!=='BUTTON')return;
    document.querySelectorAll('#bar button').forEach(b=>b.classList.remove('on'));
    e.target.classList.add('on'); f=e.target.dataset.f; apply();
  }});
  document.getElementById('q').addEventListener('input',e=>{{q=e.target.value.toLowerCase();apply();}});
</script>
</body>
</html>
"""
    return doc


def write_repo(items, outdir, subdir="mihon"):
    """挑精选，下载 APK 托管，生成 repo.json + index.min.json。"""
    cand = [x for x in items if x["cats"] and x.get("alive") and x["apk"]]
    cand.sort(key=lambda x: (x["nsfw"], x["name"]))  # 同桶里非 18+ 优先
    picked, used = [], set()
    for cat, n in REPO_QUOTA:
        c = 0
        for x in cand:
            if x["pkg"] in used:
                continue
            if cat in x["cats"]:
                picked.append(x)
                used.add(x["pkg"])
                c += 1
                if c >= n:
                    break
    for x in cand:  # 配额没满就补齐
        if len(picked) >= REPO_LIMIT:
            break
        if x["pkg"] not in used:
            picked.append(x)
            used.add(x["pkg"])
    apk_dir = outdir / subdir / "apk"
    apk_dir.mkdir(parents=True, exist_ok=True)
    icon_dir = outdir / subdir / "icon"
    icon_dir.mkdir(parents=True, exist_ok=True)

    def dl(x):
        """下载 APK + 图标，返回 (apk文件名, 图标文件名)；APK 失败则返回 (None, None)。"""
        name = x["apk"].rsplit("/", 1)[-1]
        dest = apk_dir / name
        if not dest.exists() or dest.stat().st_size == 0:
            try:
                dest.write_bytes(build.fetch(x["apk"], timeout=60, retries=2))
            except Exception:
                return None, None
        icon_name = None
        if x.get("icon"):
            ifdest = icon_dir / (x["pkg"] + ".png")
            if not (ifdest.exists() and ifdest.stat().st_size > 0):
                try:
                    data = build.fetch(x["icon"], timeout=30, retries=1)
                    if data[:8].startswith(b"\x89PNG") or data[:3] == b"\xff\xd8\xff":
                        ifdest.write_bytes(data)
                except Exception:
                    data = b""
            if ifdest.exists() and ifdest.stat().st_size > 0:
                icon_name = ifdest.name
        return name, icon_name

    entries, hosted = [], {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(dl, x): x for x in picked}
        for f in futs:
            x = futs[f]
            try:
                name, icon_name = f.result()
            except Exception:
                name, icon_name = None, None
            if not name:
                continue
            hosted[x["pkg"]] = name
            entries.append({
                "name": x["name"],
                "packageName": x["pkg"],
                "resources": {
                    "apkUrl": PAGES_ROOT + subdir + "/apk/" + name,
                    "iconUrl": OSS_ROOT + subdir + "/icon/" + x["pkg"] + ".png",
                },
                "extensionLib": (x["version"].rsplit(".", 1)[0] if x["version"] else "1.0"),
                "versionCode": int(x["code"] or 0),
                "versionName": x["version"],
                "contentWarning": x["cw"],
                "sources": [
                    {"id": int(s.get("id") or 0),
                     "name": s.get("name") or x["name"],
                     "language": str(s.get("language") or "all"),
                     "homeUrl": s.get("homeUrl") or ""}
                    for s in (x["sources"] or [])[:4]
                ],
            })

    fp = keiyoushi_fingerprint()
    # v2 仓库：图标/APK 用绝对地址（图标走 OSS，APK 走 Pages）
    store = {
        "name": "zxlik 精选扩展",
        "badgeLabel": "ZXL",
        "signingKey": fp,
        "contact": {"website": "https://zxlik.github.io/tvbox-config/", "discord": None},
        "iconUrl": None,
        "extensionList": {"extensions": entries},
    }
    (outdir / subdir / "store.json").write_text(
        json.dumps(store, ensure_ascii=False), encoding="utf-8")
    (outdir / subdir / "repo.json").write_text(json.dumps({
        "index_v2": PAGES_BASE + subdir + "/store.json",
        "meta": {
            "name": "zxlik 精选扩展",
            "shortName": "ZXL",
            "website": "https://zxlik.github.io/tvbox-config/",
            "signingKeyFingerprint": fp,
        },
    }, ensure_ascii=False), encoding="utf-8")
    return len(entries), hosted


def run(outdir, base=None):
    items = build_list()
    n, hosted = write_repo(items, outdir)
    (outdir / "mihon.html").write_text(render_html(items, hosted), encoding="utf-8")
    print(f"[mihon] 清单 {len(items)} 个（在线 {sum(1 for x in items if x.get('alive'))}），"
          f"自建仓库收录 {n} 个，托管图标 {len(hosted)} 个")

    # 中文专用仓库（中文内容 + 国内能直连）
    pkgfile = build.ROOT / "mihon-zh-packages.txt"
    if pkgfile.exists():
        pkgs = {l.strip() for l in pkgfile.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.startswith("#")}
        zh = [x for x in items if x.get("pkg") in pkgs]
        if zh:
            n2, _ = write_repo(zh, outdir, subdir="mihon-zh")
            print(f"[mihon-zh] 中文仓库收录 {n2} 个")


if __name__ == "__main__":
    run(build.DIST, "https://zxlik.github.io/tvbox-config/")
