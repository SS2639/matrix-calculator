# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
import importlib.util
from pathlib import Path

import pytest
from sympy import I, Symbol, cos, exp, diff, simplify, sqrt, sympify

from expr_calc import CalcInputError, MatrixCalculator, _RESERVED_SYMBOL_NAMES, parse_declared_symbol_names


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


x = Symbol("x")
LOC = {n: Symbol(n) for n in ("x", "y", "z", "C1", "C2", "C3")}
LOC["i"] = I
NAMES = ("x", "y(x)")

LP = {"type": "paren", "content": "("}
RP = {"type": "paren", "content": ")"}
CM = {"type": "comma", "content": ","}
EQ = {"type": "equals", "content": "="}


def S(v):
    return {"type": "scalar", "content": v}


def arg(text):
    """「左辺 = 右辺」か式 1 つを、式バーと同じトークン（値・=・値）にする。"""
    if "=" in text:
        lhs, rhs = text.split("=")
        return [S(lhs.strip()), EQ, S(rhs.strip())]
    return [S(text)]


def FN(name, *args):
    out = [{"type": "analysis-func", "content": name}, LP]
    for k, a in enumerate(args):
        if k:
            out.append(CM)
        out.extend(a)
    out.append(RP)
    return out


def dsolve(*texts, names=NAMES):
    return MatrixCalculator(FN("dsolve", *[arg(t) for t in texts]), {}, names).evaluate()


def val(s):
    return simplify(sympify(s, locals=LOC))


def sols(r, status):
    assert r.get("type") == "solutions", r
    for key in ("equations", "equationsLatex", "unknowns", "unknownsLatex", "status", "solutions", "free", "general"):
        assert key in r, (key, r)
    assert r["status"] == status, r
    assert r["unknowns"] == ["y"], r
    assert r["general"] is None, r
    for s in r["solutions"]:
        assert len(s["values"]) == 1 == len(s["latex"]), r
    return r


def ys(r):
    return [val(s["values"][0]) for s in r["solutions"]]


def satisfies(r, ode):
    """各解 y を ode(y) に入れて 0 になるか。"""
    for y in ys(r):
        assert simplify(ode(y)) == 0, (y, r)


def error(r, code):
    assert r.get("type") == "error", r
    assert r.get("code") == code, r


# ---- 宣言

def test_declare_function():
    table = {"x": {"kind": "scalar"}, "y": {"kind": "function", "of": "x"}}
    assert parse_declared_symbol_names(table, max_count=10, max_name_chars=10) == ("x", "y(x)")


def test_declare_function_only():
    table = {"y": {"kind": "function", "of": "x"}}
    assert parse_declared_symbol_names(table, max_count=10, max_name_chars=10) == ("y(x)",)


# ---- 解く

def test_general_solution_second_order():
    r = sols(dsolve("y′′ + y = 0"), "infinite")
    assert r["free"] == ["C1", "C2"]
    assert len(r["solutions"]) == 1
    satisfies(r, lambda y: diff(y, x, 2) + y)
    assert ys(r)[0].free_symbols == {x, LOC["C1"], LOC["C2"]}


def test_initial_conditions_unique():
    r = sols(dsolve("y′′ + y = 0", "y(0) = 1", "y′(0) = 0"), "unique")
    assert r["free"] == []
    assert simplify(ys(r)[0] - cos(x)) == 0
    assert len(r["equations"]) == 3 and len(r["equationsLatex"]) == 3


def test_ascii_and_double_prime_are_same():
    for text in ("y'' + y = 0", "y″ + y = 0"):
        r = sols(dsolve(text, "y(0) = 1", "y'(0) = 0"), "unique")
        assert simplify(ys(r)[0] - cos(x)) == 0, text


def test_first_order_with_condition():
    r = sols(dsolve("y′ = y", "y(0) = 2"), "unique")
    assert simplify(ys(r)[0] - 2 * exp(x)) == 0


def test_expression_means_equal_zero():
    r = sols(dsolve("y′ - y"), "infinite")
    assert r["free"] == ["C1"]
    satisfies(r, lambda y: diff(y, x) - y)


def test_two_branches():
    r = sols(dsolve("y′ = x/y"), "infinite")
    assert r["free"] == ["C1"]
    assert len(r["solutions"]) == 2
    satisfies(r, lambda y: diff(y, x) - x / y)


def test_two_branches_with_condition():
    r = sols(dsolve("y′ = x/y", "y(0) = 1"), "unique")
    assert simplify(ys(r)[0] - sqrt(x ** 2 + 1)) == 0


def test_no_solution_for_conditions():
    r = sols(dsolve("y′′ + y = 0", "y(0) = 0", "y(pi) = 1"), "none")
    assert r["solutions"] == []


def test_equation_column():
    tokens = FN("dsolve", [{"type": "matrix", "content": "M1", "matrixId": "1"}])
    cells = [["y'' + y = 0"], ["y(0) = 1"], ["y'(0) = 0"]]
    r = sols(MatrixCalculator(tokens, {"1": {"values": cells}}, NAMES).evaluate(), "unique")
    assert simplify(ys(r)[0] - cos(x)) == 0


# ---- エラー

def test_not_expressible():
    error(dsolve("y′ = sin(y)*x**3 + exp(y)"), "DSOLVE_NOT_EXPRESSIBLE")


def test_not_ode():
    error(dsolve("y = 1"), "DSOLVE_NOT_ODE")


def test_prime_on_scalar():
    error(dsolve("x′ = 1"), "PRIME_NOT_FUNCTION")


def test_two_odes():
    error(dsolve("y′ = 1", "z′ = 1", names=("x", "y(x)", "z(x)")), "DSOLVE_TOO_MANY")


# ---- 作法

def test_dsolve_wired():
    assert "dsolve" in _RESERVED_SYMBOL_NAMES
    spec = importlib.util.spec_from_file_location("_reg_032", _root() / "function_registry.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    found = [f for f in mod.FUNCTIONS if f["name"] == "dsolve"]
    assert found and found[0]["tab"] == "equation" and found[0]["cls"] == "analysis-func", found
    assert "<code>dsolve</code>" in (_root() / "static" / "help.html").read_text(encoding="utf-8")
    assert "`dsolve`" in (_root() / "PROJECT.md").read_text(encoding="utf-8")


# ---- 変えないもの

@pytest.mark.keep
def test_scalar_table_unchanged():
    table = {"x": {"kind": "scalar"}, "y": {"kind": "scalar"}}
    assert parse_declared_symbol_names(table, max_count=10, max_name_chars=10) == ("x", "y")


@pytest.mark.keep
def test_other_kind_still_unsupported():
    with pytest.raises(CalcInputError) as e:
        parse_declared_symbol_names({"v": {"kind": "vector"}}, max_count=10, max_name_chars=10)
    assert e.value.code == "SYMBOL_KIND_UNSUPPORTED"


@pytest.mark.keep
def test_solve_unchanged():
    r = MatrixCalculator(FN("solve", arg("x**2 = 4")), {}, ("x", "y")).evaluate()
    assert r.get("type") == "solutions" and r["status"] == "finite", r
    assert [val(s["values"][0]) for s in r["solutions"]] == [-2, 2]
