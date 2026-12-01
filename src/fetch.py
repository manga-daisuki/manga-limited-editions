"""Yahoo!ショッピング商品検索API（公式・v3）から、予約受付中の特装版・限定版を取得する。"""
import datetime as dt
import hashlib
import os
import re
import time

import requests

ENDPOINT = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"
COMIC_WORDS = ("コミック", "漫画", "マンガ")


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


def _release(hit: dict) -> str:
    """発売日を「YYYY年MM月DD日」にそろえる。APIの値がなければ商品名・説明文から探す。"""
    raw = hit.get("releaseDate")
    try:
        if isinstance(raw, (int, float)) and raw > 0:
            d = dt.datetime.fromtimestamp(raw, dt.timezone(dt.timedelta(hours=9))).date()
            return f"{d.year}年{d.month:02d}月{d.day:02d}日"
        m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", str(raw or ""))
        if m:
            return f"{m.group(1)}年{m.group(2)}月{m.group(3)}日"
    except Exception:
        pass
    text = f"{hit.get('name') or ''} {hit.get('description') or ''}"
    m = re.search(r"\d{4}年\d{1,2}月\d{1,2}日", text)
    return m.group(0) if m else ""


def _is_comic(hit: dict) -> bool:
    names = [(hit.get("genreCategory") or {}).get("name") or ""]
    names += [(g or {}).get("name") or "" for g in hit.get("parentGenreCategories") or []]
    return any(w in n for n in names for w in COMIC_WORDS)


