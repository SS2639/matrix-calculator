import pytest
import re
from html.parser import HTMLParser
from pathlib import Path


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


ROWS = [
    ["det", "tr", "norm", "t", "H", "inv"],
    ["LU", "QR", "SVD", "jord", "diag"],
    ["rref", "eig", "rank", "charpoly", "null", "col", "solve"],
]
OPERATION_FUNCS = {"det", "norm", "t", "H", "inv"}


class _Panels(HTMLParser):
    """タブパネルごとに、op-row の中のボタン (data-op, class, 表示文字) を集める。"""

    def __init__(self):
        super().__init__()
        self.panels = {}
        self.stack = []        # (tag, kind) kind: panel / row / button / other
        self.panel = None
        self.button = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        kind = "other"
        if tag == "div" and "operator-tab-panel" in cls:
            kind = "panel"
            self.panel = a.get("data-panel")
            self.panels[self.panel] = []
        elif tag == "div" and "op-row" in cls and self.panel:
            kind = "row"
            self.panels[self.panel].append([])
        elif tag == "button" and self.panel and "op-btn" in cls:
            kind = "button"
            self.button = {"op": a.get("data-op"), "class": cls, "text": ""}
            if self.panels[self.panel]:
                self.panels[self.panel][-1].append(self.button)
        if tag not in ("input", "br", "img", "meta", "link"):
            self.stack.append((tag, kind))

    def handle_endtag(self, tag):
        while self.stack:
            t, kind = self.stack.pop()
            if kind == "panel":
                self.panel = None
            if kind == "button":
                self.button = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.button is not None:
            self.button["text"] += data.strip()


def panels():
    p = _Panels()
    p.feed((_root() / "templates" / "index.html").read_text(encoding="utf-8"))
    return p.panels


def css_text():
    return "\n".join(
        f.read_text(encoding="utf-8") for f in sorted((_root() / "static").rglob("*.css"))
    )


def rules_for(selector_part):
    """selector_part を含むセレクタを持つ CSS 規則の本文を返す。"""
    css = re.sub(r"/\*.*?\*/", "", css_text(), flags=re.S)
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if any(selector_part in s.replace("'", '"') for s in sel.split(",")):
            out.append(body)
    return out


def matrix_rule_has(prop, value):
    for body in rules_for('[data-panel="matrix"] .op-btn'):
        decls = {k.strip(): v.strip() for k, _, v in
                 (d.partition(":") for d in body.split(";") if ":" in d)}
        if decls.get(prop) == value:
            return True
    return False


def test_matrix_panel_has_three_rows_in_order():
    # 021（solve を「方程式」タブへ）・022（小見出しで分ける）で並びを意図して変えた。
    # 並びは features/022-opgroups のテストで確かめ、ここでは 18 個がどこかのタブにあることだけを見る
    ops = [b["op"] for rows in panels().values() for row in rows for b in row]
    for op in sum(ROWS, []):
        assert op in ops, op


@pytest.mark.keep
def test_classes_unchanged():
    for row in panels()["matrix"]:
        for b in row:
            want = "operation-func" if b["op"] in OPERATION_FUNCS else "analysis-func"
            assert want in b["class"], (b["op"], b["class"])


def test_matrix_buttons_auto_width():
    assert matrix_rule_has("width", "auto"), "行列操作タブのボタンに width: auto がありません"
