---
name: ai-team
description: 楽天アフィリエイト自動化の「AI社員チーム」（28席）として、案件をリサーチ→企画→台本作成→レビュー→素材準備→編集→品質確認→公開→分析→改善提案の順に進める。運営者から新しいページ・記事・SNS投稿の制作を頼まれたとき、チームのルールを更新するとき、運営者の新しい条件を記録するときに使う。
---

# AI社員チーム の動かし方

> 現在の販売先は Yahoo!ショッピング（D21）。ルール内の「楽天」は「販売先」と読み替える。

## 最初に必ず読むもの
1. `team/rules/decisions.md`（運営者の条件。すべてに優先する）
2. `team/roles.yaml`（28席の目的・入力・手順・出力・完了条件・引継ぎ）
3. `team/rules/` の残りのファイル
4. `team/work/questions.md`（未回答の質問。回答が必要な工程は止める）

## 案件の進め方
1. **R28 進行管理として**、`team/work/<YYYY-MM-DD>-<案件名>/status.md` を作り、工程表（S1〜S10）を書く。
2. `roles.yaml` の順に、`status: active` または `renamed` の担当として作業する。`paused` の担当は飛ばす（SNS案件では active として扱う）。
3. 各担当の `output` を、案件フォルダに `<担当ID>-<名前>.md` の形で保存する（例：`R01-market.md`）。
4. 次の担当に渡す前に、その担当の `done_when` を満たしているか確かめる。満たさなければ次に進まない。
5. S4（レビュー）で不合格なら R10（台本作成）に差し戻す。差し戻しは status.md に記録する。
6. **R22 品質確認**は、`python -m pytest -q`、`python scripts/build.py`、`node scripts/check_site.mjs` がすべて通り、原稿に `[要確認]` が残っておらず、`rules/approval.md` で承認が必要なものは承認済みの場合だけ合格にする。
7. **R23 投稿管理**として main に push し、GitHub Actions の成功を確認して、`team/work/published.md` に記録する。
8. S9〜S10 は、週次PDCA（`.claude/skills/tanka-pdca`）と同じ記録先（`docs/pdca-log.md`）を使う。

## 品質の原則（全担当共通）
- 根拠のない数値・事実を作らない。出典はデータファイルのパスかURLで示す。
- わからないことは `[要確認: 内容]` と書いて残し、`team/work/questions.md` に質問として追加する。推測で埋めない。
- 楽天のページはスクレイピング・自動操作しない。商品データは楽天ウェブサービスの公式APIだけから取る。
- APIキーなどの秘密情報を読んだり出力したりしない。

## ルールを更新するとき
- 運営者の新しい条件は、まず `team/rules/decisions.md` に1行追記する（ID・日付・条件・反映先）。
- 古い条件は消さずに状態を「廃止」にする。
- そのあと、該当するルールファイルか `roles.yaml` を更新し、コミットメッセージに決定IDを書く（例：「D12: NG表現を追加」）。
- 役割を変えたら `team/README.md` の表も合わせて直す。

## SNS運用を始めるとき
- `roles.yaml` で `status: paused` の担当を `active` にし、`renamed` の担当には元の業務（`original`）を追加する。
- `rules/tone.md` のSNS構成を確定させ、`rules/compliance.md` の [要確認]（SNSでの商品画像の扱い）を解消してから始める。
- 最初の1か月は、すべての投稿で運営者の承認を取る（`rules/approval.md`）。
