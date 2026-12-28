# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
import importlib.util
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from sympy import Matrix, Rational, simplify, sympify

from expr_calc import MatrixCalculator, _RESERVED_SYMBOL_NAMES


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


def read(rel):
    return (_root() / rel).read_text(encoding="utf-8")


def calc(fn, cells):
    """式バーで「fn( M1 )」を計算したときと同じ入力で評価する。"""
    tokens = [
        {"type": "analysis-func", "content": fn},
        {"type": "paren", "content": "("},
        {"type": "matrix", "content": "M1", "matrixId": "1"},
        {"type": "paren", "content": ")"},
    ]
    return MatrixCalculator(tokens, {"1": {"values": cells}}, ()).evaluate()


def M(values):
    return Matrix([[sympify(c) for c in row] for row in values])


def same(values, expected):
    d = (M(values) - Matrix(expected)).applyfunc(simplify)
    assert d == Matrix.zeros(*d.shape), (values, expected)


def num(s):
    return simplify(sympify(s))


def fn_tokens(name):
    return [{"type": "analysis-func", "content": name}, {"type": "paren", "content": "("},
            {"type": "matrix", "content": "M1", "matrixId": "1"}, {"type": "paren", "content": ")"}]


NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node が必要です")


def build_latex(tokens, item):
    """displayResult.js の buildResultLatex を node で呼ぶ。"""
    js = _root() / "static" / "js" / "calc" / "displayResult.js"
    script = (
        "import { pathToFileURL } from 'node:url';\n"
        "const m = await import(pathToFileURL(process.argv[process.argv.length - 1]).href);\n"
        "const input = JSON.parse(await new Promise(r => { let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));\n"
        "if (typeof m.buildResultLatex !== 'function') { console.log(JSON.stringify({missing: true})); process.exit(0); }\n"
        "console.log(JSON.stringify({out: m.buildResultLatex(input.tokens, input.item, [])}));\n"
    )
    path = Path(__file__).with_name(f"_latex_runner_{Path(__file__).stem}.mjs")
    path.write_text(script, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(path), str(js)], input=json.dumps({"tokens": tokens, "item": item}),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        path.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert not res.get("missing"), "buildResultLatex が export されていません"
    return res["out"]


