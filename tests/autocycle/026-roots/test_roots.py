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



from sympy import I, Symbol, im, re, sqrt


def roots_calc(cell_rows, symbols=("x",)):
    """独立変数 symbols を宣言し、式バーで「roots( M1 )」を計算する。"""
    tokens = fn_tokens("roots")
    return MatrixCalculator(tokens, {"1": {"values": cell_rows}}, symbols).evaluate()


def V(s):
    return simplify(sympify(s, locals={"i": I}))


def roots_of(poly, symbols=("x",)):
    """(結果, [(値, 重複度), ...]) を返す。形の約束も確かめる。"""
    r = roots_calc([[poly]], symbols)
    assert r.get("type") == "roots", r
    assert r["variable"] in symbols and r["poly"] and r["polyLatex"]
    pairs = []
    for item in r["roots"]:
        assert item["latex"] and isinstance(item["multiplicity"], int) and item["multiplicity"] >= 1, item
        pairs.append((V(item["value"]), item["multiplicity"]))
    assert sum(m for _, m in pairs) == r["degree"], r
    return r, pairs


def same_roots(pairs, expected):
    """順番も含めて expected と同じ解か（値は式として比べる）。"""
    assert len(pairs) == len(expected), (pairs, expected)
    for (v, m), (ev, em) in zip(pairs, expected):
        assert simplify(v - ev) == 0 and m == em, (pairs, expected)


def error_of(cell_rows, symbols=("x",)):
    r = roots_calc(cell_rows, symbols)
    assert r.get("type") == "error", r
    return r


# ---- 026-roots: 多項式 = 0 を解く（GOAL.md の約束を確かめる）

def test_roots_double_root():
    r, pairs = roots_of("x**2 - 2*x + 1")
    same_roots(pairs, [(1, 2)])
    assert r["degree"] == 2 and r["variable"] == "x"


def test_roots_irrational_sorted():
    r, pairs = roots_of("x**2 - 2")
    same_roots(pairs, [(-sqrt(2), 1), (sqrt(2), 1)])


def test_roots_complex():
    r, pairs = roots_of("x**2 + 1")
    assert {v for v, _ in pairs} == {I, -I}
    assert all(m == 1 for _, m in pairs)


def test_roots_cubic_sorted():
    r, pairs = roots_of("x**3 - x")
    same_roots(pairs, [(-1, 1), (0, 1), (1, 1)])


def test_roots_linear_fraction():
    r, pairs = roots_of("2*x - 1")
    same_roots(pairs, [(Rational(1, 2), 1)])


def test_roots_real_before_complex():
    r, pairs = roots_of("x**3 - 1")
    assert simplify(pairs[0][0] - 1) == 0
    assert all(im(v) != 0 for v, _ in pairs[1:]) and len(pairs) == 3


def test_roots_shape_error():
    r = error_of([["x", "1"]])
    assert r["code"] == "ROOTS_SHAPE" and r["message"].startswith("1×1 の行列（多項式 1 つ）を入力してください")


def test_roots_no_variable():
    for cell in ("3", "x - x"):
        r = error_of([[cell]])
        assert r["code"] == "ROOTS_NO_VARIABLE", (cell, r)
        assert r["message"].startswith("独立変数を含む多項式を入力してください")


def test_roots_multiple_variables():
    r = error_of([["x*y - 1"]], ("x", "y"))
    assert r["code"] == "ROOTS_MULTIPLE_VARIABLES" and r["message"].startswith("独立変数が 2 つ以上あります")


def test_roots_not_polynomial():
    r = error_of([["sin(x)"]])
    assert r["code"] == "ROOTS_NOT_POLYNOMIAL" and r["message"].startswith("多項式ではありません")


def test_roots_not_expressible():
    r = error_of([["x**5 - x - 1"]])
    assert r["code"] == "ROOTS_NOT_EXPRESSIBLE" and r["message"].startswith("この多項式の解は式で表せません")


def test_roots_error_codes_documented():
    project = read("PROJECT.md")
    for code in ("ROOTS_SHAPE", "ROOTS_NO_VARIABLE", "ROOTS_MULTIPLE_VARIABLES",
                 "ROOTS_NOT_POLYNOMIAL", "ROOTS_NOT_EXPRESSIBLE"):
        assert code in project, code


def test_roots_button_in_equation_tab():
    ops = panel_buttons("equation")
    names = [b["data-op"] for b in ops]
    assert names[0] == "solve" and names.count("roots") == 1
    b = ops[names.index("roots")]
    assert "analysis-func" in b["class"].split()
    assert b.get("title", "").startswith("多項式")


def test_roots_registry_and_names():
    e = registry_entry("roots")
    assert e["tab"] == "equation" and e.get("example") == "roots(M1)"
    wired("roots")


@needs_node
def test_roots_copy_latex():
    item = {"type": "roots", "variable": "x", "poly": "x**2 - 2", "polyLatex": "PLP", "degree": 2,
            "roots": [{"value": "-sqrt(2)", "latex": "RA1", "multiplicity": 1},
                      {"value": "sqrt(2)", "latex": "RB2", "multiplicity": 1}]}
    out = build_latex(fn_tokens("roots"), item)
    assert out and all(s in out for s in ("PLP", "RA1", "RB2")), out


@pytest.mark.keep
def test_solve_lsq_gauss_unchanged():
    r = calc("solve", [["1", "1", "3"], ["1", "-1", "1"]])
    same([[v] for v in r["solutions"][0]["values"]], [[2], [1]])  # 029 で結果を solutions にそろえた
    assert calc("lsq", [["1", "1"], ["1", "2"], ["1", "4"]])["type"] == "lsq"
    assert calc("gauss", [["1", "2"], ["2", "4"]])["rank"] == 1
