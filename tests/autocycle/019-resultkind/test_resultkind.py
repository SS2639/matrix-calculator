# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない）
import json

import pytest
from sympy import Matrix

import expr_calc
from expr_calc import MatrixCalculator


def unary(fn, cells):
    tokens = [
        {"type": "analysis-func", "content": fn},
        {"type": "paren", "content": "("},
        {"type": "matrix", "content": "M1", "matrixId": "1"},
        {"type": "paren", "content": ")"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, ()).evaluate()


def calc():
    return MatrixCalculator([{"type": "scalar", "content": "1"}], {}, ())


KINDS = {"QR", "eig", "diag", "jord", "LU", "SVD", "solve", "basis"}


# ---- 019-resultkind: 分解や solve の結果を種類名つきの形にそろえる

def test_result_kinds_table():
    # 024・025 で lsq・gauss が足される（それ以外は変えない）
    assert set(expr_calc.RESULT_KINDS) - {"lsq", "gauss"} == KINDS


def test_structured_result_formats():
    r = calc().format_result(expr_calc.StructuredResult("LU", {"L": Matrix([[1]]), "U": Matrix([[2]])}))
    assert r["type"] == "LU" and r["L"] == [["1"]] and r["U"] == [["2"]]


def test_plain_dict_is_not_guessed():
    with pytest.raises(ValueError):
        calc().format_result({"L": Matrix([[1]]), "U": Matrix([[2]])})


@pytest.mark.keep
def test_lu_output_unchanged():
    r = unary("LU", [["1", "2"], ["3", "4"]])
    assert r["type"] == "LU" and r["L"] == [["1", "0"], ["3", "1"]] and r["U"] == [["1", "2"], ["0", "-2"]]