class _Panels(HTMLParser):
    """各タブ（data-panel）の中の関数ボタン（data-op）を並び順に集める。"""

    def __init__(self):
        super().__init__()
        self.stack, self.panels = [], {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            self.stack.append(a.get("data-panel"))
        panel = next((p for p in reversed(self.stack) if p), None)
        if tag == "button" and panel and a.get("data-op"):
            self.panels.setdefault(panel, []).append(a)

    def handle_endtag(self, tag):
        if tag == "div" and self.stack:
            self.stack.pop()


def panel_buttons(name):
    p = _Panels()
    p.feed(read("templates/index.html"))
    return p.panels.get(name, [])


def registry_entry(name):
    spec = importlib.util.spec_from_file_location(f"_reg_{Path(__file__).stem}", _root() / "function_registry.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    found = [f for f in mod.FUNCTIONS if f["name"] == name]
    assert found, f"function_registry.py に {name} がありません"
    return found[0]


def wired(name):
    assert name in _RESERVED_SYMBOL_NAMES, f"予約名に {name} がありません"
    assert f'"{name}"' in read("static/js/expr/symbolName.js"), f"symbolName.js の予約名に {name} がありません"
    assert f"<code>{name}</code>" in read("static/help.html"), f"help.html に {name} の説明がありません"
    assert f"`{name}`" in read("PROJECT.md"), f"PROJECT.md に {name} がありません"



# ---- 028 の補助: トークンを組み立てて計算する

def S(v):
    return {"type": "scalar", "content": v}


def X(name):
    return {"type": "symbol", "content": name, "name": name}


def MT(name, mid):
    return {"type": "matrix", "content": name, "matrixId": mid}


def OP(o):
    return {"type": "binary-op", "content": o}


def F(name):
    return [{"type": "operation-func", "content": name}, {"type": "paren", "content": "("}]


LP = {"type": "paren", "content": "("}
RP = {"type": "paren", "content": ")"}
EQ = {"type": "equals", "content": "="}
CM = {"type": "comma", "content": ","}


def ev(tokens, matrices=None, symbols=("x", "y", "z")):
    return MatrixCalculator(tokens, matrices or {}, symbols).evaluate()


def holds(tokens, matrices=None):
    r = ev(tokens, matrices)
    assert r.get("type") == "check", r
    return r["holds"]


def err(tokens, code, start=None, matrices=None):
    r = ev(tokens, matrices)
    assert r.get("type") == "error" and r.get("code") == code, r
    if start:
        assert r.get("message", "").startswith(start), r
    return r


M2x2 = {"1": {"values": [["1", "2"], ["3", "4"]]}}
VW = {"1": {"values": [["1"], ["2"]]}, "2": {"values": [["3"], ["4"]]}}


# ---- 028-equation: 「=」「,」の読み取りと検算（GOAL.md の約束を確かめる）

def test_check_fraction_true():
    # 1/2 + 1/3 = 5/6
    assert holds([S("1"), OP("/"), S("2"), OP("+"), S("1"), OP("/"), S("3"), EQ, S("5"), OP("/"), S("6")]) is True


def test_check_sqrt_true():
    # sqrt(2)**2 = 2
    assert holds(F("sqrt") + [S("2"), RP, OP("**"), S("2"), EQ, S("2")]) is True


def test_check_false():
    assert holds([S("2"), EQ, S("3")]) is False


def test_check_det():
    # det(M1) + 2 = 0（M1 = [[1,2],[3,4]]）
    assert holds(F("det") + [MT("M1", "1"), RP, OP("+"), S("2"), EQ, S("0")], M2x2) is True


def test_check_matrix_equal():
    assert holds([MT("M1", "1"), EQ, MT("M1", "1")], M2x2) is True


def test_check_dot():
    # v · w = 11
    assert holds([MT("v", "1"), OP("·"), MT("w", "2"), EQ, S("11")], VW) is True


def test_equation_with_variables_error():
    err([X("x"), EQ, S("1")], "EQUATION_HAS_VARIABLES", "独立変数を含む方程式は solve で解いてください")


def test_multiple_equals_error():
    err([S("1"), EQ, S("1"), EQ, S("1")], "EQUATION_MULTIPLE_EQUALS", "「=」は 1 つの式に 1 個までです")


def test_equals_inside_function_error():
    err(F("sin") + [S("1"), EQ, S("1"), RP], "EQUATION_NOT_ALLOWED", "ここには方程式を書けません")


def test_comma_outside_call_error():
    err([S("1"), CM, S("2")], "COMMA_OUTSIDE_CALL", "「,」は関数の引数の区切りにだけ使えます")


def test_argument_count_error():
    err(F("sin") + [S("1"), CM, S("2"), RP], "ARGUMENT_COUNT", "引数の数が違います")


@needs_node
def test_check_latex_copy():
    tokens = [S("2"), EQ, S("3")]
    out = build_latex(tokens, {"type": "check", "holds": False})
    assert isinstance(out, str) and "=" in out and "正しくない" in out, out
    out = build_latex([S("1"), EQ, S("1")], {"type": "check", "holds": True})
    assert "正しい" in out and "正しくない" not in out, out


def test_docs_updated():
    assert "計算は次の版から" not in read("static/help.html")
    p = read("PROJECT.md")
    for word in ("check", "EQUATION_HAS_VARIABLES", "EQUATION_MULTIPLE_EQUALS", "EQUATION_NOT_ALLOWED",
                 "COMMA_OUTSIDE_CALL", "ARGUMENT_COUNT"):
        assert word in p, word


@pytest.mark.keep
def test_plain_expressions_unchanged():
    r = ev(F("det") + [MT("M1", "1"), RP], M2x2)
    assert r["type"] == "scalar" and num(r["value"]) == -2, r
    r = ev([MT("v", "1"), OP("·"), MT("w", "2")], VW)
    assert r["type"] == "scalar" and num(r["value"]) == 11, r
    r = ev([S("1"), OP("/"), S("2")])
    assert r["type"] == "scalar" and num(r["value"]) == Rational(1, 2), r


@pytest.mark.keep
def test_empty_side_syntax_error():
    err([EQ, S("3")], "INVALID_EXPRESSION_SYNTAX")
