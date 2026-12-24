import pytest

from expr_calc import MatrixCalculator

NS = "この演算は正方行列でのみ実行できます"
SH = "行列サイズが一致しないため計算できません"
ADD_RULE = "足し算・引き算は同じ形の行列どうしでのみできます"
MUL_RULE = "掛け算は左の行列の列数と右の行列の行数が等しいときだけできます"
M1 = [{"type": "matrix", "content": "M1", "matrixId": "1"}]


def fn_tokens(fn, inner, typ="analysis-func"):
    return [{"type": typ, "content": fn}, {"type": "paren", "content": "("},
            *inner, {"type": "paren", "content": ")"}]


def unary(fn, cells, typ="analysis-func"):
    return MatrixCalculator(fn_tokens(fn, M1, typ), {"1": {"values": cells}}, ()).evaluate()


def binary(op, left, right):
    tokens = [{"type": "matrix", "content": "A", "matrixId": "1"},
              {"type": "binary-op", "content": op},
              {"type": "matrix", "content": "B", "matrixId": "2"}]
    return MatrixCalculator(tokens, {"1": {"values": left}, "2": {"values": right}}, ()).evaluate()


def m(r, c):
    return [[str(i * c + j + 1) for j in range(c)] for i in range(r)]


def assert_non_square(res, r, c):
    assert res["type"] == "error" and res["code"] == "NON_SQUARE_MATRIX", res
    assert res["message"] == f"{NS}（渡された行列は {r}×{c}）"
    assert res["shape"] == [r, c]


def assert_shape(res, a, b, rule):
    assert res["type"] == "error" and res["code"] == "MATRIX_SHAPE_ERROR", res
    assert res["message"] == f"{SH}（{a[0]}×{a[1]} と {b[0]}×{b[1]}。{rule}）"
    assert res["shapes"] == [list(a), list(b)]


# ---- 011-errshape: 形のエラーに行列の形と規則を添える

def test_det_non_square_shows_shape():
    assert_non_square(unary("det", m(2, 3), "operation-func"), 2, 3)


def test_add_shows_both_shapes():
    assert_shape(binary("+", m(2, 2), m(1, 3)), (2, 2), (1, 3), ADD_RULE)


def test_mul_shows_both_shapes_and_rule():
    assert_shape(binary("*", m(2, 2), m(3, 1)), (2, 2), (3, 1), MUL_RULE)


@pytest.mark.keep
def test_valid_mul_unchanged():
    r = binary("*", m(1, 2), m(2, 1))
    assert r["type"] == "matrix" and r["values"] == [["5"]]
