# -*- coding: utf-8 -*-
"""能播检测：在本机网络下，端到端测每个源（搜剧→拿播放地址→真能下）。

用法：
    python 能播检测.py
会生成：
    能播源.json   —— 只留能播的源（可直接导入 TVBox/影视仓）
    能播源.txt    —— 人看的清单
并上传到我们自己的 OSS，打印一个能直接填进盒子的地址。

注意：必须在「你平时看电视的那个网络」下跑（不要开 VPN），
      这样测出来的才是不用 VPN 就能看的。
"""
import concurrent.futures
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
KW = "三国演义"
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def get(url, timeout=10):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Connection": "close",
        "Referer": "https://www.bilibili.com/",
    })
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return r.read(), r.status


def test_source(s):
    api = (s.get("api") or "").rstrip("/")
    if not api.startswith("http"):
        return False, "非 http"
    sep = "&" if "?" in api else "?"
    try:
        raw, _ = get(api + sep + "wd=" + urllib.parse.quote(KW))
        d = json.loads(raw.decode("utf-8", "ignore"))
        lst = d.get("list") or []
        if not lst:
            return False, "搜索无结果"
        vid = lst[0].get("vod_id")
        raw2, _ = get(api + sep + "ac=detail&ids=" + str(vid))
        d2 = json.loads(raw2.decode("utf-8", "ignore"))
        vods = (d2.get("list") or [{}])[0]
        play = vods.get("vod_play_url") or ""
        urls = [u.split("$", 1)[-1] for u in play.split("#") if "$" in u]
        if not urls:
            return False, "无播放地址"
        body, st = get(urls[0], timeout=12)
        head = body[:300].lstrip()
        if st == 200 and (len(body) > 2048 or head.startswith(b"#EXTM3U")
                          or b".m3u8" in body[:800]):
            return True, "能播"
        if st in (403, 401):
            return False, "被拒(%d)" % st
        if st >= 500:
            return False, "源站错误(%d)" % st
        return False, "拿不到视频(%dB)" % len(body)
    except urllib.error.HTTPError as e:
        return False, "HTTP %s" % e.code
    except Exception as e:
        return False, type(e).__name__


def _oss_creds():
    """从环境变量或本地 tools/.oss_account 读密钥（不入库）。"""
    ak = os.environ.get("OSS_AK", "")
    sk = os.environ.get("OSS_SK", "")
    if ak and sk:
        return ak, sk
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, ".oss_account")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            if line.startswith("OSS_AK="):
                ak = line.split("=", 1)[1].strip()
            elif line.startswith("OSS_SK="):
                sk = line.split("=", 1)[1].strip()
    return ak, sk


def upload_oss(path):
    """把结果传到我们自己的 OSS，返回可直接填进盒子的地址。"""
    try:
        import oss2
    except ImportError:
        print("（没装 oss2，跳过上传；要上传先 pip install oss2）")
        return None
    ak, sk = _oss_creds()
    if not ak or not sk:
        print("（没配 OSS 密钥，跳过上传；在 tools/.oss_account 里填 OSS_AK / OSS_SK）")
        return None
    try:
        b = oss2.Bucket(oss2.Auth(ak, sk),
                        "https://oss-cn-beijing.aliyuncs.com", "whhold")
        key = "tvbox/config.playable.json"
        b.put_object(key, open(path, "rb").read(), headers={
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
        })
        return "https://whhold.oss-cn-beijing.aliyuncs.com/" + key
    except Exception as e:
        print("上传失败:", e)
        return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cfg_path = os.path.join(here, "..", "dist", "config.self.json")
    if not os.path.exists(cfg_path):
        print("找不到 dist/config.self.json，先把配置下载到 dist 再跑")
        return
    cfg = json.loads(open(cfg_path, encoding="utf-8").read())
    sites = cfg.get("sites", [])
    print("共 %d 个源，开始测（大概 1~3 分钟）...\n" % len(sites))

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(test_source, s): s for s in sites}
        for f in futs:
            s = futs[f]
            ok, msg = f.result()
            results.append((ok, msg, s))

    ok_sites = [s for ok, _, s in results if ok]
    print("能播: %d / %d\n" % (len(ok_sites), len(results)))

    out = dict(cfg)
    out["sites"] = ok_sites
    with open(os.path.join(here, "能播源.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    with open(os.path.join(here, "能播源.txt"), "w", encoding="utf-8") as f:
        f.write("能播的源（%d 个）\n\n" % len(ok_sites))
        for s in ok_sites:
            f.write("  %s\n      %s\n" % (s.get("name", ""), s.get("api", "")))
        f.write("\n\n不能播的：\n")
        for ok, msg, s in results:
            if not ok:
                f.write("  %-24s %s\n" % (s.get("name", "")[:24], msg))

    print("已生成：tools/能播源.json（可直接导入盒子）")
    url = upload_oss(os.path.join(here, "能播源.json"))
    if url:
        print("\n⭐ 把这个地址填进盒子（影视TV / AVBox 的配置地址）：")
        print("   " + url)


if __name__ == "__main__":
    main()
