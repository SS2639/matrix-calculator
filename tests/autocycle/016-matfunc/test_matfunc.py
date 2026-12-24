# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない）
import pytest
from sympy import E, Matrix, simplify, sympify

from expr_calc import MatrixCalculator


def unary(fn, cells, typ="operation-func", symbols=()):
    """式バーで「fn( M1 )」を計算したときと同じ入力で評価する。"""
    tokens = [
        {"type": typ, "content": fn},
        {"type": "paren", "content": "("},
        {"type": "matrix", "content": "M1", "matrixId": "1"},
        {"type": "paren", "content": ")"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, symbols).evaluate()


def as_matrix(r):
    assert r.get("type") == "matrix", r
    return Matrix([[sympify(v) for v in row] for row in r["values"]])


def same(r, expected):
    diff = (as_matrix(r) - Matrix(expected)).applyfunc(simplify)
    assert diff == Matrix.zeros(*diff.shape), (r["values"], expected)


# ---- 016-matfunc: 正方行列にスカラー関数をかけたら行列の関数として計算する

def test_sqrt_symmetric():
    same(unary("sqrt", [["5", "4"], ["4", "5"]]), [[2, 1], [1, 2]])


def test_cos_of_zero_is_identity():
    same(unary("cos", [["0", "0"], ["0", "0"]]), [[1, 0], [0, 1]])


def test_log_diag():
    same(unary("log", [["E", "0"], ["0", "E**2"]]), [[1, 0], [0, 2]])


def test_log_undefined():
    r = unary("log", [["0", "0"], ["0", "1"]])
    assert r["type"] == "error" and r["code"] == "MATRIX_FUNCTION_UNDEFINED"
    assert r["message"].startswith("この行列には log を計算できません")


def test_vector_is_non_square():
    r = unary("sqrt", [["4"], ["9"], ["1"]])
    assert r["type"] == "error" and r["code"] == "NON_SQUARE_MATRIX"
    assert "3×1" in r["message"]


@pytest.mark.keep
def test_1x1_still_scalar():
    r = unary("sqrt", [["9"]])
    assert r["type"] == "scalar" and sympify(r["value"]) == 3
