# アプリ置き場

スマホで使う小さなWebアプリの置き場です。

- **野菜のタネ・苗 図鑑** — https://xnuilandroid-bit.github.io/vegetable-zukan/
- **塊根植物図鑑** — https://xnuilandroid-bit.github.io/caudex-zukan/
- **果樹図鑑** — https://xnuilandroid-bit.github.io/fruit-zukan/
- **100均 買い物リスト** — https://xnuilandroid-bit.github.io/100yen-list/

どれも単体の `index.html`（+ 図鑑の写真）だけで動きます（外部CSS・JSなし）。スマホはブラウザの「ホーム画面に追加」でアプリのように使えます。

| ページ | ファイル |
|---|---|
| ポータル | `index.html` |
| 野菜図鑑 | `vegetable-zukan/index.html` |
| 塊根植物図鑑 | `caudex-zukan/index.html` |
| 果樹図鑑 | `fruit-zukan/index.html` + `fruit-zukan/assets/` |
| 100均リスト | `100yen-list/index.html` |

入力した内容（追加した野菜、買い物リスト）はブラウザの localStorage に保存され、サーバーには送られません。写真は Wikimedia Commons のものを同梱しています。
