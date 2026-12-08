# -*- coding: utf-8 -*-
"""把 Mihon 自建仓库的图标同步到阿里云 OSS（国内稳）。

APK 不在这里（OSS 公网禁止分发 .apk），APK 走 GitHub Pages。
用法：设置环境变量 OSS_AK / OSS_SK 后运行
    python tools/oss_upload_mihon.py
"""
import os
import pathlib
import sys

try:
    import oss2
except ImportError:
    print("缺少 oss2，请先 pip install oss2")
    sys.exit(1)

AK = os.environ.get("OSS_AK", "")
SK = os.environ.get("OSS_SK", "")
ENDPOINT = "https://oss-cn-beijing.aliyuncs.com"
BUCKET = "whhold"
SRC = pathlib.Path("dist/mihon")
PREFIX = "mihon/"
SRC_ZH = pathlib.Path("dist/mihon-zh")
PREFIX_ZH = "mihon-zh/"


def main():
    if not AK or not SK:
        print("无 OSS 凭据，跳过")
        return 1
    bucket = oss2.Bucket(oss2.Auth(AK, SK), ENDPOINT, BUCKET)
    n = 0
    for src, pre in ((SRC_ZH, PREFIX_ZH), (SRC, PREFIX)):
        if not src.exists():
            continue
        for p in sorted(src.glob("icon/*.png")):
            key = pre + "icon/" + p.name
            bucket.put_object(key, p.read_bytes(), headers={
                "Content-Type": "image/png",
                "Cache-Control": "max-age=86400",
            })
            n += 1
    print(f"[oss] mihon 图标上传 {n} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
