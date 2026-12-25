"""関数ボタンの一覧（1 か所だけに書く）。

関数を足すときはここへ書いて、`python tools/gen_functions.py` を実行する。
ボタン（templates/index.html）・予約名（static/js/expr/symbolName.js）・
説明（static/help.html）・契約（PROJECT.md）の該当部分が書き出される。
"""
import re

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _f(name, label, tab, row, cls, title, help=None, group=None):
    d = {
        "name": name, "label": label, "tab": tab, "row": row, "cls": cls,
        "title": title, "help": title if help is None else help,
    }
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
       "連立一次方程式（拡大係数行列 [A | b] を渡す）"),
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
