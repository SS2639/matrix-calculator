"""関数ボタンの一覧（1 か所だけに書く）。

関数を足すときはここへ書いて、`python tools/gen_functions.py` を実行する。
ボタン（templates/index.html）・予約名（static/js/expr/symbolName.js）・
説明（static/help.html）・契約（PROJECT.md）の該当部分が書き出される。
"""
import re

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


# 名前 -> (式バーでの使い方の例, 何が返るか)。説明カードに出る
_EXAMPLES = {
    "sqrt": ("sqrt(M1)", "数または行列（正方行列は行列の平方根）"),
    "exp": ("exp(M1)", "数または行列（正方行列は行列指数）"),
    "log": ("log(M1)", "数または行列（自然対数）"),
    "abs": ("abs(M1)", "数または行列（成分ごとの絶対値）"),
    "sin": ("sin(M1)", "数または行列"),
    "cos": ("cos(M1)", "数または行列"),
    "tan": ("tan(M1)", "数または行列"),
    "asin": ("asin(M1)", "数または行列"),
    "acos": ("acos(M1)", "数または行列"),
    "atan": ("atan(M1)", "数または行列"),
    "sinh": ("sinh(M1)", "数または行列"),
    "cosh": ("cosh(M1)", "数または行列"),
    "tanh": ("tanh(M1)", "数または行列"),
    "asinh": ("asinh(M1)", "数または行列"),
    "acosh": ("acosh(M1)", "数または行列"),
    "atanh": ("atanh(M1)", "数または行列"),
    "det": ("det(M1)", "数（正方行列の行列式）"),
    "tr": ("tr(M1)", "数（対角成分の和）"),
    "norm": ("norm(M1)", "数（大きさ）"),
    "t": ("T(M1)", "行列（転置した行列）"),
    "H": ("H(M1)", "行列（共役転置した行列）"),
    "inv": ("inv(M1)", "行列（逆行列）"),
    "LU": ("LU(M1)", "行列の組（L と U）"),
    "QR": ("QR(M1)", "行列の組（Q と R）"),
    "SVD": ("SVD(M1)", "行列の組（U・Σ・V）"),
    "jord": ("jord(M1)", "行列の組（P と J）"),
    "diag": ("diag(M1)", "行列の組（P と D）"),
    "eig": ("eig(M1)", "固有値と固有ベクトルの一覧"),
    "charpoly": ("charpoly(M1)", "式（特性多項式。固有値を求める元）"),
    "rref": ("rref(M1)", "行列（行簡約階段形）"),
    "rank": ("rank(M1)", "数（階数）"),
    "null": ("null(M1)", "ベクトルの組（零空間の基底）"),
    "col": ("col(M1)", "ベクトルの組（列空間の基底）"),
    "solve": ("solve(x^2 = 2)", "解の組（一意・有限個・無数・解なし。重複度つき）"),
    "lsq": ("lsq(M1)", "最小二乗解（正規方程式と残差の二乗和つき）"),
    "gauss": ("gauss(M1)", "行の基本変形の手順（掃き出し法の途中経過と階数）"),
    "roots": ("roots(M1)", "式（多項式 = 0 のすべての解。重複度つき）"),
    "dsolve": ("dsolve(y′′ + y = 0)", "解の組（任意定数 C1, C2 つきの一般解。初期条件で特殊解）"),
    "·": ("v · w", "数（内積）"),
    "×": ("v × w", "ベクトル（外積）"),
    "grad": ("grad(x*y*z)", "ベクトル（勾配、長さ 3 の列）"),
    "div": ("div(F)", "数または式（発散）"),
    "rot": ("rot(F)", "ベクトル（回転、長さ 3 の列）"),
    "laplacian": ("laplacian(x^2+y^2)", "数または式（ラプラシアン）"),
}


def _f(name, label, tab, row, cls, title, help=None, group=None):
    d = {
        "name": name, "label": label, "tab": tab, "row": row, "cls": cls,
        "title": title, "help": title if help is None else help,
    }
    if name in _EXAMPLES:
        d["example"], d["returns"] = _EXAMPLES[name]
    if group is not None:
        d["group"] = group  # 小見出し付きのまとまり（無ければ行だけで並べる）
    return d


_NORM_HELP = "ノルム（各要素の二乗和の平方根）。行列操作とベクトル演算の両方にある"

