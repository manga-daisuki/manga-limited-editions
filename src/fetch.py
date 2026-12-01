"""楽天ブックス書籍検索API（公式）から特装版・限定版の新着を取得する。"""
import datetime as dt
import hashlib
import os
import re
import time

import requests

ENDPOINT = "https://openapi.rakuten.co.jp/services/api/BooksBook/Search/20170404"
FIELDS = ("title", "author", "publisherName", "isbn", "itemCaption",
          "salesDate", "itemPrice", "itemUrl", "availability")


def parse_sales_date(text: str):
    """「2026年12月04日」「2026年12月上旬」などを (ISO日付, 日まで確定か) にする。"""
    m = re.search(r"(\d{4})年(\d{1,2})月(?:(\d{1,2})日)?", text or "")
    if not m:
        return None, False
    year, month, day = int(m.group(1)), int(m.group(2)), m.group(3)
    try:
        return dt.date(year, month, int(day) if day else 1).isoformat(), bool(day)
    except ValueError:
        return None, False


def item_id(item: dict) -> str:
    isbn = re.sub(r"\D", "", str(item.get("isbn") or ""))
    if isbn:
        return isbn
    return "x" + hashlib.sha1((item.get("itemUrl") or item.get("title", "")).encode()).hexdigest()[:12]


def _headers(cfg: dict) -> dict:
    """楽天APIは登録したサイトからの呼び出しかを確認するので、サイトのURLを添える。"""
    base = cfg["site"]["base_url"].rstrip("/")
    origin = "/".join(base.split("/")[:3])
    return {"Referer": base + "/", "Origin": origin}


def _get(params: dict, headers: dict) -> dict:
    for attempt in range(4):
        r = requests.get(ENDPOINT, params=params, headers=headers, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Rakuten API {r.status_code}: {r.text[:300]}")
        return r.json()
    raise RuntimeError("Rakuten API: too many requests (429)")


def fetch_all(cfg: dict) -> list[dict]:
    fc = cfg["fetch"]
    seen, out = set(), []
    for kw in fc["keywords"]:
        for page in range(1, fc["pages_per_keyword"] + 1):
            data = _get({
                "applicationId": os.environ["RAKUTEN_APP_ID"],
                "accessKey": os.environ["RAKUTEN_ACCESS_KEY"],
                "title": kw,
                "booksGenreId": fc["genre_id"],
                "sort": "-releaseDate",
                "hits": 30,
                "page": page,
                "outOfStockFlag": 1,
                "formatVersion": 2,
                "format": "json",
            }, _headers(cfg))
            rows = data.get("Items") or data.get("items") or []
            for row in rows:
                row = row.get("Item", row)
                item = {k: row.get(k) for k in FIELDS}
                item["id"] = item_id(item)
                if item["id"] not in seen:
                    seen.add(item["id"])
                    out.append(item)
            time.sleep(1.2)
            if len(rows) < 30:
                break
    return out


def in_window(item: dict, cfg: dict, today: dt.date) -> bool:
    iso, _ = parse_sales_date(item.get("salesDate") or "")
    if not iso:
        return False
    limit = today - dt.timedelta(days=cfg["fetch"]["keep_days_after_release"])
    return dt.date.fromisoformat(iso) >= limit
