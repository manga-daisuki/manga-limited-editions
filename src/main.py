"""毎日の自動処理: 収集 → AIで選別・英語化 → AIで検品 → サイト生成。

使い方:
  python -m src.main            本番（APIキーが必要）
  python -m src.main --dry-run  キーなしでサンプルデータを使って流れを確認
"""
import datetime as dt
import os
import sys

from . import ai as ai_mod
from . import build, build_ja, fetch
from .common import ITEMS_FILE, ROOT, STATS_FILE, load_config, load_json, save_json

SAMPLE = {"title": "サンプル漫画（3）特装版", "author": "見本 太郎", "publisherName": "見本出版",
          "isbn": "9780000000019", "itemCaption": "アクリルスタンド付き特装版。",
          "salesDate": "2099年01月15日", "itemPrice": 2420}

KEEP = ("kind", "title", "author", "publisherName", "isbn", "itemCaption",
        "salesDate", "itemPrice", "itemUrl", "availability", "category", "image")


def main() -> int:
    dry = "--dry-run" in sys.argv
    cfg = load_config()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()  # 日本時間
    items = load_json(ITEMS_FILE, {})
    stat = {"date": today.isoformat(), "fetched": 0, "new": 0, "published": 0,
            "excluded": 0, "rejected": 0, "errors": 0, "note": ""}

    fetched = []
    if dry:
        fetched = load_json(ROOT / "tests" / "fixtures" / "sample_items.json", [])
        for it in fetched:
            it["id"] = fetch.item_id(it)
        ai = ai_mod.FakeAi()
    else:
        missing = [k for k in ("YAHOO_APP_ID",) if not os.environ.get(k)]
        ai = ai_mod.Ai(cfg["ai"]["models"]) if os.environ.get("GEMINI_API_KEY") else None
        if missing:
            stat["note"] = "missing secrets: " + ", ".join(missing)
            print("::warning::" + stat["note"] + " — 収集を飛ばし、サイトだけ再生成します")
            if ai:  # 取得用のキーがまだでも、AIが動くかだけ確かめておく
                try:
                    draft = ai_mod.clean_draft(ai.write(SAMPLE))
                    print("::notice::AI test ok:", draft, ai.verify(SAMPLE, draft))
                except Exception as ex:
                    print(f"::error::AI test failed: {ex}")
            ai = None
        elif ai is None:
            stat["note"] = "missing secret: GEMINI_API_KEY"
            print("::error::" + stat["note"])
        else:
            try:
                fetched = fetch.fetch_all(cfg)
            except Exception as ex:  # 取得に失敗しても、既存データでサイトは更新する
                stat["errors"] += 1
                stat["note"] = f"fetch failed: {ex}"
                print("::error::" + stat["note"])
    stat["fetched"] = len(fetched)

    budget = cfg["ai"]["max_new_items_per_run"]
    for it in fetched:
        src = {k: it.get(k) for k in KEEP}
        src["kind"] = src["kind"] or "manga"
        known = items.get(it["id"])
        if known:
            # 発売日や価格の変更は元データで上書きする（AIは通さない）
            known["source"].update({k: src[k] for k in ("salesDate", "itemPrice", "availability", "image", "itemUrl")})
            # 表示項目を増やす前に掲載した分は、もう一度AIに通して項目を補う
            retry = known.get("status") == "rejected" and not known.get("retried")
            stale = known.get("status") == "published" and "bonus_ja" not in known.get("ai", {})
            if not ((retry or stale) and ai is not None and budget > 0):
                continue
            items.pop(it["id"])
        if not fetch.in_window(it, cfg, today) or budget <= 0 or ai is None:
            continue
        budget -= 1
        stat["new"] += 1
        try:
            draft = ai_mod.ground(ai_mod.clean_draft(ai.write(src)), src)
            entry = {"source": src, "first_seen": today.isoformat()}
            if known:
                entry["retried"] = True
            if not draft["include"]:
                entry.update(status="excluded", reason=draft["exclude_reason"])
                stat["excluded"] += 1
            else:
                core = {k: v for k, v in draft.items() if k not in ("title_ja", "author", "publisher", "bonus_ja", "series_ja")}
                check = ai.verify(src, core)
                if check.get("ok") is True:
                    draft.pop("include")
                    entry.update(status="published", ai=draft)
                    stat["published"] += 1
                else:
                    entry.update(status="rejected", reason="; ".join(map(str, check.get("issues", [])))[:300])
                    stat["rejected"] += 1
            items[it["id"]] = entry
        except ai_mod.RateLimited as ex:  # 無料枠の上限。残りは翌日に回す
            stat["note"] = f"AI rate limited: {ex}"
            print("::warning::" + stat["note"])
            break
        except Exception as ex:  # この商品は記録せず、翌日もう一度試す
            stat["errors"] += 1
            print(f"::warning::item {it['id']} skipped: {ex}")

    live = build.build(cfg, items, today)
    build_ja.build(cfg, items, today)
    stat["live"] = live
    if not dry:
        save_json(ITEMS_FILE, items)
        stats = load_json(STATS_FILE, [])
        stats.append(stat)
        save_json(STATS_FILE, stats[-400:])
    print(stat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
