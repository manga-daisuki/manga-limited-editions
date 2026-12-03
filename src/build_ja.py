"""日本の読者向けページ（site/ja/）と、SNS用の投稿文ページを生成する。"""
import datetime as dt
import re
import unicodedata
from html import escape as e
from urllib.parse import quote

from .build import code_label, kind_of, thumb, verify_tag
from .common import SITE
from .fetch import parse_sales_date

YAHOO_CREDIT = """<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->
<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Webサービス by Yahoo! JAPAN</a></span>
<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->"""

# 種類ごとの表示名と、投稿文に付けるハッシュタグ（漫画は config.toml の hashtags_ja を使う）
KIND_JA = {"manga": "漫画", "bluray": "アニメBlu-ray・DVD", "cd": "主題歌CD", "artbook": "画集・資料集"}
TAGS = {"bluray": "#アニメ #Bluray #限定版", "cd": "#アニソン #主題歌 #初回限定盤", "artbook": "#画集 #設定資料集 #アニメ"}
MAKER = {"manga": ("著者", "出版社"), "artbook": ("著者", "出版社"), "bluray": ("", "発売元"), "cd": ("アーティスト", "発売元")}
# 特典でよく探される語。該当する商品があるものだけボタンにする
BONUS_WORDS = ("アクリル", "小冊子", "ドラマCD", "Blu-ray", "缶バッジ", "描き下ろし", "ポストカード", "ぬいぐるみ")

FILTER_JS = """<script>
(function(){
var q=document.getElementById('q'),sel={k:'',m:''};
function run(){var t=q.value.trim().toLowerCase(),n=0;
document.querySelectorAll('.card').forEach(function(c){
var ok=(!sel.k||c.dataset.k===sel.k)&&(!sel.m||c.dataset.m===sel.m)&&(!t||c.dataset.t.indexOf(t)>=0);
c.style.display=ok?'':'none';if(ok)n++;});
document.getElementById('cnt').textContent=n+'件';
document.querySelectorAll('[data-w]').forEach(function(b){b.classList.toggle('on',b.dataset.w.toLowerCase()===t);});}
document.querySelectorAll('.chips button').forEach(function(b){b.addEventListener('click',function(){
if('w' in b.dataset){q.value=(q.value.trim().toLowerCase()===b.dataset.w.toLowerCase())?'':b.dataset.w;}
else{var g=b.dataset.g;sel[g]=b.dataset.v;
document.querySelectorAll('[data-g="'+g+'"]').forEach(function(x){x.classList.toggle('on',x===b);});}
run();});});
q.addEventListener('input',run);
})();
</script>"""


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


def page(cfg: dict, head: str, body: str, path: str, image: str = "") -> str:
    s = cfg["site"]
    base = s["base_url"].rstrip("/")
    image = image or f"{base}/assets/header.jpg"  # SNSに貼ったときのカード画像
    full = f"{head} | {s['name_ja']}" if head else s["name_ja"]
    return f"""<!doctype html>
<html lang="ja"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full)}</title>
<meta name="description" content="{e(s['tagline_ja'])}">
<meta property="og:title" content="{e(full)}">
<meta property="og:description" content="{e(s['tagline_ja'])}">
<meta property="og:image" content="{e(image)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{e(base + '/ja/' + path)}">
<link rel="stylesheet" href="{base}/style.css">
<link rel="icon" href="{base}/assets/icon-192.png">
{verify_tag(cfg)}</head><body>
<header><div class="wrap">
<a class="brand" href="{base}/ja/"><img class="logo" src="{base}/assets/icon-192.png" alt="">{e(s['name_ja'])}</a>
<p>{e(s['tagline_ja'])}</p>
<p>※当サイトはアフィリエイト広告（PR）を利用しています。</p>
<nav><a href="{base}/ja/">予約受付中</a><a href="{base}/">English</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap">
<p>発売日・価格は販売店の情報をもとにしており、変更されることがあります。ご購入前に販売ページでご確認ください。</p>
<p>当サイトは出版社・メーカーとは関係ありません。</p>
<div class="ycredit">{YAHOO_CREDIT}</div>
</div></footer>
</body></html>
"""


def search_text(it: dict) -> str:
    ai = it["ai"]
    parts = [title(it), ai.get("author"), ai.get("publisher"), KIND_JA[kind_of(it)]] + list(ai.get("bonus_ja") or [])
    return " ".join(str(p) for p in parts if p).lower()


def card(cfg: dict, it: dict) -> str:
    base = cfg["site"]["base_url"].rstrip("/")
    return (f'<a class="card" data-k="{kind_of(it)}" data-m="{it["_date"][:7]}" data-t="{e(search_text(it))}" '
            f'href="{base}/ja/items/{e(it["id"])}.html">{thumb(it)}<div>'
            f'<div class="t">{e(title(it))}</div>'
            f'<div class="meta"><span class="tag">{e(KIND_JA[kind_of(it)])}</span>'
            f'発売日 {e(date_ja(it))} ・ {e(price_ja(it))}</div></div></a>')


