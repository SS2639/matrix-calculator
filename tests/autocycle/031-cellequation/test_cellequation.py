# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
import importlib.util
from pathlib import Path

import pytest
from sympy import I, Symbol, simplify, sympify

from expr_calc import MatrixCalculator


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


SYMS = ("x", "y", "z")
LOC = {n: Symbol(n) for n in SYMS}
LOC["i"] = I

LP = {"type": "paren", "content": "("}
RP = {"type": "paren", "content": ")"}
CM = {"type": "comma", "content": ","}


def X(name):
    return {"type": "symbol", "content": name, "name": name}


def MT(name="M1", mid="1"):
    return {"type": "matrix", "content": name, "matrixId": mid}


def FN(name, *args, kind="analysis-func"):
    """name(引数, 引数, …)。各引数はトークンのリスト。"""
    out = [{"type": kind, "content": name}, LP]
    for k, a in enumerate(args):
        if k:
            out.append(CM)
        out.extend(a)
    out.append(RP)
    return out


def ev(tokens, cells, symbols=SYMS):
    return MatrixCalculator(tokens, {"1": {"values": cells}}, symbols).evaluate()


def solve_cells(cells, *more):
    return ev(FN("solve", [MT()], *more), cells)


def val(s):
    return simplify(sympify(s, locals=LOC))


def sols(r, status):
    assert r.get("type") == "solutions", r
    for key in ("equations", "equationsLatex", "unknowns", "unknownsLatex", "status", "solutions", "free", "general"):
        assert key in r, (key, r)
    assert r["status"] == status, r
    for s in r["solutions"]:
        assert len(s["values"]) == len(r["unknowns"]) == len(s["latex"]), r
    return r


def values(r):
    return [[val(v) for v in s["values"]] for s in r["solutions"]]


def same(a, b):
    return simplify(val(a) - val(b)) == 0 if isinstance(a, str) else simplify(a - b) == 0


def error_at(r, code, row=None, col=None):
    assert r.get("type") == "error", r
    assert r.get("code") == code, r
    if row is not None:
        assert str(r.get("matrixId")) == "1", r
        assert int(r.get("row")) == row and int(r.get("col")) == col, r


# ---- 方程式の列を解く

def test_linear_system_unique():
    r = sols(solve_cells([["x + y = 3"], ["x - y = 1"]]), "unique")
    assert r["unknowns"] == ["x", "y"]
    assert values(r) == [[2, 1]]
    assert r["general"] is None
    assert r["free"] == []


def test_equations_are_the_cells():
    r = sols(solve_cells([["x + y = 3"], ["x - y = 1"]]), "unique")
    assert len(r["equations"]) == 2 and len(r["equationsLatex"]) == 2
    for text in r["equations"] + r["equationsLatex"]:
        assert text.count("=") == 1, r
    lhs, rhs = r["equations"][0].split("=")
    assert same(val(lhs) - val(rhs), val("x + y - 3")), r


def test_one_by_one_quadratic():
    r = sols(solve_cells([["x**2 = 2"]]), "finite")
    assert r["unknowns"] == ["x"]
    got = values(r)
    assert len(got) == 2
    assert same(got[0][0], -sympify("sqrt(2)")) and same(got[1][0], sympify("sqrt(2)")), r


def test_infinite_has_free_and_no_general():
    r = sols(solve_cells([["x + y = 3"], ["2*x + 2*y = 6"]]), "infinite")
    assert r["free"] == ["y"]
    assert r["general"] is None
    (row,) = values(r)
    assert same(row[0] + row[1], sympify(3)), r


def test_no_solution():
    r = sols(solve_cells([["x + y = 3"], ["x + y = 4"]]), "none")
    assert r["solutions"] == []


def test_cell_without_equals_is_zero():
    # 2 行目は「x - y = 0」とみなす（ユーザーの決定）
    r = sols(solve_cells([["x + y = 4"], ["x - y"]]), "unique")
    assert values(r) == [[2, 2]]


def test_fullwidth_equals():
    r = sols(solve_cells([["x + y ＝ 3"], ["x - y = 1"]]), "unique")
    assert values(r) == [[2, 1]]


def test_unknown_specified():
    # solve(M1, x): 残った y はパラメータとして値に残る（ユーザーの決定）
    r = sols(solve_cells([["x + y = 3"]], [X("x")]), "unique")
    assert r["unknowns"] == ["x"]
    assert same(values(r)[0][0], val("3 - y")), r


# ---- 方程式の列を使えない場所

def test_det_of_equation_cell_error():
    r = ev(FN("det", [MT()], kind="operation-func"), [["x = 1", "0"], ["0", "1"]])
    error_at(r, "EQUATION_NOT_ALLOWED", 1, 1)


def test_bare_matrix_with_equation_error():
    r = ev([MT()], [["x + y = 3"], ["x - y = 1"]])
    error_at(r, "EQUATION_NOT_ALLOWED", 1, 1)


def test_two_columns_with_equation_error():
    r = solve_cells([["x = 1", "2"], ["y", "3"]])
    error_at(r, "EQUATION_NOT_ALLOWED", 1, 1)


def test_two_equals_in_cell_error():
    r = solve_cells([["x = 1 = 1"]])
    error_at(r, "EQUATION_MULTIPLE_EQUALS", 1, 1)


def test_help_mentions_cell_equations():
    spec = importlib.util.spec_from_file_location("_reg_031", _root() / "function_registry.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    entry = [f for f in mod.FUNCTIONS if f["name"] == "solve"][0]
    text = " ".join(str(v) for v in entry.values())
    assert "セル" in text, entry
    help_html = (_root() / "static" / "help.html").read_text(encoding="utf-8")
    assert "セル" in help_html and "x + y = 3" in help_html


# ---- 変えないもの

@pytest.mark.keep
def test_one_column_without_equals_still_shape_error():
    r = solve_cells([["x**2 - 1"]])
    error_at(r, "SOLVE_SHAPE")
    r = solve_cells([["1"], ["2"]])
    error_at(r, "SOLVE_SHAPE")


@pytest.mark.keep
def test_augmented_matrix_unchanged():
    r = sols(solve_cells([["1", "1", "3"], ["1", "-1", "1"]]), "unique")
    assert r["unknowns"] == ["x1", "x2"]
    assert values(r) == [[2, 1]]
    assert r["general"] is not None


@pytest.mark.keep
def test_augmented_with_unknown_still_argument_count():
    r = solve_cells([["1", "1", "3"], ["1", "-1", "1"]], [X("x")])
    error_at(r, "ARGUMENT_COUNT")


@pytest.mark.keep
def test_bad_cell_still_invalid():
    r = ev([MT()], [["1 +"]])
    error_at(r, "INVALID_MATRIX_CELL", 1, 1)
