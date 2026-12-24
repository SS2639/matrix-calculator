import pytest
from expr_calc import MatrixCalculator

NON_SQUARE = [["1", "2", "3"], ["4", "5", "6"]]
SQUARE = [["1", "2"], ["3", "4"]]


def unary(fn, cells, typ):
    """式バーで「fn( M1 )」を計算したときと同じ入力で評価する。"""
    tokens = [
        {"type": typ, "content": f"{fn}("},
        {"type": "matrix", "content": "M1", "matrixId": "1"},
        {"type": "paren", "content": ")"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, ()).evaluate()


def binary(op, left, right):
    """式バーで「A op B」を計算したときと同じ入力で評価する。"""
    tokens = [
        {"type": "matrix", "content": "A", "matrixId": "1"},
        {"type": "binary-op", "content": op},
        {"type": "matrix", "content": "B", "matrixId": "2"},
    ]
    return MatrixCalculator(
        tokens, {"1": {"values": left}, "2": {"values": right}}, ()
    ).evaluate()


def power2(cells):
    tokens = [
        {"type": "matrix", "content": "A", "matrixId": "1"},
        {"type": "binary-op", "content": "**"},
        {"type": "scalar", "content": "2"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, ()).evaluate()


def assert_non_square(r):
    assert r["type"] == "error", r
    assert r["code"] == "NON_SQUARE_MATRIX", r
    assert r["message"].startswith("この演算は正方行列でのみ実行できます")  # 011 で形を添える


def assert_shape(r):
    assert r["type"] == "error", r
    assert r["code"] == "MATRIX_SHAPE_ERROR", r
    assert r["message"].startswith("行列サイズが一致しないため計算できません")  # 011 で形を添える


def test_det_non_square():
    assert_non_square(unary("det", NON_SQUARE, "operation-func"))


def test_inv_non_square():
    assert_non_square(unary("inv", NON_SQUARE, "operation-func"))


def test_tr_non_square():
    assert_non_square(unary("tr", NON_SQUARE, "analysis-func"))


def test_add_shape_mismatch():
    assert_shape(binary("+", SQUARE, [["1", "2", "3"]]))


def test_mul_shape_mismatch():
    # 2×2 と 3×1 は掛けられない
    assert_shape(binary("*", SQUARE, [["1"], ["2"], ["3"]]))


@pytest.mark.keep
def test_square_det_still_works():
    r = unary("det", SQUARE, "operation-func")
    assert r["type"] != "error", r
