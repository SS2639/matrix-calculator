# 契約

行列とスカラーの式を計算する Flask アプリです。操作の概要は [`static/help.html`](static/help.html) にあります。

## 独立変数

種類は `scalar` だけです。定義は欄で、式の中の関数呼び出しにはしません。一つの名前につき宣言は一つです。`a` と `A` は別の独立変数です。

名前は前後の空白を除いたあと、`^[A-Za-z][A-Za-z0-9_]{0,31}$` に合うものだけです。大文字と小文字は保持します。個数と長さの上限は README の `MATRIX_CALC_MAX_SYMBOL_COUNT` と `MATRIX_CALC_MAX_SYMBOL_NAME_CHARS` です。

予約されるのは、評価環境の関数・定数、Python のキーワード、`__` で始まる名前です。

関数を足すときは `function_registry.py` に書いて `python tools/gen_functions.py` を実行します（ボタン・予約名・help・下の一覧が書き出されます）。

<!-- BEGIN GENERATED: reserved (tools/gen_functions.py) -->
`Matrix` `sqrt` `exp` `log` `abs` `sin` `cos` `tan` `asin` `acos` `atan` `sinh` `cosh` `tanh` `asinh` `acosh` `atanh` `det` `tr` `norm` `t` `H` `inv` `LU` `QR` `SVD` `jord` `diag` `eig` `charpoly` `rref` `rank` `null` `col` `solve` `lsq` `gauss` `roots` `dsolve` `grad` `div` `rot` `laplacian` `E` `Float` `Integer` `Rational` `cross` `dot` `i` `pi`
<!-- END GENERATED: reserved -->

欄の下に出す文言:

| 入力 | 文言 |
|---|---|
| 数値として読めるもの | 独立変数名に数値は使えません |
| 文法に合わないもの、予約名 | この名前は使えません |
| 既にある独立変数と同じ名前 | 同じ名前の独立変数があります |

サーバが返すコード:

| code | 条件 |
|---|---|
| `INVALID_SYMBOL_TABLE` | `symbols` がオブジェクトでない、またはエントリの形が不正 |
| `INVALID_SYMBOL_NAME` | 文法違反、または数値 |
| `RESERVED_SYMBOL_NAME` | 予約名 |
| `SYMBOL_LIMIT_EXCEEDED` | 個数上限を超える |
| `SYMBOL_KIND_UNSUPPORTED` | `scalar` 以外 |
| `UNKNOWN_SYMBOL` | 式またはセルにある未宣言の名前 |
| `MATRIX_FUNCTION_UNDEFINED` | 正方行列にかけたスカラー関数が、固有値で定義されず計算できない（例: `log` に固有値 0 の行列）。メッセージは `この行列には log を計算できません` で始まる |
| `MATRIX_SCALAR_ADD` | 2×2 以上（ベクトルを含む）の行列と数（または独立変数を含む式）の `+` `-`。メッセージは `行列と数の足し算・引き算はできません` で始まり、行列の形を含む（`shape` に [行, 列]）。1×1 行列は中の数として計算し `scalar` で返す |
| `NON_SQUARE_MATRIX` | 正方行列でのみできる演算（スカラー関数を行列にかけた場合を含む）に、正方でない行列を渡した（`shape` に [行, 列]） |

スカラー関数（`abs` 以外）を 2×2 以上の正方行列にかけると行列の関数 f(A) として計算し `matrix` で返します（1×1 は中の数にかけて `scalar`）。`abs` は成分ごとです。

虚数単位の綴りは `i` だけです。セルや式の識別子 `i` は独立変数を探さず、SymPy の `I` として評価します。`I` は独立変数名にできます。`I1` や `Ai` も独立変数名のままです。

サーバは独立変数を保存しません。計算のたびに `symbols` を送ります。無いリクエストは空の記号表です。画面の独立変数欄は最初 `x, y, z` と書かれたテキストです。区切りは改行、空白、カンマで、この3文字は欄に残ったまま名前を分けます。有効な名前だけを入れます。

```json
"symbols": {
  "theta": {"kind": "scalar"}
}
```

独立変数欄は名前の宣言だけです。式バーへは `val` の文字列として名前を打ちます。画面は `{type: "symbol"}` を作りません。

セルと `val` で使えるのは、宣言済みの名前、数値、演算子、括弧、虚数単位 `i`、および `sqrt` `exp` `log` `abs` `sin` `cos` `tan` `asin` `acos` `atan` `sinh` `cosh` `tanh` `asinh` `acosh` `atanh` `pi` `E` です。これらの名前は独立変数にできません。式バーでは同じ関数をトークンとして置き、`sqrt(det(A))` のように行列の結果へかけられます。`det` などの行列関数はセルと `val` には書けません。

ベクトルは列数が 1 の行列です。`1×n` はベクトルではありません。編集は行列と同じブロックで行います。行と列は 8 までです。

