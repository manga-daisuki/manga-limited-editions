"""AIによる選別・英語化と、別のAI呼び出しによる検品。

発売日・価格・ISBN・出版社は元データをそのまま表示するので、AIには書かせない。
AIが書くのは説明文だけにして、事実の誤りが入り込む余地を小さくしている。
"""
import json
import re

WRITER_SYSTEM = """You prepare listings for an English-language site that tells overseas manga collectors about Japan-only special and limited editions.

You receive one product record from a Japanese bookstore API. Use ONLY the information in that record. Never add facts from your own knowledge about the series, its plot, its popularity, or the bonus items.

Return a single JSON object and nothing else, with these keys:
- "include": true only if this is a manga volume sold as a special, limited or bundled edition. false for regular editions, novels, magazines, art-free reprints, or anything aimed at adults only (18+).
- "exclude_reason": short reason when include is false, else "".
- "title_en": the product title for English readers. Romanize the Japanese title (Hepburn). Keep the volume number. Translate edition words (e.g. "Special Edition", "Limited Edition").
- "edition_type": one of "Special Edition", "Limited Edition", "Bundle Edition".
- "bonus_items": list of bonus items explicitly named in the record, in English. Empty list if none are named.
- "summary": 1-2 plain sentences (max 45 words) describing what this edition is, based only on the record. Do not mention price or release date. No hype words."""

VERIFIER_SYSTEM = """You are a strict fact checker. You receive SOURCE (a product record in Japanese) and DRAFT (an English listing written from it).

Fail the draft if it contains any claim that the SOURCE does not support: invented bonus items, plot or popularity statements, wrong volume number, wrong edition type, or a title that is not a romanization/translation of the source title. Romanization and translation themselves are allowed.

Return a single JSON object and nothing else: {"ok": true or false, "issues": [short strings]}"""


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


class Ai:
    def __init__(self, model: str):
        import anthropic
        self.client = anthropic.Anthropic()  # ANTHROPIC_API_KEY を環境変数から読む
        self.model = model

    def _ask(self, system: str, user: str) -> dict:
        msg = self.client.messages.create(
            model=self.model, max_tokens=700, system=system,
            messages=[{"role": "user", "content": user}],
        )
        return _parse_json("".join(b.text for b in msg.content if b.type == "text"))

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
    if edition not in ("Special Edition", "Limited Edition", "Bundle Edition"):
        edition = "Special Edition"
    bonus = [str(b).strip()[:120] for b in (d.get("bonus_items") or []) if str(b).strip()][:8]
    return {"include": True, "title_en": title[:200], "edition_type": edition,
            "bonus_items": bonus, "summary": summary[:400]}
