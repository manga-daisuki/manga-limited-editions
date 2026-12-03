"""data/items.json から静的サイト（site/）を生成する。"""
import datetime as dt
import shutil
from html import escape as e

from .common import ROOT, SITE
from .fetch import parse_sales_date

CSS = """
:root{--bg:#fbfaf7;--ink:#1d1b19;--mute:#6b655d;--line:#e4dfd6;--accent:#b3261e;--card:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--accent)}
.wrap{max-width:860px;margin:0 auto;padding:0 20px}
header{border-bottom:1px solid var(--line);padding:22px 0;margin-bottom:28px}
header a.brand{font-weight:700;font-size:1.25rem;color:var(--ink);text-decoration:none}
header p{margin:4px 0 0;color:var(--mute);font-size:.95rem}
nav{margin-top:10px;font-size:.95rem}
nav a{margin-right:16px}
h1{font-size:1.5rem;line-height:1.3;margin:0 0 12px}
h2{font-size:1.1rem;margin:36px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.card{display:block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0;text-decoration:none;color:inherit}
.card:hover{border-color:var(--accent)}
.card{display:flex;gap:12px;align-items:center}
.card .t{font-weight:600}
.thumb{width:64px;height:64px;object-fit:contain;border-radius:6px;background:#fff;flex:none}
.cover{display:block;max-width:240px;width:100%;margin:12px 0;border:1px solid var(--line);border-radius:8px;background:#fff}
.meta{color:var(--mute);font-size:.9rem}
.tag{display:inline-block;font-size:.75rem;border:1px solid var(--line);border-radius:99px;padding:1px 9px;margin-right:6px;color:var(--mute)}
dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 18px;margin:18px 0}
dt{color:var(--mute)}dd{margin:0}
.jp{color:var(--mute);font-size:.95rem}
.buy a{display:inline-block;background:var(--accent);color:#fff;text-decoration:none;border-radius:8px;padding:8px 14px;margin:4px 8px 4px 0}
footer{border-top:1px solid var(--line);margin-top:48px;padding:20px 0 40px;color:var(--mute);font-size:.85rem}
.ycredit{font-size:1rem}
.ycredit a{color:revert}
.post{margin:14px 0}
.post textarea{width:100%;font:inherit;padding:10px;border:1px solid var(--line);border-radius:8px;background:var(--card)}
.post button{margin-top:6px;padding:8px 16px;border:0;border-radius:8px;background:var(--accent);color:#fff;font:inherit}
.post.done textarea{opacity:.45}
.post .undo{background:none;color:var(--mute);border:1px solid var(--line);padding:4px 10px;font-size:.85rem}
.logo{width:36px;height:36px;border-radius:50%;vertical-align:middle;margin-right:10px}
.hero{display:block;width:100%;height:auto;border-radius:12px;margin:0 0 20px}
.filter{margin:8px 0 18px}
.filter input{width:100%;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.chips button{font:inherit;font-size:.9rem;padding:5px 13px;border:1px solid var(--line);border-radius:99px;background:var(--card);color:var(--ink);cursor:pointer}
.chips button.on{background:var(--accent);border-color:var(--accent);color:#fff}
"""

KIND_EN = {"manga": "Manga", "bluray": "Anime Blu-ray/DVD", "cd": "Theme-song CD", "artbook": "Art book"}


def verify_tag(cfg: dict) -> str:
    """Google Search Console の所有権確認タグ（config.toml に確認コードがあるときだけ）。"""
    code = cfg["site"].get("google_verification")
    return f'<meta name="google-site-verification" content="{e(code)}">\n' if code else ""


def kind_of(it: dict) -> str:
    k = it["source"].get("kind")
    return k if k in KIND_EN else "manga"


def code_label(it: dict) -> str:
    return "ISBN" if str(it["source"].get("isbn") or "").startswith("978") else "JAN"

YAHOO_CREDIT = """<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->
<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Web Services by Yahoo! JAPAN</a></span>
<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->"""


