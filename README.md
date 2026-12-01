# Japan Manga Limited Editions

日本の漫画の特装版・限定版の発売情報を、毎日自動で英語サイトにまとめる仕組みです。

サイト: https://manga-daisuki.github.io/manga-limited-editions/

## 毎日の流れ（自動）

1. 楽天ブックスの公式APIから、特装版・限定版・同梱版の新着を取得
2. AIが対象外（通常版、成人向けなど）を除外し、英語の紹介文を作成
3. 別のAI呼び出しが元データと照合し、根拠のない記述があれば掲載しない
4. サイトを生成して GitHub Pages に公開

発売日・価格・ISBN・出版社は元データをそのまま表示し、AIには書かせていません。

毎日 06:17（日本時間）に自動で動きます。手動で動かすときは Actions → daily → Run workflow を押します。

## 必要なキー

Settings → Secrets and variables → Actions → New repository secret で、次の3つを登録します。

| 名前 | 中身 |
|---|---|
| RAKUTEN_APP_ID | 楽天ウェブサービスのアプリケーションID |
| RAKUTEN_ACCESS_KEY | 楽天ウェブサービスのアクセスキー |
| GEMINI_API_KEY | Google AI Studio で発行する Gemini の APIキー（無料枠） |

## 調整するところ

config.toml だけを書き換えます。

- [fetch] keywords：検索する語
- [ai] max_new_items_per_run：1日にAIが処理する件数の上限（費用の上限）
- [[links]]：購入先リンク。アフィリエイトの審査が通ったら追加

## 記録

- data/items.json：取得した商品と判定結果（published / excluded / rejected）
- data/stats.json：毎日の件数（取得、新着、掲載、除外、破棄、エラー）
