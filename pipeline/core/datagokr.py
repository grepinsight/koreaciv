"""data.go.kr file datasets (파일데이터) without a login: the dataset page's own download, three requests on
one session cookie.

1. GET  /data/<pk>/fileData.do                    the page names the file's `uddi:` key
2. POST /tcs/dss/selectFileDataDownload.do        answers {atchFileId, fileDetailSn}
3. GET  /cmm/cmm/fileDownload.do                  the file

Only "file" datasets work this way; "link" datasets redirect to the provider's own site.
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import fetch

BASE = "https://www.data.go.kr"
PAUSE = 1.5
TIMEOUT = 120
_KEY = re.compile(r"fn_fileDataDown\('(\d+)',\s*'(uddi:[^']+)'")
# The page writes its metadata as <strong class="key">수정일</strong><div class="value">…</div>; older pages used th/td.
_UPDATED = re.compile(r"수정일\s*</(?:strong|th)>\s*<(?:div|td)[^>]*>([\s\S]*?)</(?:div|td)>")


def page_url(pk: str) -> str:
    return f"{BASE}/data/{pk}/fileData.do"


def file_key(html: str) -> str:
    m = _KEY.search(html)
    if not m:
        raise fetch.UnexpectedContentError("data.go.kr page names no file key (not a file dataset, or the page changed)")
    return m.group(2)


def updated(html: str) -> str | None:
    m = _UPDATED.search(html)
    return re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip() or None if m else None


def download(source_id: str, pk: str, rel_path: str, *, force: bool = False) -> Path:
    """Fetch dataset `pk` to data/raw/<source_id>/<rel_path> (cached). The manifest cites the dataset page
    and carries the publisher's last-modified date and the original file name."""
    page = page_url(pk)
    extra: dict = {"datagokr_pk": pk}

    def open_file():
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

        def request(url: str, form: dict | None = None):
            headers = {"User-Agent": fetch.USER_AGENT, "Referer": page}
            if form is not None:
                headers["X-Requested-With"] = "XMLHttpRequest"
            data = urllib.parse.urlencode(form).encode() if form is not None else None
            return opener.open(urllib.request.Request(url, data=data, headers=headers), timeout=TIMEOUT)

        with request(page) as r:
            html = r.read().decode("utf-8", "ignore")
        extra["updated"] = updated(html)
        time.sleep(PAUSE)
        with request(f"{BASE}/tcs/dss/selectFileDataDownload.do", {
            "publicDataDetailPk": file_key(html), "publicDataPk": pk, "atchFileId": "", "fileDetailSn": "1",
            "publicDataTyCode": "PR0051",
        }) as r:
            meta = json.loads(r.read())
        if not meta.get("atchFileId"):
            raise fetch.UnexpectedContentError(f"data.go.kr {pk}: no file id in {str(meta)[:200]}")
        extra["original_name"] = meta.get("orginlFileNm") or (meta.get("fileDataRegistVO") or {}).get("orginlFileNm")
        time.sleep(PAUSE)
        return request(f"{BASE}/cmm/cmm/fileDownload.do?atchFileId={meta['atchFileId']}"
                       f"&fileDetailSn={meta['fileDetailSn']}&insertDataPrcus=N")

    return fetch.download_stream(source_id, page, rel_path, open_file, force=force, extra=extra)


def manifest_updated(source_id: str, rel_path: str) -> str | None:
    return (fetch.read_manifest(source_id).get(rel_path) or {}).get("updated")
