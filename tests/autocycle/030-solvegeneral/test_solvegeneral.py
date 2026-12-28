# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
import importlib.util
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from sympy import I, Matrix, Rational, Symbol, simplify, sympify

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





# ---- 029 の補助: トークンを組み立てて計算する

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


def SOLVE(*args):
    """solve(引数, 引数, …)。各引数はトークンのリスト。"""
    out = [{"type": "analysis-func", "content": "solve"}, {"type": "paren", "content": "("}]
    for k, a in enumerate(args):
        if k:
            out.append(CM)
        out.extend(a)
    out.append(RP)
    return out


LP = {"type": "paren", "content": "("}
RP = {"type": "paren", "content": ")"}
EQ = {"type": "equals", "content": "="}
CM = {"type": "comma", "content": ","}
SYMS = ("x", "y", "z")
LOC = {n: Symbol(n) for n in SYMS + ("x1", "x2", "x3")}
LOC["i"] = I


def ev(tokens, matrices=None, symbols=SYMS):
    return MatrixCalculator(tokens, matrices or {}, symbols).evaluate()


def val(s):
    return simplify(sympify(s, locals=LOC))


def sols(tokens, matrices=None, status=None):
    r = ev(tokens, matrices)
    assert r.get("type") == "solutions", r
    for key in ("equations", "equationsLatex", "unknowns", "unknownsLatex", "status", "solutions", "free", "general"):
        assert key in r, (key, r)
    if status:
        assert r["status"] == status, r
    for s in r["solutions"]:
        assert len(s["values"]) == len(r["unknowns"]) == len(s["latex"]), r
        assert isinstance(s["multiplicity"], int), r
    return r


def values(r):
    """解の組を [ [値, …], … ]（sympy の式）にする。"""
    return [[val(v) for v in s["values"]] for s in r["solutions"]]


def satisfies(r, equations):
    """各組を方程式（sympy の式 = 0 の形）に代入して 0 になるか。"""
    names = [Symbol(n) for n in r["unknowns"]]
    for row in values(r):
        sub = dict(zip(names, row))
        for e in equations:
            assert simplify(e.subs(sub)) == 0, (r, e)


def err(tokens, code, start=None, matrices=None):
    r = ev(tokens, matrices)
    assert r.get("type") == "error" and r.get("code") == code, r
    if start:
        assert r.get("message", "").startswith(start), r
    return r


x, y = Symbol("x"), Symbol("y")
x1, x2 = Symbol("x1"), Symbol("x2")


# ---- 030-solvegeneral: 無数の解のとき特殊解と基底も TeX に出す（I-047）

def item_infinite(general):
    return {"type": "solutions", "equations": ["x1 + 2*x2 = 3"], "equationsLatex": ["EQA"],
            "unknowns": ["x1", "x2"], "unknownsLatex": ["UXU", "UYU"], "status": "infinite",
            "solutions": [{"values": ["3 - 2*x2", "x2"], "latex": ["VAV", "VBV"], "multiplicity": 1}],
            "free": ["x2"], "general": general}


GEN = {"particular": [["3"], ["0"]], "particularLatex": "PLP",
       "basis": [[["-2"], ["1"]]], "basisLatex": ["BLB"]}


@needs_node
def test_infinite_shows_particular_and_basis():
    out = build_latex(fn_tokens("solve"), item_infinite(GEN))
    assert "x_{0} = PLP" in out, out
    assert "v_{1} = BLB" in out, out


@needs_node
def test_two_basis_vectors_in_order():
    gen = dict(GEN, basis=[[["-1"], ["1"], ["0"]], [["-1"], ["0"], ["1"]]], basisLatex=["BL1", "BL2"])
    out = build_latex(fn_tokens("solve"), item_infinite(gen))
    assert "v_{1} = BL1" in out and "v_{2} = BL2" in out, out
    assert out.index("x_{0}") < out.index("v_{1}") < out.index("v_{2}"), out


@needs_node
def test_server_result_round_trip():
    r = calc("solve", [["1", "2", "3"], ["2", "4", "6"]])
    assert r["type"] == "solutions" and r["status"] == "infinite", r
    out = build_latex(fn_tokens("solve"), r)
    assert r["general"]["particularLatex"] in out and r["general"]["basisLatex"][0] in out, out
    assert "x_{0}" in out and "v_{1}" in out, out


@needs_node
@pytest.mark.keep
def test_unique_does_not_show_particular():
    item = dict(item_infinite({"particular": [["2"], ["1"]], "particularLatex": "PLP", "basis": [], "basisLatex": []}),
                status="unique", free=[],
                solutions=[{"values": ["2", "1"], "latex": ["VAV", "VBV"], "multiplicity": 1}])
    out = build_latex(fn_tokens("solve"), item)
    assert "x_{0}" not in out and "PLP" not in out, out


@needs_node
@pytest.mark.keep
def test_existing_lines_unchanged():
    out = build_latex(fn_tokens("solve"), item_infinite(GEN))
    assert all(s in out for s in ("EQA", "UXU", "UYU", "VAV", "VBV", "解は無数にあります")), out
    out = build_latex(fn_tokens("solve"), item_infinite(None))
    assert "x_{0}" not in out and "VAV" in out, out


@pytest.mark.keep
def test_server_json_unchanged():
    r = calc("solve", [["1", "2", "3"], ["2", "4", "6"]])
    assert set(r) == {"type", "equations", "equationsLatex", "unknowns", "unknownsLatex", "status",
                      "solutions", "free", "general"}, r
    assert set(r["general"]) == {"particular", "particularLatex", "basis", "basisLatex"}, r
