"""Yahoo!ショッピング商品検索API（公式・v3）から、予約受付中の限定版（漫画・アニメBlu-ray・主題歌CD・画集）を取得する。"""
import datetime as dt
import hashlib
import os
import re
import time

import requests

ENDPOINT = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"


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


def _genre_ok(hit: dict, words: list[str]) -> bool:
    names = [(hit.get("genreCategory") or {}).get("name") or ""]
    names += [(g or {}).get("name") or "" for g in hit.get("parentGenreCategories") or []]
    return any(w in n for n in names for w in words)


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


def _mostly_blank(data: bytes) -> bool:
    """画像の6割以上が同じ色なら、表紙ではなく「画像準備中」の絵とみなす。"""
    try:
        from io import BytesIO

        from PIL import Image
        im = Image.open(BytesIO(data)).convert("RGB").resize((60, 60))
        px = [(r >> 4, g >> 4, b >> 4) for r, g, b in im.getdata()]
        return max(px.count(c) for c in set(px)) / len(px) > 0.6
    except Exception:
        return False


def _drop_placeholder_images(items: list[dict]) -> None:
    """予約商品は表紙が未公開のことが多く、店が「画像なし」の絵を入れている。
    同じ画像が複数の商品で使われていたら仮の画像とみなし、表示しない。"""
    seen: dict[str, list[dict]] = {}
    for it in items:
        url = it.get("image")
        if not url:
            continue
        try:
            r = requests.get(url, timeout=20)
            ok = r.status_code == 200 and len(r.content) > 3000 and not _mostly_blank(r.content)
            digest = hashlib.sha1(r.content).hexdigest() if ok else ""
        except Exception:
            digest = ""
        if not digest:
            it["image"] = None
            continue
        seen.setdefault(digest, []).append(it)
    for group in seen.values():
        if len(group) > 1:
            for it in group:
                it["image"] = None


def fetch_all(cfg: dict) -> list[dict]:
    fc = cfg["fetch"]
    best: dict[str, dict] = {}
    for g in fc["groups"]:
        kind, words, prefix = g["kind"], g["genre_words"], g.get("jan_prefix") or ""
        seen = kept = 0
        shown = False
        for kw in g["keywords"]:
            for page in range(g.get("pages", fc["pages_per_keyword"])):
                data = _get({
                    "appid": os.environ["YAHOO_APP_ID"],
                    "query": f"{kw} {g.get('suffix') or ''}".strip(),
                    "preorder": "true",
                    "condition": "new",
                    "results": 50,
                    "image_size": 300,
                    "start": 1 + page * 50,
                })
                hits = data.get("hits") or []
                seen += len(hits)
                if hits and not shown:  # 実際の応答の形を、実行記録で確かめられるようにする
                    shown = True
                    h = hits[0]
                    print(f"::notice::yahoo sample [{kind}]:", {k: str(h.get(k))[:80] for k in
                          ("name", "janCode", "releaseDate", "price", "genreCategory")},
                          "parents", [(p or {}).get("name") for p in h.get("parentGenreCategories") or []],
                          "total", data.get("totalResultsAvailable"))
                for h in hits:
                    name = h.get("name") or ""
                    jan = re.sub(r"\D", "", str(h.get("janCode") or ""))
                    if kw not in name or len(jan) < 8 or not jan.startswith(prefix) or not _genre_ok(h, words):
                        continue
                    item = {
                        "kind": kind,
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
                        "image": (h.get("exImage") or {}).get("url") or (h.get("image") or {}).get("medium") or None,
                    }
                    item["id"] = item_id(item)
                    old = best.get(item["id"])
                    if old is None:
                        kept += 1
                    else:
                        item["kind"] = old["kind"]  # 先に見つけた種類を優先する
                    # 同じ商品が複数の店から出るので、最安値の出品を1件だけ残す
                    if old is None or (item["itemPrice"] or 10**9) < (old["itemPrice"] or 10**9):
                        best[item["id"]] = item
                time.sleep(1.2)
                if len(hits) < 50:
                    break
        print(f"::notice::yahoo [{kind}]: {seen} hits, {kept} kept")
    # 種類ごとに交互に並べ、AIの1日の処理枠が1つの種類に偏らないようにする
    by_kind: dict[str, list[dict]] = {}
    for it in best.values():
        by_kind.setdefault(it["kind"], []).append(it)
    items = []
    while any(by_kind.values()):
        for rows in by_kind.values():
            if rows:
                items.append(rows.pop(0))
    _drop_placeholder_images(items)
    return items


def in_window(item: dict, cfg: dict, today: dt.date) -> bool:
    iso, _ = parse_sales_date(item.get("salesDate") or "")
    if not iso:
        return False
    limit = today - dt.timedelta(days=cfg["fetch"]["keep_days_after_release"])
    return dt.date.fromisoformat(iso) >= limit
