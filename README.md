# AIと作った図鑑＆アプリ置き場。

スマホで使う小さなWebアプリの置き場です。

- **野菜のタネ・苗 図鑑** — https://xnuilandroid-bit.github.io/vegetable-zukan/
- **塊根植物図鑑** — https://xnuilandroid-bit.github.io/caudex-zukan/
- **果樹図鑑** — https://xnuilandroid-bit.github.io/fruit-zukan/
- **観葉植物図鑑** — https://xnuilandroid-bit.github.io/houseplant-zukan/
- **日本の山野草図鑑** — https://xnuilandroid-bit.github.io/wildflower-zukan/
- **日本の野草図鑑** — https://xnuilandroid-bit.github.io/yasou-zukan/
- **多肉・サボテン図鑑** — https://xnuilandroid-bit.github.io/succulent-zukan/
- **蘭図鑑** — https://xnuilandroid-bit.github.io/orchid-zukan/
- **バラ図鑑** — https://xnuilandroid-bit.github.io/rose-zukan/
- **花図鑑** — https://xnuilandroid-bit.github.io/flower-zukan/
- **食虫植物図鑑** — https://xnuilandroid-bit.github.io/carnivorous-zukan/
- **庭木・花木・樹木図鑑** — https://xnuilandroid-bit.github.io/tree-zukan/
- **水草図鑑** — https://xnuilandroid-bit.github.io/aquatic-zukan/
- **球根植物図鑑** — https://xnuilandroid-bit.github.io/bulb-zukan/
- **鉢・プランター図鑑** — https://xnuilandroid-bit.github.io/pot-zukan/
- **園芸用土・肥料図鑑** — https://xnuilandroid-bit.github.io/soil-fertilizer-zukan/
- **きのこ図鑑** — https://xnuilandroid-bit.github.io/mushroom-zukan/
- **100均 買い物リスト** — https://xnuilandroid-bit.github.io/100yen-list/
- **買い忘れ防止リスト** — https://xnuilandroid-bit.github.io/shopping-list/
- **ぽってりプランツ（テスト中）** — https://xnuilandroid-bit.github.io/caudex-game/

検索エンジン向けに `sitemap.xml` と `robots.txt` を置いています（https://xnuilandroid-bit.github.io/sitemap.xml）。

どれも単体の `index.html`（+ 図鑑の写真）だけで動きます（外部CSS・JSなし）。スマホはブラウザの「ホーム画面に追加」でアプリのように使えます。

| ページ | ファイル |
|---|---|
| ポータル | `index.html` |
| 野菜図鑑 | `vegetable-zukan/index.html` |
| 塊根植物図鑑 | `caudex-zukan/index.html` |
| 果樹図鑑 | `fruit-zukan/index.html` + `fruit-zukan/assets/` |
| 観葉植物図鑑 | `houseplant-zukan/index.html` + `houseplant-zukan/assets/` |
| 日本の山野草図鑑 | `wildflower-zukan/index.html` + `wildflower-zukan/assets/` |
| 日本の野草図鑑 | `yasou-zukan/index.html` + `yasou-zukan/assets/` |
| 多肉・サボテン図鑑 | `succulent-zukan/index.html` + `succulent-zukan/assets/` |
| バラ図鑑 | `rose-zukan/index.html` + `rose-zukan/assets/` |
| 園芸用土・肥料図鑑 | `soil-fertilizer-zukan/index.html` + `soil-fertilizer-zukan/assets/` |
| 球根植物図鑑 | `bulb-zukan/index.html` + `bulb-zukan/assets/` |
| 鉢・プランター図鑑 | `pot-zukan/index.html` + `pot-zukan/assets/` |
| 花図鑑 | `flower-zukan/index.html` + `flower-zukan/assets/` |
| 100均リスト | `100yen-list/index.html` |
| ぽってりプランツ（テスト中） | `caudex-game/index.html` + `caudex-game/assets/` |

## ホーム画面に追加したときの設定（PWA）

各サイトのフォルダに `manifest.webmanifest` とアイコン（`icon-192.png` / `icon-512.png` / `*-maskable.png` / `apple-touch-icon.png`）を置いています。

- ホーム画面から開くと `?utm_source=homescreen&utm_medium=pwa` 付きで開くので、Google アナリティクス（GA4 `G-W3WQ7QD21B`）の「集客 → トラフィック獲得」で `homescreen / pwa` として見分けられます。
- アイコンと manifest の原本は `pwa-icons/out/<サイト名>/`。作り直すときは `python3 pwa-icons/generate_icons.py`、公開は `bash publish-gh-pages.sh`（`pwa-icons/out` から各サイトへ自動でコピーされます）。
  ただし山野草図鑑（`wildflower-zukan/`）・野草図鑑（`yasou-zukan/`）と多肉・サボテン図鑑（`succulent-zukan-pickle/`）、観葉植物図鑑（`houseplant-zukan/`）、バラ図鑑（`rose-zukan/`）・花図鑑（`flower-zukan/`）は、各アプリのフォルダに同梱した manifest・アイコンが原本です。

入力した内容（追加した野菜、買い物リスト）はブラウザの localStorage に保存され、サーバーには送られません。写真は Wikimedia Commons のものを同梱しています。

## ぽってりプランツ（塊根植物育成ゲーム・静的版・テスト中）

元は Hatch の space（React + サーバーアクション + SQLite）で作ったゲームです。GitHub Pages ではサーバーが動かないため、ゲームの処理（成長・水やり・ライト・ファン・売却・図鑑）をすべてブラウザ側の localStorage に移植した静的版を `caudex-game/` に置いています。あそんだデータはお使いのブラウザにだけ保存されます。

- ソースとビルド: `caudex-game-static/`（`bash build.sh` で `dist/` を作り、`publish-gh-pages.sh` が `gh-pages-site/caudex-game/` へコピー）
- 元プロジェクト: Hatch space `kuai-gen-zhi-wu-yu-cheng-gemu`
