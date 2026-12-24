# 005: null(A) / col(A) — 零空間・列空間の基底

式バーの行列関数に `null` と `col` を追加する。

- `null(M1)`: 零空間 { x | A x = 0 } の基底
- `col(M1)`: 列空間（A の列ベクトルが張る空間）の基底。A のピボット列（rref で主成分がある列）を元の A から取り出したもの

## 結果の形（`_process_result` で JSON にする）
`{"type": "basis", "kind": "null" | "col", "dim": k, "vectors": [ [[..],..], ... ], "vectorsLatex": ["...", ...]}`
- 各ベクトルは列ベクトル（null は n×1、col は m×1）のセル文字列の 2 次元配列
- 次元 0（零空間が {0} など）のときは `"dim": 0, "vectors": [], "vectorsLatex": []`
- 任意の m×n 行列を受け付ける

## 結果ログの表示（`static/js/calc/displayResult.js` に `case "basis":`）
- 見出し「零空間の基底（次元 k）」または「列空間の基底（次元 k）」
- 各ベクトルを `v1`, `v2`, … のラベル付き行列（「追加」付き）で出す
- 次元 0 のときは「{0}（次元 0）」と文字で出す

## 触る場所
| 場所 | 内容 |
|---|---|
| `expr_calc.py` | `_base_env()` に `"null"` と `"col"`、`_RESERVED_SYMBOL_NAMES` に両方、`_process_result()` に basis の形 |
| `static/js/expr/symbolName.js` | 予約名に `"null"` と `"col"` |
| `templates/index.html` | 「行列」タブにボタン `data-op="null"`（表示 null）と `data-op="col"`（表示 col）、class は `op-btn analysis-func` |
| `static/js/calc/displayResult.js` | `case "basis":` |
| `static/help.html` | `<li><code>null</code>：零空間の基底</li>` と `<li><code>col</code>：列空間の基底</li>` |
| `PROJECT.md` | 予約名の一覧に `` `null` `` と `` `col` `` |

既存のテストと 001〜004 のテストは全部通ったままにすること。
