from pathlib import Path

from sympy import I, Matrix, Symbol, eye, simplify, sympify, zeros

from expr_calc import MatrixCalculator, _RESERVED_SYMBOL_NAMES


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


def calc(fn, cells, symbols=()):
    """式バーで「fn( M1 )」を計算したときと同じ入力で評価する。"""
    tokens = [
        {"type": "analysis-func", "content": f"{fn}("},
        {"type": "matrix", "content": "M1", "matrixId": "1"},
        {"type": "paren", "content": ")"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, symbols).evaluate()


def to_matrix(values, symbols=()):
    loc = {name: Symbol(name) for name in symbols}
    loc["i"] = I
    return Matrix([[sympify(c, locals=loc) for c in row] for row in values])


def mat(cells, symbols=()):
    return to_matrix(cells, symbols)


def ui_wired(fn):
    r = _root()
    html = (r / "templates" / "index.html").read_text(encoding="utf-8")
    js = (r / "static" / "js" / "expr" / "symbolName.js").read_text(encoding="utf-8")
    help_html = (r / "static" / "help.html").read_text(encoding="utf-8")
    contract = (r / "PROJECT.md").read_text(encoding="utf-8")
    assert f'data-op="{fn}"' in html, f"templates/index.html に {fn} のボタンがありません"
    assert f'"{fn}"' in js, f"symbolName.js の予約名に {fn} がありません"
    assert f"<code>{fn}</code>" in help_html, f"help.html に {fn} の説明がありません"
    assert f"`{fn}`" in contract, f"PROJECT.md の予約名一覧に {fn} がありません"
    assert fn in _RESERVED_SYMBOL_NAMES, f"_RESERVED_SYMBOL_NAMES に {fn} がありません"


def display_handles(result_type):
    js = (_root() / "static" / "js" / "calc" / "displayResult.js").read_text(encoding="utf-8")
    assert f'case "{result_type}"' in js, f"displayResult.js に {result_type} の表示がありません"



import pytest


def split(cells):
    m = mat(cells)
    return m[:, :-1], m[:, -1]


@pytest.mark.parametrize("cells", [
    [["2", "1", "-1", "8"], ["-3", "-1", "2", "-11"], ["-2", "1", "2", "-3"]],
    [["1/2", "1", "1"], ["1", "1/3", "2"]],
    [["3", "6"]],
])
def test_unique_solutions_satisfy(cells):
    r = calc("solve", cells)
    assert r["status"] == "unique"
    A, b = split(cells)
    x = to_matrix(r["x"])
    assert x.shape == (A.shape[1], 1)
    assert simplify(A * x - b) == zeros(A.shape[0], 1)
    assert isinstance(r["xLatex"], str) and r["xLatex"]


@pytest.mark.parametrize("cells,k", [
    ([["1", "2", "3"], ["2", "4", "6"]], 1),
    ([["1", "1", "1", "1"]], 2),
    ([["1", "0", "1", "2"], ["0", "1", "1", "3"]], 1),
    ([["0", "0", "0"], ["0", "0", "0"]], 2),
])
def test_infinite_structure(cells, k):
    r = calc("solve", cells)
    assert r["status"] == "infinite" and r["freeCount"] == k
    A, b = split(cells)
    x0 = to_matrix(r["particular"])
    assert simplify(A * x0 - b) == zeros(A.shape[0], 1)
    assert len(r["basis"]) == k and len(r["basisLatex"]) == k
    vs = [to_matrix(v) for v in r["basis"]]
    for v in vs:
        assert v.shape == (A.shape[1], 1)
        assert simplify(A * v) == zeros(A.shape[0], 1)
    assert Matrix.hstack(*vs).rank() == k
    assert isinstance(r["particularLatex"], str)


@pytest.mark.parametrize("cells", [
    [["1", "1", "1"], ["1", "1", "2"]],
    [["0", "0", "1"]],
    [["1", "2"], ["1", "3"]],
])
def test_no_solution(cells):
    assert calc("solve", cells) == {"type": "solve", "status": "none"}


def test_shape_error():
    r = calc("solve", [["1"], ["2"]])
    assert r["type"] == "error" and r["code"] == "SOLVE_SHAPE"
    assert r["message"] == "拡大係数行列（2列以上）を入力してください"


def test_rank_still_works():
    assert calc("rank", [["1", "2"], ["3", "4"]])["value"] == "2"
