"""把原稿頁面圖與單篇分享圖上傳到 Cloudflare R2（或其他 S3 相容物件儲存）。

    python3 pipeline/tools/upload_pages.py            # 預演：列出要上傳的檔案與大小，不連線
    python3 pipeline/tools/upload_pages.py --yes      # 實際上傳（需要 boto3 與金鑰）
    python3 pipeline/tools/upload_pages.py --yes --check-remote   # 另外以 HEAD 比對遠端，補傳遺失的物件
    python3 pipeline/tools/upload_pages.py --yes --prune  # 另外刪除遠端多餘的物件（舊版搜尋索引、已不能公開的頁）

設定：
  pipeline/config.toml（或 config.local.toml）的 [pages]：bucket、endpoint、cache_control、base_url。
  金鑰只從環境變數讀取，不放進 repo：
    R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY（R2 → Manage R2 API Tokens 建立，權限 Object Read & Write，
    只限這個 bucket）。也可以放在不進 git 的 pipeline/.env（每行 KEY=VALUE）。
  需要：pip3 install boto3

行為：
  - 物件路徑與 data/ 底下相同（pages/<年>/<檔案代號>-p<頁>.avif，縮圖為 .thumb.avif），所以公開網址＝base_url＋相對路徑。
  - 只上傳新增或內容有變的檔案：以 MD5 比對本機紀錄 data/pages/uploaded.json（上傳成功才寫入）。
  - 單篇分享圖（data/og/p/<id>.jpg，由 site 的 DEPLOY=1 建置產生）同樣上傳，物件路徑 og/p/<id>.jpg。
  - 搜尋索引（data/pagefind/，同樣由 DEPLOY=1 建置產生）上傳到 pagefind/。有內容雜湊的檔
    （fragment/、index/、filter/、*.pf_meta）長期快取；入口檔與程式檔只快取 5 分鐘，新版上傳後很快生效。
    R2 需設定 CORS，允許網站網域讀取（見 docs/DEPLOY.md）。
  - 口述歷史的原音（data/audio/*.m4a，由 build_oral_audio.py 產生，只含文字稿收錄的時段）上傳到 audio/，
    檔名含內容雜湊，長期快取。
  - Content-Type 依副檔名（image/avif、image/jpeg）；Cache-Control 依設定。
  - 預設不刪除遠端物件；加 --prune 才刪除本機已不存在或已不能公開的物件（以上傳紀錄為準）。
  - 上傳前檢查每張原稿頁面圖都有塗白紀錄（data/pages/redactions.tsv），沒有的不上傳；
    沒有文字層（塗白數 -1）的頁要人工確認後列進 data/pages/reviewed.tsv 才上傳（abec/pages.py 的 publishable）。
    分享圖只含公開的詮釋資料（題目、作者、年份），不需要塗白紀錄。
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import config, pages  # noqa: E402

DATA = config.REPO / "data"
PAGES = DATA / "pages"
OG = DATA / "og" / "p"
PAGEFIND = DATA / "pagefind"
AUDIO = DATA / "audio"
CONTENT_TYPE = {".avif": "image/avif", ".jpg": "image/jpeg", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".json": "application/json", ".m4a": "audio/mp4"}
IMMUTABLE = "public, max-age=31536000, immutable"
WORKERS = 16  # 同時上傳的檔案數


def _cache_control(p: Path, default: str) -> str:
    if AUDIO in p.parents:
        return IMMUTABLE  # 檔名含內容雜湊（build_oral_audio.py）
    if PAGEFIND in p.parents:
        hashed = p.parent.name in ("fragment", "index", "filter") or p.suffix == ".pf_meta"
        return IMMUTABLE if hashed else "public, max-age=300"
    return default
MANIFEST = PAGES / "uploaded.json"


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def _load_env():
    env = config.PIPELINE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def plan():
    uploaded = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    redacted = pages.publishable(DATA)
    todo, skipped, unchanged = [], [], 0
    local = set()
    files = sorted(PAGES.rglob("*.avif")) + (sorted(OG.glob("*.jpg")) if OG.exists() else []) \
        + (sorted(f for f in PAGEFIND.rglob("*") if f.is_file()) if PAGEFIND.exists() else []) \
        + (sorted(AUDIO.glob("*.m4a")) if AUDIO.exists() else [])
    for p in files:
        rel = p.relative_to(DATA).as_posix()
        local.add(rel)
        if p.suffix == ".avif" and pages.source_of(rel) not in redacted:  # 縮圖跟著原圖
            skipped.append(rel)
            continue
        h = _md5(p)
        if uploaded.get(rel) == h:
            unchanged += 1
        else:
            todo.append((rel, p, h))
    # 遠端有、但本機已刪除或已不能公開（例如改列為需人工確認）的物件
    gone = sorted(set(uploaded) - (local - set(skipped)))
    return todo, skipped, unchanged, gone, uploaded


def main():
    cfg = config.load().get("pages") or {}
    do_it = "--yes" in sys.argv
    check_remote = "--check-remote" in sys.argv
    prune = "--prune" in sys.argv
    todo, skipped, unchanged, gone, uploaded = plan()
    size = sum(p.stat().st_size for _, p, _ in todo)
    print(f"要上傳 {len(todo)} 個檔案（{size / 1e6:.1f} MB）；未變動 {unchanged}；"
          f"未塗白或未人工確認而略過 {len(skipped)}；遠端應移除 {len(gone)}")
    for rel in skipped[:10]:
        print("  略過（未塗白或未人工確認）：", rel)
    for rel in gone[:10]:
        print("  遠端應移除（加 --prune 刪除）：", rel)
    print(f"目標：bucket={cfg.get('bucket') or '（未設定）'}、endpoint={cfg.get('endpoint') or '（未設定）'}")
    print(f"公開網址前綴：{cfg.get('base_url') or '（未設定）'}")
    if not do_it:
        for rel, _, _ in todo[:5]:
            print("  例：", rel)
        print("預演結束，沒有上傳任何檔案。確認後加 --yes 執行。")
        return
    if not cfg.get("bucket") or not cfg.get("endpoint"):
        sys.exit("請先在 config.local.toml 的 [pages] 設定 bucket 與 endpoint。")
    _load_env()
    key, secret = os.environ.get("R2_ACCESS_KEY_ID"), os.environ.get("R2_SECRET_ACCESS_KEY")
    if not key or not secret:
        sys.exit("請設定環境變數 R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY（或 pipeline/.env）。")
    import boto3  # 只有實際上傳時才需要

    s3 = boto3.client("s3", endpoint_url=cfg["endpoint"], aws_access_key_id=key,
                      aws_secret_access_key=secret, region_name="auto")
    bucket = cfg["bucket"]
    if check_remote:
        from botocore.exceptions import ClientError
        for rel in list(uploaded):
            try:
                s3.head_object(Bucket=bucket, Key=rel)
            except ClientError:
                uploaded.pop(rel)  # 遠端遺失：重新上傳
        MANIFEST.write_text(json.dumps(uploaded, indent=0, sort_keys=True), encoding="utf-8")
        todo, _, _, _, uploaded = plan()
    # 平行上傳（單一連線每秒只能傳 2 個左右的小檔）；boto3 client 可跨執行緒共用。
    # 上傳紀錄只在主執行緒寫入，中斷後重跑會略過已記錄的檔案。
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def put(item):
        rel, p, h = item
        s3.upload_file(str(p), bucket, rel, ExtraArgs={
            "ContentType": CONTENT_TYPE.get(p.suffix, "application/octet-stream"),
            "CacheControl": _cache_control(p, cfg.get("cache_control", "public, max-age=86400"))})
        return rel, h

    done, failed = 0, []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(put, item): item[0] for item in todo}
        for f in as_completed(futures):
            try:
                rel, h = f.result()
            except Exception as e:  # noqa: BLE001  個別失敗不中止，最後列出、下次重跑會補傳
                failed.append((futures[f], e))
                continue
            uploaded[rel] = h
            done += 1
            if done % 500 == 0:
                MANIFEST.write_text(json.dumps(uploaded, indent=0, sort_keys=True), encoding="utf-8")
                print(f"  已上傳 {done}/{len(todo)}", flush=True)
    MANIFEST.write_text(json.dumps(uploaded, indent=0, sort_keys=True), encoding="utf-8")
    print(f"完成：上傳 {done} 個檔案。")
    if prune and gone:
        # 舊版搜尋索引、已不能公開的原稿圖：從 R2 刪除（每次最多 1,000 個物件）
        for i in range(0, len(gone), 1000):
            batch = gone[i:i + 1000]
            s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True})
            for k in batch:
                uploaded.pop(k, None)
        MANIFEST.write_text(json.dumps(uploaded, indent=0, sort_keys=True), encoding="utf-8")
        print(f"已從 R2 移除 {len(gone)} 個物件。")
    if failed:
        for rel, e in failed[:10]:
            print("  失敗：", rel, type(e).__name__, str(e)[:120])
        sys.exit(f"{len(failed)} 個檔案上傳失敗，請重跑本程式補傳。")


if __name__ == "__main__":
    main()