def filters(live: list[dict]) -> str:
    """検索欄と、種類・発売月・特典の絞り込みボタン。該当する商品があるものだけ出す。"""
    def chips(group: str, first: str, rows: list[tuple[str, str]]) -> str:
        if len(rows) < 2:
            return ""
        btn = f'<button type="button" class="on" data-g="{group}" data-v="">{first}</button>'
        btn += "".join(f'<button type="button" data-g="{group}" data-v="{e(v)}">{e(label)}</button>' for v, label in rows)
        return f'<div class="chips">{btn}</div>'

    kinds = [(k, name) for k, name in KIND_JA.items() if any(kind_of(i) == k for i in live)]
    months = sorted({i["_date"][:7] for i in live})
    month_rows = [(m, f"{int(m[:4])}年{int(m[5:])}月発売") for m in months[:6]]
    texts = [search_text(i) for i in live]
    words = [w for w in BONUS_WORDS if any(w.lower() in t for t in texts)]
    word_chips = ('<div class="chips">' + "".join(
        f'<button type="button" data-w="{e(w)}">{e(w)}</button>' for w in words) + "</div>") if words else ""
    return ('<div class="filter"><input id="q" type="search" placeholder="作品名・特典・出版社で検索" aria-label="検索">'
            + chips("k", "すべて", kinds) + chips("m", "全期間", month_rows) + word_chips + "</div>")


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
    who, maker = MAKER[kind_of(it)]
    rows = [("種類", KIND_JA[kind_of(it)]), ("発売日", date_ja(it)), ("価格", price_ja(it)),
            (who, ai.get("author")), (maker, ai.get("publisher")), (code_label(it), src.get("isbn"))]
    dl = "".join(f"<dt>{e(k)}</dt><dd>{e(str(v))}</dd>" for k, v in rows if k and v)
    body = f"""<h1>{e(title(it))}</h1>
{thumb(it, 'cover')}
{f'<h2>特典・付属品</h2><ul>{bonus}</ul>' if bonus else ''}
<dl>{dl}</dl>
{f'<h2>購入・予約</h2><p class="buy">{buy}</p>' if buy else ''}
{other}
"""
    return page(cfg, title(it), body, f"items/{it['id']}.html", src.get("image") or "")


_EDITION = re.compile(r"特装版|限定版|限定盤|同梱版|通常版|完全生産|初回生産|期間生産|初回|復刊版|"
                      r"Blu-?ray|DVD|Disc|BOX|TVアニメ|劇場アニメ|劇場版|アニメ|予約|(?<![A-Za-z])BD(?![A-Za-z])", re.I)
_QUOTED = r"[『「]([^』」]{2,40})[』」]"
_NOT_A_WORK = ("オムニバス", "theart", "official", "公式")


def series_tag(it: dict) -> str:
    """投稿文に付ける作品名のハッシュタグ。AIが抜き出した作品名を優先し、なければ商品名から推定する。"""
    ai, src = it["ai"], it["source"]
    name = ai.get("series_ja") or ""
    if not name:
        text = unicodedata.normalize("NFKC", title(it))
        if kind_of(it) == "cd":  # CDは曲名ではなく、アニメの作品名を付ける
            text += " " + unicodedata.normalize("NFKC", src.get("itemCaption") or "")
        # かぎかっこは特典名にも使われるので、「アニメ『…』」の形か、商品名の先頭近くにあるものだけ作品名とみなす
        m = re.search(r"(?:アニメ|映画|劇場版)\s*" + _QUOTED, text) or re.match(r".{0,12}?" + _QUOTED, text)
        if m:
            name = m.group(1)
        elif kind_of(it) != "cd":
            s = re.sub(r"[\(（【\[〔《＜<].*?(?:[\)）】\]〕》＞>]|$)", " ", text)
            s = _EDITION.sub(" ", s).replace("/", " ")
            s = re.split(r"\s*(?:第\s*[0-9一二三四五六七八九十]+\s*[巻期]|[上下]巻|Season\s*\d+|Vol\.?\s*\d+|"
                         r"(?<![A-Za-z])[0-9]+(?![A-Za-z])|[〜~:]|\s-)", s, flags=re.I)[0]
            words = s.split()
            name = words[0] if words else ""
            if len(words) > 1 and (len(name) < 4 or name.isascii() and words[1].isascii()):
                name += words[1]  # 「SAKAMOTO DAYS」のような2語の題名や、短すぎる先頭語をつなぐ
            name = re.sub(r"(?<=.{2})(?:原画集|画集|公式設定資料集|設定資料集)$", "", name)
    tag = re.sub(r"[^\w]|_", "", unicodedata.normalize("NFKC", name))
    if (not 2 <= len(tag) <= 24 or tag.isdigit() or tag.isascii() and len(tag) < 4
            or any(w in tag.lower() for w in _NOT_A_WORK)):
        return ""
    return "#" + tag


def _weight(text: str) -> int:
    """Xの文字数の数え方（半角1・全角2、上限280）に合わせた長さ。"""
    return sum(1 if ord(c) < 0x1100 else 2 for c in text)


