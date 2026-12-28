from html.parser import HTMLParser
from pathlib import Path

import pytest


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


class _Buttons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "button" and "op-btn" in cls:
            self.buttons.append({"op": a.get("data-op"), "class": cls, "title": a.get("title")})


def buttons():
    p = _Buttons()
    p.feed((_root() / "templates" / "index.html").read_text(encoding="utf-8"))
    return p.buttons


def func_buttons():
    return [b for b in buttons()
            if {"operation-func", "analysis-func"} & set(b["class"]) or b["op"] in ("·", "×")]


TITLES = {
    "det": "行列式", "tr": "トレース", "norm": "ノルム", "t": "転置", "H": "共役転置", "inv": "逆行列",
    "LU": "LU 分解", "QR": "QR 分解", "SVD": "特異値分解", "jord": "ジョルダン標準形", "diag": "対角化",
    "rref": "行簡約階段形", "eig": "固有値", "rank": "階数", "charpoly": "特性多項式",
    "null": "零空間の基底", "col": "列空間の基底", "solve": "連立一次方程式",
    "sqrt": "平方根", "exp": "指数関数", "log": "自然対数", "abs": "絶対値",
    "sin": "正弦", "cos": "余弦", "tan": "正接", "asin": "逆正弦", "acos": "逆余弦", "atan": "逆正接",
    "sinh": "双曲線正弦", "cosh": "双曲線余弦", "tanh": "双曲線正接",
    "asinh": "逆双曲線正弦", "acosh": "逆双曲線余弦", "atanh": "逆双曲線正接",
    "·": "内積", "×": "外積", "grad": "勾配", "div": "発散", "rot": "回転", "laplacian": "ラプラシアン",
}
MATRIX_TAB = ["det", "tr", "norm", "t", "H", "inv", "LU", "QR", "SVD", "jord", "diag",
              "rref", "eig", "rank", "charpoly", "null", "col", "solve"]


# ---- 014-tooltips: 関数ボタンに短い説明を出す

def test_matrix_tab_titles():
    by_op = {}
    for b in func_buttons():
        by_op.setdefault(b["op"], []).append(b["title"])
    for op in MATRIX_TAB:
        for title in by_op[op]:
            assert title and title.startswith(TITLES[op]), (op, title)


def test_every_function_button_has_title():
    missing = [b["op"] for b in func_buttons() if not b["title"]]
    assert not missing, f"説明の無いボタン: {missing}"


@pytest.mark.keep
def test_button_count_unchanged():
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    funcs = func_buttons()
    arith = {"+", "-", "*", "/", "**", "val", "(", ")"}
    assert len([b for b in buttons() if (b not in funcs and b["op"] in arith) or b["op"] in TITLES]) == 49
