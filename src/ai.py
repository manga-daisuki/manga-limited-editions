"""AIによる選別・英語化と、別のAI呼び出しによる検品。

発売日・価格・ISBN・出版社は元データをそのまま表示するので、AIには書かせない。
AIが書くのは説明文だけにして、事実の誤りが入り込む余地を小さくしている。
"""
import json
import os
import re
import time
import unicodedata

import requests

API = "https://generativelanguage.googleapis.com/v1beta"

WRITER_SYSTEM = """You prepare listings for a site that tells collectors about Japanese special and limited editions of manga and anime products.

You receive one product record from a Japanese store API. Use ONLY the information in that record. Never add facts from your own knowledge about the work, its plot, its popularity, or the bonus items.

The record's "kind" field says which store search found it: "manga", "bluray", "cd" or "artbook".

Return a single JSON object and nothing else, with these keys:
- "include": true only if the record matches its kind:
  - manga: a manga volume sold as a special, limited or bundled edition.
  - bluray: an anime Blu-ray or DVD sold as a limited edition (for example 初回限定版, 完全生産限定版, 初回生産限定版).
  - cd: a music CD that the record itself says is an anime opening, ending, theme or insert song, or an anime soundtrack, sold as a limited edition (for example 初回限定盤, 期間生産限定盤, アニメ盤).
  - artbook: an art book, illustration collection or setting/production material book that the record itself ties to a manga, anime or game work or to a manga artist or illustrator.
  false for regular editions, novels, magazines, live-action titles, music with no anime tie-in stated in the record, fine-art or photo books, used items, or anything aimed at adults only (18+).
- "exclude_reason": short reason when include is false, else "".
- "title_en": the product title for English readers. Romanize the Japanese title (Hepburn). Keep the volume number and, for a CD, the artist name. Translate edition words (e.g. "Special Edition", "Limited Edition").
- "edition_type": one of "Special Edition", "Limited Edition", "Bundle Edition", "Art Book" (use "Art Book" only for kind artbook).
- "bonus_items": list of bonus items explicitly named in the record, in English. Empty list if none are named.
- "summary": 1-2 plain sentences (max 45 words) describing what this edition is, based only on the record. Do not mention price or release date. No hype words.
- "title_ja": the Japanese work title with volume number and edition name, copied from the record but with store phrases removed (for example remove 〔予約〕, 【送料無料】, [本/雑誌], shop names, author credits).
- "series_ja": the name of the manga/anime work only, exactly as written in the record: no volume number, no edition words, no artist name, no brackets. For a CD, the anime the song belongs to. "" if unsure.
- "author": author name(s) exactly as written in the record, or "" if the record does not name them.
- "publisher": publisher or imprint name exactly as written in the record, or "" if the record does not name it.
- "bonus_ja": the same bonus items as "bonus_items", but in Japanese exactly as written in the record. Empty list if none are named."""

VERIFIER_SYSTEM = """You are a strict fact checker. You receive SOURCE (a product record in Japanese) and DRAFT (an English listing written from it).

Fail the draft if it contains any claim that the SOURCE does not support: invented bonus items, plot or popularity statements, wrong volume number, wrong edition type, or a title that is not a romanization/translation of the source title. Romanization and translation themselves are allowed.

Return a single JSON object and nothing else: {"ok": true or false, "issues": [short strings]}"""


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


class RateLimited(Exception):
    """AIの無料枠の上限に達した。残りは翌日に回す。"""