式バーの `·` は内積、`×` は外積です。優先順位は `*` と同じで、左から結合します。`a * b · c` は `(a * b) · c` です。セルに書いた `×` は乗算のままです。`dot` と `cross` は独立変数名にできません。

`grad` と `laplacian` はスカラー式、`div` と `rot` は `3×1` の列を受けます。座標は独立変数 `x`、`y`、`z` の三つがすべて宣言されているときだけ使えます。欠けているときは `COORDINATE_REQUIRED`、引数の種類が違うときは `VECTOR_CALC_TYPE` です。`grad`、`div`、`rot`、`laplacian` は独立変数名にできません。

## 結果

`value` と `values` はプレーンなセル文字列です。表示用の `latex` は別フィールドで、宣言された名前だけを `\htmlClass{var-scalar}{名前}` で包みます。名前は `\theta` のように書き換えません。虚数単位の `latex` は `i`、独立変数 `I` の `latex` は `I` です。

「追加」がワークスペースへコピーするのは、描画前の `values` です。`latex` や DOM の文字は読みません。セルの文字数は、手入力も結果から追加したグループも 64 です。結果は LaTeX で描きます。

スカラー結果と固有値の並びには「追加」を付けません。

`solve` は拡大係数行列 [A | b]（最後の列が右辺。未知数は `x1`, `x2`, …）か、方程式・式（`solve(x^2 = 2)`、「=」の無い式は「= 0」、セルに「=」を書いた n×1 の列（例: [[`x + y = 3`], [`x - y = 1`]]）を `solve(M1)` に渡すと各セルを方程式 1 本として連立で解く（「=」の無いセルは「= 0」、solve 以外・2 列以上では `EQUATION_NOT_ALLOWED`、セルに「=」が 2 個以上は `EQUATION_MULTIPLE_EQUALS`）、連立は `solve(x + y = 3, x - y = 1)`。1 つ目の引数のあとに最後に続く独立変数 1 つだけの引数は未知数の指定）を受け取り、`{type: "solutions", equations, equationsLatex, unknowns, unknownsLatex, status, solutions, free, general}` を返します。`status` は `unique`（解の組が 1 つ）・`finite`（有限個で 2 つ以上）・`infinite`（自由な未知数 `free` がある）・`none`（`solutions` は空）です。`solutions` の各要素は `{values, latex, multiplicity}`（未知数 1 つの多項式は重複度つき、実数解が先で小さい順）で、`general` は拡大係数行列のときだけ `{particular, particularLatex, basis, basisLatex}`（解なしは null）です。関数の中の `,` は引数を分け、`=` は `solve` の引数でだけ書けます（ほかの関数は `EQUATION_NOT_ALLOWED`）。エラーコード: `SOLVE_NOT_EXPRESSIBLE`（解を式で表せない）、`SOLVE_NO_VARIABLE`（独立変数が無い）、`SOLVE_BAD_UNKNOWN`（指定した未知数が方程式に出てこない）、`EQUATION_NOT_SCALAR`（2×2 以上の行列を方程式の辺に使った）、`ARGUMENT_COUNT`（行列をほかの引数と一緒に渡した）、`SOLVE_SHAPE`（拡大係数行列が 1 列）。

`dsolve(A)` / `dsolve(A, x0)`（034）は、「=」も宣言した関数も含まない正方行列 A で x′ = Ax を解きます。未知数は `x1`, …, `xn`、変数は `t`（実数）。結果は `solutions` に `fundamental`（基本行列 e^{At}、文字の 2 次元配列）と `fundamentalLatex` を足したもの。初期値が無ければ `free` は `C1…Cn`・status は `infinite`、あれば `unique`。実数の A で固有値が複素数なら cos・sin の実数の形。エラー: `NON_SQUARE_MATRIX`、`DSOLVE_SHAPE`（x0 が n×1 でない）、`ARGUMENT_COUNT`、`DSOLVE_NOT_EXPRESSIBLE`。

`dsolve(微分方程式, 初期条件…)` は微分方程式を解きます（032）。未知の関数は記号表に `{"y": {"kind": "function", "of": "x"}}` と書いて宣言します（`parse_declared_symbol_names` は `"y(x)"` の形で返し、`of` の `x` は自動で宣言されます。`of` が文字でない・空なら `INVALID_SYMBOL_TABLE`、名前の決まりは独立変数と同じ）。式では `y`（y(x)）、`y(0)`、`y′`・`y'`（1 階の微分）、`y′′`・`y''`・`y″`（2 階）、`y′(0)`（微分の点での値）と書き、宣言していない名前に `′` を付けると `PRIME_NOT_FUNCTION` です。「=」の無い式は「= 0」とみなし、2 つ目以降の `y(点) = 値`・`y′(点) = 値` は初期条件です（`dsolve(M1)` に方程式の列を渡してもよい）。結果は `solve` と同じ `solutions` で、`unknowns` は関数の名前（`["y"]`）、`values` は `x` と任意定数 `C1`, `C2`, … の式、任意定数が残れば `status` は `infinite`（`free` に名前）、初期条件で決まれば `unique`・`finite`、満たす解が無ければ `none`、`general` は null です。エラーコード: `DSOLVE_NOT_EXPRESSIBLE`（解を式で表せない）、`DSOLVE_NOT_ODE`（微分方程式が無い）、`DSOLVE_TOO_MANY`（微分方程式が 2 本以上・関数が 2 つ以上）、`DSOLVE_BAD_CONDITION`（初期条件の形が違う）、`PRIME_NOT_FUNCTION`。`dsolve` は `solve` と同じく引数に `=` と `,` を書けます。

