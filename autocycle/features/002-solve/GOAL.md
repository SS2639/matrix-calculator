# 002: solve(M) — 連立一次方程式

式バーの行列関数に `solve` を追加する。引数は**拡大係数行列 [A | b]**（最後の列が右辺 b、残りが係数行列 A）を 1 つ。
（式バーの関数は 1 引数で、カンマが無いため。）

## 結果の形（`_process_result` で JSON にする）
解の状況を `status` で区別する。値の行列はすべて既存の `values` と同じ「セル文字列の 2 次元配列」で、n×1（列ベクトル）。
LaTeX は既存と同じく `_matrix_parts` で作る。

| 状況 | JSON |
|---|---|
| 解がただ 1 つ | `{"type": "solve", "status": "unique", "x": [[..],..], "xLatex": "..."}` |
| 解が無数 | `{"type": "solve", "status": "infinite", "particular": [[..],..], "particularLatex": "...", "basis": [ [[..],..], ... ], "basisLatex": ["...", ...], "freeCount": k}` |
| 解なし | `{"type": "solve", "status": "none"}` |

- 無数のとき、解全体は `particular + t1*basis[0] + ... + tk*basis[k-1]`。`particular` は自由変数をすべて 0 にした解、`basis` は同次方程式 A x = 0 の解空間の基底で、`k = n - rank(A)`
- 列が 2 未満の行列は `{"type": "error", "code": "SOLVE_SHAPE", "message": "拡大係数行列（2列以上）を入力してください"}`
- 結果ログの表示（`static/js/calc/displayResult.js` に `case "solve":` を追加）
  - unique: ラベル `x` の行列（既存の `appendLabeledMatrix` で「追加」付き）
  - infinite: 文言「解は無数にあります（自由変数 k 個）」＋ `x₀`（particular）と `v1`〜`vk`（basis）の行列
  - none: 文言「解はありません」

## 触る場所
| 場所 | 内容 |
|---|---|
| `expr_calc.py` | `_base_env()` に `"solve"`、`_RESERVED_SYMBOL_NAMES` に `solve`、`_process_result()` に solve の形 |
| `static/js/expr/symbolName.js` | 予約名に `"solve"` |
| `templates/index.html` | 「行列」タブにボタン `<button type="button" class="op-btn analysis-func" data-op="solve">solve</button>` |
| `static/js/calc/displayResult.js` | `case "solve":` の表示 |
| `static/help.html` | `<li><code>solve</code>：連立一次方程式（拡大係数行列 [A | b] を渡す）</li>` |
| `PROJECT.md` | 予約名の一覧に `` `solve` `` と、solve の結果の形の説明 |

既存のテスト（tests/test_app.py）と、001 の rank のテストは全部通ったままにすること。