def _get(params: dict) -> dict:
    for attempt in range(4):
        r = requests.get(ENDPOINT, params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Yahoo API {r.status_code}: {r.text[:300]}")
        return r.json()
    raise RuntimeError("Yahoo API: too many requests (429)")


def fetch_all(cfg: dict) -> list[dict]:
    fc = cfg["fetch"]
    best, shown = {}, False
    for kw in fc["keywords"]:
        for page in range(fc["pages_per_keyword"]):
            data = _get({
                "appid": os.environ["YAHOO_APP_ID"],
                "query": f"{kw} {fc['query_suffix']}".strip(),
                "preorder": "true",
                "condition": "new",
                "results": 50,
                "start": 1 + page * 50,
            })
            hits = data.get("hits") or []
            if hits and not shown:  # 実際の応答の形を、実行記録で確かめられるようにする
                shown = True
                h = hits[0]
                print("::notice::yahoo sample:", {k: str(h.get(k))[:80] for k in
                      ("name", "janCode", "releaseDate", "price", "genreCategory", "inStock")},
                      "total", data.get("totalResultsAvailable"))
            for h in hits:
                name = h.get("name") or ""
                jan = re.sub(r"\D", "", str(h.get("janCode") or ""))
                if kw not in name or not jan.startswith("978") or not _is_comic(h):
                    continue
                item = {
                    "title": name,
                    "author": None,
                    "publisherName": (h.get("brand") or {}).get("name") or None,
                    "isbn": jan,
                    "itemCaption": f"{h.get('headLine') or ''} {h.get('description') or ''}".strip()[:700],
                    "salesDate": _release(h),
                    "itemPrice": h.get("price"),
                    "itemUrl": h.get("url"),
                    "availability": "preorder",
                    "category": (h.get("genreCategory") or {}).get("name") or None,
                }
                item["id"] = item_id(item)
                old = best.get(item["id"])
                # 同じ本が複数の店から出るので、最安値の出品を1件だけ残す
                if old is None or (item["itemPrice"] or 10**9) < (old["itemPrice"] or 10**9):
                    best[item["id"]] = item
            time.sleep(1.2)
            if len(hits) < 50:
                break
    return list(best.values())


def in_window(item: dict, cfg: dict, today: dt.date) -> bool:
    iso, _ = parse_sales_date(item.get("salesDate") or "")
    if not iso:
        return False
    limit = today - dt.timedelta(days=cfg["fetch"]["keep_days_after_release"])
    return dt.date.fromisoformat(iso) >= limit
"""Yahoo!ショッピング商品検索API（公式・v3）から、予約受付中の特装版・限定版を取得する。"""
import datetime as dt
import hashlib
import os
import re
import time

import requests

ENDPOINT = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"
COMIC_WORDS = ("コミック", "漫画", "マンガ")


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


def _release(hit: dict) -> str:
    """発売日を「YYYY年MM月DD日」にそろえる。APIの値がなければ商品名・説明文から探す。"""
    raw = hit.get("releaseDate")
    try:
        if isinstance(raw, (int, float)) and raw > 0:
            d = dt.datetime.fromtimestamp(raw, dt.timezone(dt.timedelta(hours=9))).date()
            return f"{d.year}年{d.month:02d}月{d.day:02d}日"
        m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", str(raw or ""))
        if m:
            return f"{m.group(1)}年{m.group(2)}月{m.group(3)}日"
    except Exception:
        pass
    text = f"{hit.get('name') or ''} {hit.get('description') or ''}"
    m = re.search(r"\d{4}年\d{1,2}月\d{1,2}日", text)
    return m.group(0) if m else ""


def _is_comic(hit: dict) -> bool:
    names = [(hit.get("genreCategory") or {}).get("name") or ""]
    names += [(g or {}).get("name") or "" for g in hit.get("parentGenreCategories") or []]
    return any(w in n for n in names for w in COMIC_WORDS)


def _get(params: dict) -> dict:
    for attempt in range(4):
        r = requests.get(ENDPOINT, params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Yahoo API {r.status_code}: {r.text[:300]}")
        return r.json()
    raise RuntimeError("Yahoo API: too many requests (429)")


def fetch_all(cfg: dict) -> list[dict]:
    fc = cfg["fetch"]
    best, shown = {}, False
    for kw in fc["keywords"]:
        for page in range(fc["pages_per_keyword"]):
            data = _get({
                "appid": os.environ["YAHOO_APP_ID"],
                "query": f"{kw} {fc['query_suffix']}".strip(),
                "preorder": "true",
                "condition": "new",
                "results": 50,
                "start": 1 + page * 50,
            })
            hits = data.get("hits") or []
            if hits and not shown:  # 実際の応答の形を、実行記録で確かめられるようにする
                shown = True
                h = hits[0]
                print("::notice::yahoo sample:", {k: str(h.get(k))[:80] for k in
                      ("name", "janCode", "releaseDate", "price", "genreCategory", "inStock")},
                      "total", data.get("totalResultsAvailable"))
            for h in hits:
                name = h.get("name") or ""
                jan = re.sub(r"\D", "", str(h.get("janCode") or ""))
                if kw not in name or not jan.startswith("978") or not _is_comic(h):
                    continue
                item = {
                    "title": name,
                    "author": None,
                    "publisherName": (h.get("brand") or {}).get("name") or None,
                    "isbn": jan,
                    "itemCaption": f"{h.get('headLine') or ''} {h.get('description') or ''}".strip()[:700],
                    "salesDate": _release(h),
                    "itemPrice": h.get("price"),
                    "itemUrl": h.get("url"),
                    "availability": "preorder",
                }
                item["id"] = item_id(item)
                old = best.get(item["id"])
                # 同じ本が複数の店から出るので、最安値の出品を1件だけ残す
                if old is None or (item["itemPrice"] or 10**9) < (old["itemPrice"] or 10**9):
                    best[item["id"]] = item
            time.sleep(1.2)
            if len(hits) < 50:
                break
    return list(best.values())


def in_window(item: dict, cfg: dict, today: dt.date) -> bool:
    iso, _ = parse_sales_date(item.get("salesDate") or "")
    if not iso:
        return False
    limit = today - dt.timedelta(days=cfg["fetch"]["keep_days_after_release"])
    return dt.date.fromisoformat(iso) >= limit