`lsq(M)` は同じ拡大係数行列 [A | b] の最小二乗解を返し、`{type: "lsq", status}` を持ちます。`status` は `unique`（`x` と `xLatex`）か `infinite`（`particular`・`basis`・`freeCount` とそれぞれの Latex）で、`solve` と同じ意味です。どちらにも正規方程式の拡大係数行列 `normal`（[AᵀA | Aᵀb]）と `normalLatex`、残差の二乗和 `residual` と `residualLatex` が付きます。列が 2 未満なら `SOLVE_SHAPE` のエラーです。

`=`（トークン `equals`）と `,`（`comma`）の読み方（028）: `=` は式全体のいちばん外側に 1 個だけ書け、`左辺 = 右辺` を検算します。結果の種類は `{type: "check", holds: true | false | null}` で、独立変数を含まず左辺 − 右辺が 0 なら true、0 でなければ false、判定できなければ null です（行列は成分ごと、形が違えば false、1×1 は数として扱う）。エラーコード: `EQUATION_HAS_VARIABLES`（独立変数を含む。solve で解く）、`EQUATION_MULTIPLE_EQUALS`（`=` が 1 つの式に 2 個以上）、`EQUATION_NOT_ALLOWED`（関数の中や括弧の中の `=`）、`COMMA_OUTSIDE_CALL`（`,` を関数の外に書いた）、`ARGUMENT_COUNT`（関数の引数の数が合わない）、`EQUATION_NOT_COMPARABLE`（検算できない種類の結果）。`=` の片側が空なら `INVALID_EXPRESSION_SYNTAX` です。

`roots(M)` は 1×1 の行列（独立変数 1 つの多項式）= 0 のすべての解（複素数も）を、厳密な式で重複度つきで返します。形は `{type: "roots", variable, poly, polyLatex, degree, roots: [{value, latex, multiplicity}]}` で、解は相異なるものを 1 件ずつ、重複度の合計は `degree` と同じです。並びは実数解を小さい順に先に、そのあとに実数でない解です。エラーコード: `ROOTS_SHAPE`（1×1 でない）、`ROOTS_NO_VARIABLE`（独立変数を含まない）、`ROOTS_MULTIPLE_VARIABLES`（独立変数が 2 つ以上）、`ROOTS_NOT_POLYNOMIAL`（多項式でない）、`ROOTS_NOT_EXPRESSIBLE`（解を式で表せない。5 次以上など）。

`gauss(M)` は行列を行の基本変形で 1 手ずつ行簡約階段形（`rref` と同じ）まで変形し、`{type: "gauss", start, startLatex, steps, rank}` を返します。`steps` の各要素は `op`（`swap`: `i` `j`／`scale`: `i` `c`／`add`: `i` `j` `c`。行番号は 1 から、`c` は `1/2` の形の文字列）、`opLatex`、その手を施した結果 `matrix` と `matrixLatex` です。行列でなければ `MATRIX_SHAPE_ERROR` です。

## 式バー

キー入力は式バーにフォーカスがあるときだけ受けます。行列セルや他の入力欄にフォーカスがあるときは、その入力が優先されます。

計算は `=` で行います。式バーにフォーカスがなくても計算します。入力欄にフォーカスがあるときと、ヘルプを開いているときは計算しません。

`val` はボタンか `v` キーで開きます。下書きが開いているあいだの `v` は文字です。下書きが無いときの数字と、`v` 以外の英字は無視します。下書きが開いているあいだ、数字、英字、空白、`+ - * /`、括弧は下書きの末尾に足し、トークンにはしません。下書きは 64 文字までです。Enter、左右、Home、End、演算子パッドは確定を試します。構文が閉じていれば `{type: "scalar"}` のチップにし、閉じていなければ下書きへ赤枠を付けて留まります。結果ログには出しません。空の下書きはトークンを作りません。未宣言の名前は確定を妨げず、計算時に失敗します。

下書きが無いときの `+ - * /` と括弧はトークンです。`*` の直後の `*` は `**` になります。計算へ送る `scalar` の文字列は、セルと同じ規則で解釈してから括弧で包みます。`scalar` の `content` が 64 文字を超えると `TOKEN_CONTENT_TOO_LONG` です。
