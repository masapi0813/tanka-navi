# 単価ナビ

楽天市場の食品・日用品を「1kgあたり」「1Lあたり」の価格に換算して比較するサイトです。
GitHub Actions が毎日、楽天の公式APIで商品を取得し、GitHub Pages に自動で公開します。費用はかかりません。

## しくみ

```
毎日 5:17（日本時間）GitHub Actions が起動
  ├─ scripts/fetch.py        楽天市場 商品検索API → 商品名から容量を読み取り、単価ランキングを作成
  ├─ data/ をコミット         最安単価の推移（history.json）を蓄積
  ├─ scripts/build.py        静的HTMLを生成
  ├─ scripts/check_site.mjs  Playwright で表示崩れ・PR表記・リンクを確認（問題があれば公開を中止）
  └─ GitHub Pages に公開
```

- 楽天のページをスクレイピングしたり自動操作したりはせず、**公式APIだけ**を使っています。
- 送料別の商品、「選べる」商品、容量が読み取れない商品は、誤った単価を出さないようにランキングから除外しています。
- カテゴリやキーワードは `config/categories.json` で変更できます。

## 初回セットアップ（運営者が行う作業）

1. **楽天会員**でログインし、[楽天アフィリエイト](https://affiliate.rakuten.co.jp/)の利用を開始する。
2. [楽天ウェブサービス](https://webservice.rakuten.co.jp/)でアプリを登録し、**アプリID**と**アクセスキー**を取得する。
   アフィリエイトIDはこのサイトの管理画面で確認できます。
3. GitHub リポジトリの **Settings → Secrets and variables → Actions** に、次の3つを登録する。
   - `RAKUTEN_APP_ID`
   - `RAKUTEN_ACCESS_KEY`
   - `RAKUTEN_AFFILIATE_ID`
4. **Settings → Pages** で、Source を **GitHub Actions** に設定する。
5. **Actions** タブで「毎日更新して公開」を選び、**Run workflow** で初回を実行する。

公開URL: `https://<GitHubユーザー名>.github.io/<リポジトリ名>/`

## 開発

```bash
python -m pytest -q          # テスト
python scripts/build.py      # サイト生成（site/）
npm install && node scripts/check_site.mjs --screenshots shots   # 表示チェック
```