def fmt_date(item: dict) -> str:
    iso, exact = parse_sales_date(item["source"].get("salesDate") or "")
    if not iso:
        return "TBA"
    d = dt.date.fromisoformat(iso)
    return d.strftime("%b %-d, %Y") if exact else d.strftime("%b %Y")


def fmt_price(item: dict) -> str:
    p = item["source"].get("itemPrice")
    return f"¥{int(p):,} (tax incl.)" if p else "TBA"


def page(cfg: dict, title: str, body: str, path: str, desc: str = "") -> str:
    s = cfg["site"]
    base = s["base_url"].rstrip("/")
    full = f"{title} | {s['name']}" if title else s["name"]
    return f"""<!doctype html>
<html lang="{e(s['language'])}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full)}</title>
<meta name="description" content="{e(desc or s['tagline'])}">
<link rel="canonical" href="{e(base + '/' + path)}">
<link rel="alternate" type="application/rss+xml" title="{e(s['name'])}" href="{base}/feed.xml">
<link rel="stylesheet" href="{base}/style.css">
<link rel="icon" href="{base}/assets/icon-192.png">
{verify_tag(cfg)}</head><body>
<header><div class="wrap">
<a class="brand" href="{base}/"><img class="logo" src="{base}/assets/icon-192.png" alt="">{e(s['name'])}</a>
<p>{e(s['tagline'])}</p>
<nav><a href="{base}/">Upcoming</a><a href="{base}/about.html">How to buy</a><a href="{base}/feed.xml">RSS</a><a href="{base}/ja/">日本語</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap">
<p>Release dates and prices come from Japanese retailer data and can change. Always confirm on the store page before ordering.</p>
{'<p>Some links are affiliate links. We may earn a commission at no extra cost to you.</p>' if cfg['links'] else ''}
<p>This site is not affiliated with any publisher.</p>
<div class="ycredit">{YAHOO_CREDIT}</div>
</div></footer>
</body></html>
"""


def thumb(it: dict, cls: str = "thumb") -> str:
    """Yahoo!ショッピングAPIが返す商品画像を表示する。画像がなければ何も出さない。"""
    url = it["source"].get("image")
    return f'<img class="{cls}" src="{e(url)}" alt="" loading="lazy">' if url else ""


def card(cfg: dict, it: dict) -> str:
    base = cfg["site"]["base_url"].rstrip("/")
    return (f'<a class="card" href="{base}/items/{e(it["id"])}.html">{thumb(it)}<div>'
            f'<div class="t">{e(it["ai"]["title_en"])}</div>'
            f'<div class="meta"><span class="tag">{e(KIND_EN[kind_of(it)])}</span><span class="tag">{e(it["ai"]["edition_type"])}</span>'
            f'{e(fmt_date(it))} · {e(fmt_price(it))}</div></div></a>')


def item_page(cfg: dict, it: dict) -> str:
    src, ai = it["source"], it["ai"]
    bonus = "".join(f"<li>{e(b)}</li>" for b in ai["bonus_items"])
    links = "".join(
        f'<a rel="sponsored noopener" href="{e(l["url"].replace("{isbn}", it["id"]))}">{e(l["name"])}</a>'
        for l in cfg["links"])
    body = f"""<h1>{e(ai['title_en'])}</h1>
{thumb(it, 'cover')}
<p class="jp">{e(ai.get('title_ja') or src.get('title') or '')}</p>
<p>{e(ai['summary'])}</p>
{f'<h2>Bonus items</h2><ul>{bonus}</ul>' if bonus else ''}
<dl>
<dt>Type</dt><dd>{e(KIND_EN[kind_of(it)])}</dd>
<dt>Edition</dt><dd>{e(ai['edition_type'])}</dd>
<dt>Release date (Japan)</dt><dd>{e(fmt_date(it))}</dd>
<dt>Price</dt><dd>{e(fmt_price(it))}</dd>
<dt>Author</dt><dd>{e(ai.get('author') or src.get('author') or '-')}</dd>
<dt>Publisher</dt><dd>{e(ai.get('publisher') or src.get('publisherName') or '-')}</dd>
<dt>{code_label(it)}</dt><dd>{e(src.get('isbn') or '-')}</dd>
<dt>Language</dt><dd>Japanese</dd>
</dl>
{f'<h2>Where to buy</h2><p class="buy">{links}</p>' if links else
 f'<p class="meta">To order from overseas, search this ISBN/JAN code at an import store or a proxy service. See <a href="{cfg["site"]["base_url"].rstrip("/")}/about.html">How to buy</a>.</p>'}
"""
    return page(cfg, ai["title_en"], body, f"items/{it['id']}.html", ai["summary"])


