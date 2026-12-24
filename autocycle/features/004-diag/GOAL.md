# 004: diag(A) — 対角化

式バーの行列関数に `diag` を追加する。`diag(M1)` で A = P D P⁻¹ となる P（固有ベクトルを並べた行列）と D（対角行列）を返す。

## 仕様
- 結果の形: `{"type": "diag", "P": [[..]], "PLatex": "...", "D": [[..]], "DLatex": "..."}`（既存の `jord` と同じ作り。`_component_payload` が使える）
- P は正則で、P⁻¹ A P = D、D は対角行列
- 対角化できない行列（例 [[2,1],[0,2]]）は `{"type": "error", "code": "NOT_DIAGONALIZABLE", "message": "この行列は対角化できません"}`
- 正方行列でないときは `{"type": "error", "code": "NON_SQUARE_MATRIX", "message": "この演算は正方行列でのみ実行できます"}`。
  注意: 既存の `det` などは正方でない行列に `CALC_VALUE_ERROR` を返してしまう（SymPy の NonSquareMatrixError が ValueError として先に捕まるため）。
  新しい関数では、関数の中で正方かを確かめて `CalcInputError(..., code="NON_SQUARE_MATRIX")` を送出すること。既存関数の挙動は変えない。
- 結果ログの表示: `static/js/calc/displayResult.js` に `case "diag":` を追加し、`jord` と同じく P と D をラベル付きの行列（「追加」付き）で出す

## 触る場所
| 場所 | 内容 |
|---|---|
| `expr_calc.py` | `_base_env()` に `"diag"`、`_RESERVED_SYMBOL_NAMES` に `diag`、`_process_result()` に P/D の形 |
| `static/js/expr/symbolName.js` | 予約名に `"diag"` |
| `templates/index.html` | 「行列」タブにボタン `<button type="button" class="op-btn analysis-func" data-op="diag">diag</button>` |
| `static/js/calc/displayResult.js` | `case "diag":` |
| `static/help.html` | `<li><code>diag</code>：対角化（P と D）</li>` |
| `PROJECT.md` | 予約名の一覧に `` `diag` `` |

既存のテストと 001〜003 のテストは全部通ったままにすること。
