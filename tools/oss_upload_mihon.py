# -*- coding: utf-8 -*-
"""把 Mihon 自建仓库（repo.json / index.min.json / apk / icon）同步到阿里云 OSS。

用法：设置环境变量 OSS_AK / OSS_SK 后运行
    python tools/oss_upload_mihon.py
"""
import mimetypes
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

CTYPE = {
    ".apk": "application/vnd.android.package-archive",
    ".png": "image/png",
    ".json": "application/json",
    ".webp": "image/webp",
}


def main():
    if not AK or not SK:
        print("无 OSS 凭据，跳过")
        return 1
    if not SRC.exists():
        print("dist/mihon 不存在，跳过")
        return 1
    bucket = oss2.Bucket(oss2.Auth(AK, SK), ENDPOINT, BUCKET)
    n = 0
    for p in sorted(SRC.rglob("*")):
        if not p.is_file():
            continue
        key = PREFIX + p.relative_to(SRC).as_posix()
        ct = CTYPE.get(p.suffix.lower()) or mimetypes.guess_type(key)[0] \
            or "application/octet-stream"
        bucket.put_object(key, p.read_bytes(), headers={
            "Content-Type": ct,
            "Cache-Control": "max-age=3600",
        })
        n += 1
    print(f"[oss] mihon 上传 {n} 个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