class Ai:
    """Gemini API（Google AI Studio の無料枠）を呼び出す。"""

    def __init__(self, models: list[str]):
        self.key = os.environ["GEMINI_API_KEY"]
        self.models = list(models)
        self.discovered = False

    def _post(self, model: str, system: str, user: str):
        return requests.post(
            f"{API}/models/{model}:generateContent", timeout=90,
            headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
            json={"system_instruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": user}]}],
                  "generationConfig": {"responseMimeType": "application/json"}})

    def _discover(self) -> list[str]:
        """設定したモデル名が使えないとき、いま使える Flash 系モデルを一覧から探す。"""
        r = requests.get(f"{API}/models", params={"pageSize": 200},
                         headers={"x-goog-api-key": self.key}, timeout=30)
        if r.status_code >= 400:
            raise RuntimeError(f"model list failed: {r.status_code} {r.text[:200]}")
        skip = ("image", "tts", "live", "audio", "embedding", "robotics", "computer")
        return [m["name"].split("/")[-1] for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and "flash" in m["name"] and not any(x in m["name"] for x in skip)]

    def _ask(self, system: str, user: str) -> dict:
        time.sleep(5)  # 1分あたりの回数制限にかからないよう間隔を空ける
        for attempt in range(2):
            last, limited = "", False
            for model in list(self.models):
                r = self._post(model, system, user)
                if r.status_code == 429:
                    time.sleep(30)
                    r = self._post(model, system, user)
                if r.status_code == 429:
                    limited = True
                    last = f"{model}: 429 {r.text[:200]}"
                    continue
                try:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    content = "".join(p.get("text", "") for p in parts)
                except Exception:  # このモデルが使えない場合は次の候補を試す
                    last = f"{model}: {r.status_code} {r.text[:300]!r}"
                    continue
                self.models = [model] + [m for m in self.models if m != model]
                return _parse_json(content)
            if limited:
                raise RateLimited(last)
            if self.discovered:
                break
            self.discovered = True
            self.models = self._discover()
        raise RuntimeError("AI call failed: " + last)

    def write(self, source: dict) -> dict:
        return self._ask(WRITER_SYSTEM, json.dumps(source, ensure_ascii=False))

    def verify(self, source: dict, draft: dict) -> dict:
        user = "SOURCE:\n" + json.dumps(source, ensure_ascii=False) + \
               "\n\nDRAFT:\n" + json.dumps(draft, ensure_ascii=False)
        return self._ask(VERIFIER_SYSTEM, user)


class FakeAi:
    """キーなしで全体の流れを試すための代役（--dry-run 用）。"""

    def write(self, source: dict) -> dict:
        title = source.get("title") or ""
        if "成人" in (source.get("itemCaption") or ""):
            return {"include": False, "exclude_reason": "adult only"}
        return {"include": True, "exclude_reason": "", "title_en": f"[dry-run] {title}",
                "edition_type": "Special Edition", "bonus_items": ["Sample bonus item"],
                "summary": "Dry-run placeholder text. The real run writes this with AI."}

    def verify(self, source: dict, draft: dict) -> dict:
        return {"ok": True, "issues": []}


def ground(draft: dict, source: dict) -> dict:
    """title_ja・author・publisher は、元データに実在する文字列だけを残す（AIの検品には回さない）。"""
    if not draft.get("include"):
        return draft

    def norm(s) -> str:
        return unicodedata.normalize("NFKC", str(s or "")).replace(" ", "")

    hay = norm(" ".join(str(v) for v in source.values() if v))
    for k in ("title_ja", "author", "publisher", "series_ja"):
        parts = [p for p in re.split(r"[\s/／・,、]+", str(draft.get(k) or "")) if p]
        if not parts or not all(norm(p) in hay for p in parts):
            draft[k] = ""
    draft["bonus_ja"] = [b for b in draft.get("bonus_ja") or [] if norm(b) and norm(b) in hay]
    return draft


def clean_draft(d: dict) -> dict:
    """AIの出力を決まった形に整える。形が崩れていたら例外にして掲載しない。"""
    if not isinstance(d.get("include"), bool):
        raise ValueError("include missing")
    if not d["include"]:
        return {"include": False, "exclude_reason": str(d.get("exclude_reason", ""))[:200]}
    title = str(d.get("title_en", "")).strip()
    summary = str(d.get("summary", "")).strip()
    if not title or not summary:
        raise ValueError("title_en or summary missing")
    edition = d.get("edition_type")
    if edition not in ("Special Edition", "Limited Edition", "Bundle Edition", "Art Book"):
        edition = "Special Edition"
    bonus = [str(b).strip()[:120] for b in (d.get("bonus_items") or []) if str(b).strip()][:8]
    extra = {k: str(d.get(k) or "").strip()[:160] for k in ("title_ja", "author", "publisher", "series_ja")}
    bonus_ja = [str(b).strip()[:80] for b in (d.get("bonus_ja") or []) if str(b).strip()][:8]
    return {"include": True, "title_en": title[:200], "edition_type": edition,
            "bonus_items": bonus, "summary": summary[:400], "bonus_ja": bonus_ja, **extra}
