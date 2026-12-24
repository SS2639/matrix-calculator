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

CASES = [
    [["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]],
    [["1", "0", "2", "0"], ["0", "1", "3", "0"]],
    [["1", "2"], ["3", "4"]],
    [["0", "0"], ["0", "0"]],
    [["1"], ["2"], ["3"]],
]


@pytest.mark.parametrize("cells", CASES)
def test_null_space(cells):
    A = mat(cells)
    m, n = A.shape
    r = calc("null", cells)
    k = n - A.rank()
    assert r["type"] == "basis" and r["kind"] == "null" and r["dim"] == k
    assert len(r["vectors"]) == k and len(r["vectorsLatex"]) == k
    vs = [to_matrix(v) for v in r["vectors"]]
    for v in vs:
        assert v.shape == (n, 1)
        assert simplify(A * v) == zeros(m, 1)
    if k:
        assert Matrix.hstack(*vs).rank() == k


@pytest.mark.parametrize("cells", CASES)
def test_column_space(cells):
    A = mat(cells)
    m, n = A.shape
    r = calc("col", cells)
    k = A.rank()
    assert r["type"] == "basis" and r["kind"] == "col" and r["dim"] == k
    vs = [to_matrix(v) for v in r["vectors"]]
    assert len(vs) == k
    for v in vs:
        assert v.shape == (m, 1)
        assert Matrix.hstack(A, v).rank() == k
    if k:
        assert Matrix.hstack(*vs).rank() == k


def test_col_uses_pivot_columns():
    cells = [["1", "2", "3"], ["2", "4", "7"]]
    r = calc("col", cells)
    A = mat(cells)
    assert [to_matrix(v) for v in r["vectors"]] == [A[:, 0], A[:, 2]]


def test_zero_dim_null():
    r = calc("null", [["1", "2"], ["3", "4"]])
    assert r["dim"] == 0 and r["vectors"] == [] and r["vectorsLatex"] == []


def test_previous_features_still_work():
    assert calc("rank", [["1", "2"], ["2", "4"]])["value"] == "1"
    assert calc("solve", [["1", "1", "1"], ["1", "1", "2"]])["status"] == "none"