def post_text(cfg: dict, it: dict) -> str:
    """投稿文。商品ページのリンクを入れ、Xの文字数上限に収まるよう特典を後ろから削る。"""
    base = cfg["site"]["base_url"].rstrip("/")
    url = f"{base}/ja/items/{it['id']}.html"
    tags = TAGS.get(kind_of(it)) or cfg["site"]["hashtags_ja"]
    work = series_tag(it)
    if work:  # 作品名のタグを先頭に。数が増えすぎないよう、全体で3個までにする
        tags = " ".join([work] + [t for t in tags.split() if t != work][:2])
    name, bonus = title(it), list(it["ai"].get("bonus_ja") or [])

    def make() -> tuple[str, int]:
        lines = [f"【予約受付中】{name}", f"発売日：{date_ja(it)}", f"価格：{price_ja(it)}"]
        if bonus:
            lines.append("特典：" + "、".join(bonus))
        head = "\n".join(lines) + "\n"
        tail = "\n" + tags
        return head + url + tail, _weight(head) + 23 + _weight(tail)  # リンクは長さに関係なく23字ぶん

    text, size = make()
    while size > 280 and bonus:
        bonus.pop()
        text, size = make()
    while size > 280 and len(name) > 10:
        name = name[:-2].rstrip() + "…"
        text, size = make()
    return text


POSTS_JS = """<script>
(function(){
var KEY='copied',box=document.getElementById('hide');
function load(){try{return JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){return {}}}
function save(d){try{localStorage.setItem(KEY,JSON.stringify(d))}catch(e){}}
function draw(){var d=load(),left=0;
document.querySelectorAll('.post').forEach(function(p){var when=d[p.dataset.id];
p.classList.toggle('done',!!when);
p.querySelector('.st').textContent=when?'コピー済み（'+when+'）':'';
p.querySelector('.undo').style.display=when?'':'none';
p.style.display=(when&&box.checked)?'none':'';if(!when)left++;});
document.getElementById('left').textContent='未コピー '+left+'件';}
document.querySelectorAll('.post').forEach(function(p){
p.querySelector('.copy').addEventListener('click',function(){
var t=p.querySelector('textarea');
(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).catch(function(){t.select();document.execCommand('copy');});
var d=load(),n=new Date();d[p.dataset.id]=(n.getMonth()+1)+'/'+n.getDate()+' '+n.getHours()+':'+('0'+n.getMinutes()).slice(-2);save(d);draw();});
p.querySelector('.undo').addEventListener('click',function(){var d=load();delete d[p.dataset.id];save(d);draw();});});
try{box.checked=localStorage.getItem('hideCopied')==='1'}catch(e){}
box.addEventListener('change',function(){try{localStorage.setItem('hideCopied',box.checked?'1':'0')}catch(e){}draw();});
draw();
})();
</script>"""


def build(cfg: dict, items: dict, today: dt.date) -> int:
    out = SITE / "ja"
    (out / "items").mkdir(parents=True, exist_ok=True)
    base = cfg["site"]["base_url"].rstrip("/")
    live = []
    for k, v in items.items():
        iso, _ = parse_sales_date(v.get("source", {}).get("salesDate") or "")
        if v.get("status") == "published" and iso and iso >= today.isoformat():
            live.append(dict(v, id=k, _date=iso))
    live.sort(key=lambda x: x["_date"])

    index = (f'<img class="hero" src="{base}/assets/header.jpg" alt="" width="1600" height="533">'
             f'<p class="meta">{today.year}年{today.month}月{today.day}日更新 ・ <span id="cnt">{len(live)}件</span></p>'
             + (filters(live) if live else "")
             + "<h2>予約受付中の限定版</h2>"
             + ("".join(card(cfg, i) for i in live) or '<p class="meta">現在、掲載中の商品はありません。</p>')
             + (FILTER_JS if live else ""))
    (out / "index.html").write_text(page(cfg, "", index, ""), encoding="utf-8")
    for it in live:
        (out / "items" / f"{it['id']}.html").write_text(item_page(cfg, it), encoding="utf-8")

    # SNS用の投稿文。新しく見つけた順に並べる。コピーした記録は、見ている端末のブラウザに残す
    newest = sorted(live, key=lambda x: x.get("first_seen", ""), reverse=True)[:40]
    blocks = "".join(
        f'<div class="post" data-id="{e(i["id"])}"><textarea readonly rows="8">{e(post_text(cfg, i))}</textarea>'
        '<button type="button" class="copy">コピー</button> <span class="st meta"></span> '
        '<button type="button" class="undo">取り消し</button></div>' for i in newest)
    posts = ('<h1>SNS用の投稿文</h1><p class="meta">新しく見つけた順です。ボタンでコピーして、そのまま投稿できます。'
             'コピーした記録は、この端末のブラウザに残ります。</p>'
             '<p><span id="left" class="meta"></span>　<label class="meta"><input type="checkbox" id="hide"> コピー済みを隠す</label></p>'
             + (blocks or '<p class="meta">投稿文はまだありません。</p>') + POSTS_JS)
    (out / "posts.html").write_text(page(cfg, "SNS用の投稿文", posts, "posts.html"), encoding="utf-8")
    return len(live)