# 関数ボタン 1 つにつき 1 件（画面の並び順）。「四則演算」タブは手で書く。
FUNCTIONS = [
    # 初等関数
    _f("sqrt", "sqrt", "elementary", 0, "operation-func", "平方根"),
    _f("exp", "exp", "elementary", 0, "operation-func", "指数関数"),
    _f("log", "log", "elementary", 0, "operation-func", "自然対数"),
    _f("abs", "abs", "elementary", 0, "operation-func", "絶対値"),
    _f("sin", "sin", "elementary", 1, "operation-func", "正弦"),
    _f("cos", "cos", "elementary", 1, "operation-func", "余弦"),
    _f("tan", "tan", "elementary", 1, "operation-func", "正接"),
    _f("asin", "asin", "elementary", 2, "operation-func", "逆正弦"),
    _f("acos", "acos", "elementary", 2, "operation-func", "逆余弦"),
    _f("atan", "atan", "elementary", 2, "operation-func", "逆正接"),
    # 双曲線関数
    _f("sinh", "sinh", "hyperbolic", 0, "operation-func", "双曲線正弦"),
    _f("cosh", "cosh", "hyperbolic", 0, "operation-func", "双曲線余弦"),
    _f("tanh", "tanh", "hyperbolic", 0, "operation-func", "双曲線正接"),
    _f("asinh", "asinh", "hyperbolic", 1, "operation-func", "逆双曲線正弦"),
    _f("acosh", "acosh", "hyperbolic", 1, "operation-func", "逆双曲線余弦"),
    _f("atanh", "atanh", "hyperbolic", 1, "operation-func", "逆双曲線正接"),
    # 行列操作
    _f("det", "det", "matrix", 0, "operation-func", "行列式", "行列式", "基本"),
    _f("tr", "tr", "matrix", 0, "analysis-func", "トレース（対角成分の和）", group="基本"),
    _f("norm", "norm", "matrix", 0, "operation-func", "ノルム（大きさ）", _NORM_HELP, "基本"),
    _f("t", "T", "matrix", 0, "operation-func", "転置", group="基本"),
    _f("H", "H", "matrix", 0, "operation-func", "共役転置", "エルミート転置（共役転置）", "基本"),
    _f("inv", "inv", "matrix", 0, "operation-func", "逆行列", group="基本"),
    _f("LU", "LU", "matrix", 1, "analysis-func", "LU 分解", "LU分解（上三角行列と下三角行列）", "分解"),
    _f("QR", "QR", "matrix", 1, "analysis-func", "QR 分解", "QR分解", "分解"),
    _f("SVD", "SVD", "matrix", 1, "analysis-func", "特異値分解", group="分解"),
    _f("jord", "jord", "matrix", 1, "analysis-func", "ジョルダン標準形", "ジョルダン分解", "分解"),
    _f("diag", "diag", "matrix", 1, "analysis-func", "対角化（P と D）", group="分解"),
    _f("eig", "eig", "matrix", 2, "analysis-func", "固有値と固有ベクトル", "固有値・固有ベクトル", "固有値"),
    _f("charpoly", "charpoly", "matrix", 2, "analysis-func", "特性多項式",
       "特性多項式 det(λI − A)", "固有値"),
    _f("rref", "rref", "matrix", 3, "analysis-func", "行簡約階段形", "行基本変形の簡約形", "階数・空間"),
    _f("rank", "rank", "matrix", 3, "analysis-func", "階数", group="階数・空間"),
    _f("null", "null", "matrix", 3, "analysis-func", "零空間の基底", group="階数・空間"),
    _f("col", "col", "matrix", 3, "analysis-func", "列空間の基底", group="階数・空間"),
    _f("solve", "solve", "equation", 0, "analysis-func",
       "連立一次方程式（拡大係数行列 [A | b] を渡す）。式・連立・高次の方程式も解ける"
       "（solve(x^2 = 2) のように「=」で書く）。セルに x + y = 3 のように方程式を書いた列ベクトルも解ける"),
    _f("lsq", "lsq", "equation", 0, "analysis-func",
       "最小二乗解（拡大係数行列 [A | b] を渡す。解が無くても誤差の二乗和が最小の x を返す）"),
    _f("gauss", "gauss", "equation", 0, "analysis-func",
       "掃き出し法（行の基本変形を 1 手ずつ見せる。連立方程式なら拡大係数行列 [A | b] を渡す）"),
    _f("roots", "roots", "equation", 0, "analysis-func",
       "多項式 = 0 の解をすべて求める（1×1 の行列に多項式を入れる。重複度・複素数の解つき）"),
    _f("dsolve", "dsolve", "equation", 0, "analysis-func",
       "微分方程式を解く（y(x) を独立変数の欄で宣言し、y′ で微分を書く。"
       "初期条件は y(0) = 1 のように続ける。正方行列 A を渡すと x′ = Ax（初期値は dsolve(A, x0)））"),
    # ベクトル演算
    _f("·", "·", "vector", 0, "binary-op", "内積",
       "内積。同じ長さの列ベクトル。優先順位は <code>*</code> と同じで、左から結合する"),
    _f("×", "×", "vector", 0, "binary-op", "外積",
       "外積。長さ 3 の列ベクトル。式バーでは外積、セルに書くと乗算"),
    _f("norm", "norm", "vector", 0, "operation-func", "ノルム（大きさ）", _NORM_HELP),
    _f("grad", "grad", "vector", 1, "operation-func", "勾配",
       "勾配。スカラー式から長さ 3 の列になる。座標は独立変数 "
       "<code>x</code> <code>y</code> <code>z</code>"),
    _f("div", "div", "vector", 1, "operation-func", "発散",
       "発散。長さ 3 の列ベクトルからスカラーになる"),
    _f("rot", "rot", "vector", 1, "operation-func", "回転",
       "回転。長さ 3 の列ベクトルから長さ 3 の列になる"),
    _f("laplacian", "laplacian", "vector", 1, "operation-func", "ラプラシアン",
       "ラプラシアン。スカラー式からスカラーになる"),
]

# ボタンは無いが予約する名前（定数・演算子の名前・parse_expr が書き換える呼び出し）
EXTRA_RESERVED = frozenset({
    "Matrix", "pi", "E", "i", "dot", "cross", "Integer", "Float", "Rational",
})


def _is_name(name):
    return bool(_NAME_RE.match(name))


def reserved_names():
    """予約名の集合（ボタンの名前のうち名前として使える文字のもの ∪ EXTRA_RESERVED）。"""
    return {f["name"] for f in FUNCTIONS if _is_name(f["name"])} | set(EXTRA_RESERVED)


def reserved_list():
    """予約名を決まった順に並べたリスト（Matrix、関数の並び順、残りの名前順）。"""
    names = reserved_names()
    out = []
    for n in ["Matrix"] + [f["name"] for f in FUNCTIONS]:
        if n in names and n not in out:
            out.append(n)
    out += sorted(names - set(out))
    return out
