import pytest
from sympy import E, I, Symbol, sqrt, sympify

from expr_calc import MatrixCalculator


def fn_tokens(fn, inner):
    return [{"type": "operation-func", "content": fn}, {"type": "paren", "content": "("},
            *inner, {"type": "paren", "content": ")"}]


M1 = [{"type": "matrix", "content": "M1", "matrixId": "1"}]
VTV = [{"type": "operation-func", "content": "t"}, {"type": "paren", "content": "("}, *M1,
       {"type": "paren", "content": ")"}, {"type": "binary-op", "content": "*"}, *M1]


def run(tokens, cells, symbols=()):
    return MatrixCalculator(tokens, {"1": {"values": cells}}, symbols).evaluate()


def scalar_of(r, symbols=()):
    assert r["type"] == "scalar", r
    loc = {s: Symbol(s) for s in symbols}
    loc["i"] = I
    return sympify(r["value"], locals=loc)


# ---- 010-scalar1x1: 1×1 行列にスカラー関数をかけたら数として計算する

def test_sqrt_of_1x1():
    assert scalar_of(run(fn_tokens("sqrt", M1), [["4"]])) == 2


def test_abs_of_1x1_is_scalar():
    assert scalar_of(run(fn_tokens("abs", M1), [["-3"]])) == 3


def test_vector_length_via_sqrt():
    assert scalar_of(run(fn_tokens("sqrt", VTV), [["3"], ["4"]])) == 5


def test_log_of_1x1():
    assert scalar_of(run(fn_tokens("log", M1), [["1"]])) == 0


@pytest.mark.keep
def test_exp_of_2x2_unchanged():
    r = run(fn_tokens("exp", M1), [["4", "0"], ["0", "9"]])
    assert r["type"] == "matrix"
    assert r["values"] == [["exp(4)", "0"], ["0", "exp(9)"]]
