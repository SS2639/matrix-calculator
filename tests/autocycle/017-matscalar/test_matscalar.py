# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない）
import pytest
from sympy import Symbol, simplify, sympify

from expr_calc import MatrixCalculator

M = {"type": "matrix", "content": "M1", "matrixId": "1"}
N = {"type": "matrix", "content": "M2", "matrixId": "2"}


def op(o):
    return {"type": "binary-op", "content": o}


def num(v):
    return {"type": "scalar", "content": v}


def sym(name):
    return {"type": "symbol", "content": name}


def calc(tokens, m1, m2=None, symbols=()):
    mats = {"1": {"values": m1}}
    if m2 is not None:
        mats["2"] = {"values": m2}
    return MatrixCalculator(tokens, mats, symbols).evaluate()


def scalar(r, locals_=None):
    assert r.get("type") == "scalar", r
    return sympify(r["value"], locals=locals_ or {})


# ---- 017-matscalar: 1×1 行列と数の足し算・引き算

def test_1x1_plus_number():
    assert scalar(calc([M, op("+"), num("1")], [["4"]])) == 5


def test_number_minus_1x1():
    assert scalar(calc([num("1"), op("-"), M], [["4"]])) == -3


def test_2x2_plus_number_error():
    r = calc([M, op("+"), num("1")], [["1", "2"], ["3", "4"]])
    assert r["type"] == "error" and r["code"] == "MATRIX_SCALAR_ADD"
    assert r["message"].startswith("行列と数の足し算・引き算はできません") and "2×2" in r["message"]


@pytest.mark.keep
def test_matrix_times_number_unchanged():
    r = calc([M, op("*"), num("2")], [["1", "2"], ["3", "4"]])
    assert r["type"] == "matrix" and r["values"] == [["2", "4"], ["6", "8"]]
