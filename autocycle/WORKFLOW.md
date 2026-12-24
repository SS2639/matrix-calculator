# 進め方（理想 → 提案 → 決定 → 自動実装）

ユーザーの理想に向けて Claude が機能を提案し、ユーザーの決定・意見を反映しながら、
自動開発ループ（`C:\pythonapp\auto-cycle`）で matrixCalculater に機能を積み上げていく。
やり取りはすべてチャットで行い、Claude が内容をこのフォルダのファイルに記録する。

## 場所

| もの | 場所 |
|---|---|
| ユーザーの普段の作業 | `C:\pythonapp\matrixCalculater`（main ブランチ。自動ループは触らない） |
| 自動実装の作業場所 | `C:\pythonapp\matrixCalculater-auto`（ブランチ `autocycle/math-features`） |
| 理想・決定・機能の仕様 | `autocycle/`（このフォルダ。git で管理） |
| 自動ループのテスト | `tests/autocycle/<機能>/`（既存の `tests/test_app.py` には触れない） |
| ループの実行記録 | `autocycle/runs/`（git の管理外） |
| ループ本体 | `C:\pythonapp\auto-cycle\auto_cycle.py` |

## サイクル

1. **理想**: ユーザーの言葉を `VISION.md` に記録する。変わったら更新し、変更履歴を残す。
2. **提案**: `VISION.md`・`DECISIONS.md`・現在のコードを読み、次の機能を 3〜5 個提案する
   （理想のどこに効くか・大きさ・確かめ方を添える。却下された方向は出さない）。
3. **決定**: ユーザーの決定と意見を `DECISIONS.md` に原文で記録する。
4. **仕様とテスト**: 採用された機能ごとに `features/NNN-名前/` に `GOAL.md`・`tests/`・`hidden_tests/` を作る。
5. **実装**: worktree で次を実行する。
   ```powershell
   cd C:\pythonapp\matrixCalculater-auto
   python C:\pythonapp\auto-cycle\auto_cycle.py autocycle\features\NNN-名前 --project autocycle --app . --model sonnet
   ```
   採点は「既存のテスト＋この機能までの全機能のテスト」で行う。
6. **確認と報告**: Claude がブラウザで UI を確認し、結果を報告して `DECISIONS.md` に追記する。2 に戻る。
7. **取り込み**: main への取り込み（マージ）は、ユーザーの指示があったときだけ行う。

## 機能を 1 つ足すときに触る場所（matrixCalculater の作り）

| 場所 | 内容 |
|---|---|
| `expr_calc.py` の `MatrixCalculator._base_env()` | 関数の本体を登録 |
| `expr_calc.py` の `_RESERVED_SYMBOL_NAMES` | 予約名に追加 |
| `expr_calc.py` の `_process_result()` | 新しい結果の形を JSON にする（必要なとき） |
| `static/js/expr/symbolName.js` | 画面側の予約名に追加 |
| `templates/index.html` | 式バーのボタン（`data-op="名前"`） |
| `static/js/calc/displayResult.js` | 新しい結果の形の表示（必要なとき） |
| `static/help.html`・`PROJECT.md` | 説明と予約名一覧 |
