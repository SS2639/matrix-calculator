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



def split(cells):
    m = mat(cells)
    return m[:, :-1], m[:, -1]


def test_unique():
    cells = [["1", "1", "3"], ["1", "-1", "1"]]
    r = calc("solve", cells)
    assert r["type"] == "solutions" and r["status"] == "unique"  # 029 で結果を solutions にそろえた
    A, b = split(cells)
    x = to_matrix([[v] for v in r["solutions"][0]["values"]])
    assert simplify(A * x - b) == zeros(2, 1)


def test_none():
    r = calc("solve", [["1", "1", "1"], ["1", "1", "2"]])
    assert r["type"] == "solutions" and r["status"] == "none" and r["solutions"] == []


def test_infinite():
    cells = [["1", "2", "3"], ["2", "4", "6"]]
    r = calc("solve", cells)
    assert r["status"] == "infinite" and len(r["free"]) == 1 and len(r["general"]["basis"]) == 1


def test_ui_wiring():
    ui_wired("solve")
    display_handles("solutions")