def build(cfg: dict, items: dict, today: dt.date) -> int:
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "items").mkdir(parents=True)
    if (ROOT / "assets").exists():  # アイコンとヘッダー画像
        shutil.copytree(ROOT / "assets", SITE / "assets")
    base = cfg["site"]["base_url"].rstrip("/")

    pub = [dict(v, id=k) for k, v in items.items() if v.get("status") == "published"]
    limit = today - dt.timedelta(days=cfg["fetch"]["keep_days_after_release"])
    live = []
    for it in pub:
        iso, _ = parse_sales_date(it["source"].get("salesDate") or "")
        if iso and dt.date.fromisoformat(iso) >= limit:
            it["_date"] = iso
            live.append(it)
    live.sort(key=lambda x: x["_date"])
    upcoming = [i for i in live if i["_date"] >= today.isoformat()]
    recent = [i for i in live if i["_date"] < today.isoformat()][::-1]

    def section(title, rows):
        return f"<h2>{title}</h2>" + ("".join(card(cfg, r) for r in rows) or '<p class="meta">Nothing listed yet.</p>')

    index = (f'<p class="meta">Updated {today.strftime("%b %-d, %Y")} · {len(live)} editions listed</p>'
             + section("Upcoming releases", upcoming) + section("Recently released", recent))
    (SITE / "index.html").write_text(page(cfg, "", index, ""), encoding="utf-8")

    about = """<h1>How to buy Japanese limited editions from overseas</h1>
<p>The editions listed here are sold in Japan and are in Japanese. Many sell out before release day, so pre-ordering is the safest route.</p>
<h2>Options</h2>
<ul>
<li><strong>Import stores</strong> that ship worldwide and list products by ISBN or JAN code.</li>
<li><strong>Proxy buying services</strong> that order from Japanese shops for you and forward the parcel.</li>
</ul>
<h2>Before you order</h2>
<ul>
<li>Check the store page for the final release date, price and bonus contents.</li>
<li>Shipping, import duties and taxes are charged on top and depend on your country.</li>
<li>Store-exclusive bonuses differ by retailer.</li>
</ul>"""
    (SITE / "about.html").write_text(page(cfg, "How to buy", about, "about.html"), encoding="utf-8")

    for it in live:
        (SITE / "items" / f"{it['id']}.html").write_text(item_page(cfg, it), encoding="utf-8")

    newest = sorted(live, key=lambda x: x.get("first_seen", ""), reverse=True)[:30]
    feed_items = "".join(
        f"<item><title>{e(i['ai']['title_en'])}</title><link>{base}/items/{e(i['id'])}.html</link>"
        f"<guid>{base}/items/{e(i['id'])}.html</guid>"
        f"<description>{e(i['ai']['summary'] + ' Release: ' + fmt_date(i) + '.')}</description></item>"
        for i in newest)
    (SITE / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        f"<title>{e(cfg['site']['name'])}</title><link>{base}/</link>"
        f"<description>{e(cfg['site']['tagline'])}</description>{feed_items}</channel></rss>",
        encoding="utf-8")

    urls = [f"{base}/", f"{base}/about.html"] + [f"{base}/items/{i['id']}.html" for i in live]
    urls += [f"{base}/ja/"] + [f"{base}/ja/items/{i['id']}.html" for i in upcoming]  # 日本語ページ
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{e(u)}</loc></url>" for u in urls) + "</urlset>", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    (SITE / "style.css").write_text(CSS, encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    gfile = cfg["site"].get("google_verification_file")
    if gfile:  # Google Search Console の所有権確認ファイル
        (SITE / gfile).write_text(f"google-site-verification: {gfile}", encoding="utf-8")
    return len(live)
