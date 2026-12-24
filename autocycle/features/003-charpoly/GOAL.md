# 003: charpoly(A) — 特性多項式

式バーの行列関数に `charpoly` を追加する。`charpoly(M1)` で特性多項式 det(λI − A) を返す（最高次の係数が 1）。

## 仕様
- 変数は `λ`（SymPy の `Symbol("λ")`）。LaTeX は `λ` または `\lambda`（どちらでも画面では λ と表示される）
- 結果はスカラー: `{"type": "scalar", "value": "λ**2 - 5*λ - 2", "latex": "..."}`（value は展開した多項式）
- 正方行列でないときは `{"type": "error", "code": "NON_SQUARE_MATRIX", "message": "この演算は正方行列でのみ実行できます"}`。
  注意: 既存の `det` などは正方でない行列に `CALC_VALUE_ERROR` を返してしまう（SymPy の NonSquareMatrixError が ValueError として先に捕まるため）。
  新しい関数では、関数の中で正方かを確かめて `CalcInputError(..., code="NON_SQUARE_MATRIX")` を送出すること。既存関数の挙動は変えない。
- 独立変数（例 `x`）を含む行列もそのまま式として計算する

## 触る場所
| 場所 | 内容 |
|---|---|
| `expr_calc.py` | `_base_env()` に `"charpoly"`、`_RESERVED_SYMBOL_NAMES` に `charpoly` |
| `static/js/expr/symbolName.js` | 予約名に `"charpoly"` |
| `templates/index.html` | 「行列」タブにボタン `<button type="button" class="op-btn analysis-func" data-op="charpoly">charpoly</button>` |
| `static/help.html` | `<li><code>charpoly</code>：特性多項式 det(λI − A)</li>` |
| `PROJECT.md` | 予約名の一覧に `` `charpoly` `` |

既存のテストと 001〜002 のテストは全部通ったままにすること。
