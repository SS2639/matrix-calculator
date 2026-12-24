# 001: rank(A) — 行列の階数

式バーの行列関数に `rank` を追加する。`rank(M1)` で行列の階数（一次独立な行の最大数）を返す。

## 仕様
- 任意の m×n 行列を受け付ける（正方でなくてよい）
- 結果はスカラー: `{"type": "scalar", "value": "2", "latex": "2"}`（value は整数の文字列）
- 零行列の階数は 0
- 独立変数（例 `x`）を含む行列は SymPy の `Matrix.rank()` と同じ扱い（一般の値として計算）

## 触る場所（matrixCalculater の作りに合わせる）
| 場所 | 内容 |
|---|---|
| `expr_calc.py` `MatrixCalculator._base_env()` | `"rank"` を登録 |
| `expr_calc.py` `_RESERVED_SYMBOL_NAMES` | `rank` を追加 |
| `static/js/expr/symbolName.js` | 予約名の一覧に `"rank"` を追加 |
| `templates/index.html` | 「行列」タブにボタン `<button type="button" class="op-btn analysis-func" data-op="rank">rank</button>` |
| `static/help.html` | `<li><code>rank</code>：階数</li>` を行列関数の説明に追加 |
| `PROJECT.md` | 予約名の一覧に `` `rank` `` を追加 |

既存のテスト（tests/test_app.py）は全部通ったままにすること。
