"""日本の読者向けページ（site/ja/）と、SNS用の投稿文ページを生成する。"""
import datetime as dt
from html import escape as e
from urllib.parse import quote

from .build import thumb
from .common import SITE
from .fetch import parse_sales_date

YAHOO_CREDIT = """<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->
<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Webサービス by Yahoo! JAPAN</a></span>
<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->"""


def title(it: dict) -> str:
    return it["ai"].get("title_ja") or it["source"].get("title") or ""


def date_ja(it: dict) -> str:
    iso, exact = parse_sales_date(it["source"].get("salesDate") or "")
    if not iso:
        return "未定"
    d = dt.date.fromisoformat(iso)
    return f"{d.year}年{d.month}月{d.day}日" if exact else f"{d.year}年{d.month}月"


def price_ja(it: dict) -> str:
    p = it["source"].get("itemPrice")
    return f"{int(p):,}円（税込）" if p else "未定"


def page(cfg: dict, head: str, body: str, path: str) -> str:
    s = cfg["site"]
    base = s["base_url"].rstrip("/")
    full = f"{head} | {s['name_ja']}" if head else s["name_ja"]
    return f"""<!doctype html>
<html lang="ja"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full)}</title>
<meta name="description" content="{e(s['tagline_ja'])}">
<link rel="canonical" href="{e(base + '/ja/' + path)}">
<link rel="stylesheet" href="{base}/style.css">
</head><body>
<header><div class="wrap">
<a class="brand" href="{base}/ja/">{e(s['name_ja'])}</a>
<p>{e(s['tagline_ja'])}</p>
<p>※当サイトはアフィリエイト広告（PR）を利用しています。</p>
<nav><a href="{base}/ja/">予約受付中</a><a href="{base}/">English</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap">
<p>発売日・価格は販売店の情報をもとにしており、変更されることがあります。ご購入前に販売ページでご確認ください。</p>
<p>当サイトは出版社とは関係ありません。</p>
<div class="ycredit">{YAHOO_CREDIT}</div>
</div></footer>
</body></html>
"""


def card(cfg: dict, it: dict) -> str:
    base = cfg["site"]["base_url"].rstrip("/")
    return (f'<a class="card" href="{base}/ja/items/{e(it["id"])}.html">{thumb(it)}<div>'
            f'<div class="t">{e(title(it))}</div>'
            f'<div class="meta">発売日 {e(date_ja(it))} ・ {e(price_ja(it))}</div></div></a>')


def rakuten_link(cfg: dict, src: dict) -> str:
    """ISBN（JAN）で楽天ブックスを検索するページへの、アフィリエイトリンクを組み立てる。"""
    aid = (cfg.get("rakuten") or {}).get("affiliate_id")
    code = "".join(c for c in str(src.get("isbn") or "") if c.isdigit())
    if not aid or not code:
        return ""
    target = quote(f"https://books.rakuten.co.jp/search?sitem={code}", safe="")
    url = f"https://hb.afl.rakuten.co.jp/hgc/{aid}/?pc={target}&m={target}"
    return f'<a rel="sponsored nofollow noopener" href="{e(url)}">楽天ブックスで予約・購入</a>'


def item_page(cfg: dict, it: dict) -> str:
    src, ai = it["source"], it["ai"]
    bonus = "".join(f"<li>{e(b)}</li>" for b in ai.get("bonus_ja") or [])
    buy = rakuten_link(cfg, src)
    other = (f'<p class="meta">ほかの販売店：<a rel="nofollow noopener" href="{e(src["itemUrl"])}">Yahoo!ショッピング</a></p>'
             if src.get("itemUrl") else "")
    body = f"""<h1>{e(title(it))}</h1>
{thumb(it, 'cover')}
{f'<h2>特典・付属品</h2><ul>{bonus}</ul>' if bonus else ''}
<dl>
<dt>発売日</dt><dd>{e(date_ja(it))}</dd>
<dt>価格</dt><dd>{e(price_ja(it))}</dd>
<dt>著者</dt><dd>{e(ai.get('author') or '-')}</dd>
<dt>出版社</dt><dd>{e(ai.get('publisher') or '-')}</dd>
<dt>ISBN</dt><dd>{e(src.get('isbn') or '-')}</dd>
</dl>
{f'<h2>購入・予約</h2><p class="buy">{buy}</p>' if buy else ''}
{other}
"""
    return page(cfg, title(it), body, f"items/{it['id']}.html")


def post_text(cfg: dict, it: dict) -> str:
    lines = [f"【予約受付中】{title(it)}", f"発売日：{date_ja(it)}", f"価格：{price_ja(it)}"]
    bonus = it["ai"].get("bonus_ja") or []
    if bonus:
        lines.append("特典：" + "、".join(bonus))
    lines += ["▼詳細はプロフィールのリンクから", cfg["site"]["hashtags_ja"]]
    return "\n".join(lines)


def build(cfg: dict, items: dict, today: dt.date) -> int:
    out = SITE / "ja"
    (out / "items").mkdir(parents=True, exist_ok=True)
    live = []
    for k, v in items.items():
        iso, _ = parse_sales_date(v.get("source", {}).get("salesDate") or "")
        if v.get("status") == "published" and iso and iso >= today.isoformat():
            live.append(dict(v, id=k, _date=iso))
    live.sort(key=lambda x: x["_date"])

    index = (f'<p class="meta">{today.year}年{today.month}月{today.day}日更新 ・ {len(live)}件</p>'
             "<h2>予約受付中の特装版・限定版</h2>"
             + ("".join(card(cfg, i) for i in live) or '<p class="meta">現在、掲載中の商品はありません。</p>'))
    (out / "index.html").write_text(page(cfg, "", index, ""), encoding="utf-8")
    for it in live:
        (out / "items" / f"{it['id']}.html").write_text(item_page(cfg, it), encoding="utf-8")

    # SNS用の投稿文。新しく見つけた順に並べ、ボタンでコピーできるようにする
    newest = sorted(live, key=lambda x: x.get("first_seen", ""), reverse=True)[:12]
    blocks = "".join(
        f'<div class="post"><textarea readonly rows="7">{e(post_text(cfg, i))}</textarea>'
        '<button type="button" onclick="navigator.clipboard.writeText(this.previousElementSibling.value);'
        "this.textContent='コピーしました'\">コピー</button></div>" for i in newest)
    posts = ('<h1>SNS用の投稿文</h1><p class="meta">新しく見つけた順です。ボタンでコピーして、そのまま投稿できます。</p>'
             + (blocks or '<p class="meta">投稿文はまだありません。</p>'))
    (out / "posts.html").write_text(page(cfg, "SNS用の投稿文", posts, "posts.html"), encoding="utf-8")
    return len(live)
