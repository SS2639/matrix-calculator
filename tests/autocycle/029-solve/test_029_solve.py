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


# ---- 029-solve: solve の一般化（GOAL.md の約束を確かめる）

def test_expression_without_equals_is_zero():
    # solve(x**2 - 1) → x = -1, 1（小さい順）
    r = sols(SOLVE([X("x"), OP("**"), S("2"), OP("-"), S("1")]), status="finite")
    assert r["unknowns"] == ["x"] and r["free"] == [] and r["general"] is None
    assert values(r) == [[-1], [1]]
    assert [s["multiplicity"] for s in r["solutions"]] == [1, 1]


def test_equation_one_variable():
    # solve(x**2 = 2) → -sqrt(2), sqrt(2)
    r = sols(SOLVE([X("x"), OP("**"), S("2"), EQ, S("2")]), status="finite")
    got = values(r)
    assert len(got) == 2
    assert simplify(got[0][0] + 2 ** Rational(1, 2)) == 0 and simplify(got[1][0] - 2 ** Rational(1, 2)) == 0


def test_double_root_multiplicity():
    # solve(x**2 - 2*x + 1) → x = 1（重複度 2）
    r = sols(SOLVE([X("x"), OP("**"), S("2"), OP("-"), S("2"), OP("*"), X("x"), OP("+"), S("1")]), status="unique")
    assert values(r) == [[1]] and r["solutions"][0]["multiplicity"] == 2


def test_complex_roots():
    # solve(x**2 + 1 = 0) → ±i（虚数単位は i で書く）
    r = sols(SOLVE([X("x"), OP("**"), S("2"), OP("+"), S("1"), EQ, S("0")]), status="finite")
    assert {v[0] for v in values(r)} == {I, -I}
    assert all("I" not in s["values"][0] for s in r["solutions"]), r


def test_linear_system():
    # solve(x + y = 3, x - y = 1) → x = 2, y = 1
    r = sols(SOLVE([X("x"), OP("+"), X("y"), EQ, S("3")], [X("x"), OP("-"), X("y"), EQ, S("1")]), status="unique")
    assert r["unknowns"] == ["x", "y"] and values(r) == [[2, 1]]
    assert len(r["equations"]) == 2 and len(r["equationsLatex"]) == 2
    assert all("=" in e for e in r["equations"]), r


def test_nonlinear_system():
    # solve(x**2 + y**2 = 1, x = y) → 2 組
    r = sols(SOLVE([X("x"), OP("**"), S("2"), OP("+"), X("y"), OP("**"), S("2"), EQ, S("1")],
                   [X("x"), EQ, X("y")]), status="finite")
    assert len(r["solutions"]) == 2
    satisfies(r, [x ** 2 + y ** 2 - 1, x - y])


def test_infinite_expression():
    # solve(x + y = 3) → 自由な未知数が 1 つ。自由な未知数の値は自分の名前
    r = sols(SOLVE([X("x"), OP("+"), X("y"), EQ, S("3")]), status="infinite")
    assert r["unknowns"] == ["x", "y"] and len(r["free"]) == 1 and r["free"][0] in ("x", "y")
    satisfies(r, [x + y - 3])
    k = r["unknowns"].index(r["free"][0])
    assert val(r["solutions"][0]["values"][k]) == Symbol(r["free"][0])


def test_unknown_specified():
    # solve(x + y = 3, x) → 最後の x は未知数の指定。x = 3 - y
    r = sols(SOLVE([X("x"), OP("+"), X("y"), EQ, S("3")], [X("x")]), status="unique")
    assert r["unknowns"] == ["x"] and r["free"] == []
    assert simplify(values(r)[0][0] - (3 - y)) == 0


def test_no_solution_expression():
    # solve(x + y = 1, x + y = 2) → 解なし
    r = sols(SOLVE([X("x"), OP("+"), X("y"), EQ, S("1")], [X("x"), OP("+"), X("y"), EQ, S("2")]), status="none")
    assert r["solutions"] == []


def test_matrix_unique():
    r = calc("solve", [["1", "1", "3"], ["1", "-1", "1"]])
    assert r.get("type") == "solutions" and r["status"] == "unique", r
    assert r["unknowns"] == ["x1", "x2"] and values(r) == [[2, 1]]
    g = r["general"]
    same(g["particular"], [[2], [1]])
    assert g["basis"] == [] and isinstance(g["particularLatex"], str)
    assert len(r["equations"]) == 2


def test_matrix_infinite():
    r = calc("solve", [["1", "2", "3"], ["2", "4", "6"]])
    assert r.get("type") == "solutions" and r["status"] == "infinite", r
    assert len(r["free"]) == 1 and len(r["general"]["basis"]) == 1
    satisfies(r, [x1 + 2 * x2 - 3])


def test_matrix_none():
    r = calc("solve", [["1", "1", "1"], ["1", "1", "2"]])
    assert r.get("type") == "solutions" and r["status"] == "none", r
    assert r["solutions"] == [] and r["general"] is None


def test_not_expressible_error():
    # x**5 - x - 1 = 0 は根号で表せない
    err(SOLVE([X("x"), OP("**"), S("5"), OP("-"), X("x"), OP("-"), S("1")]),
        "SOLVE_NOT_EXPRESSIBLE", "この方程式の解は式で表せません")


def test_no_variable_error():
    err(SOLVE([S("1"), EQ, S("1")]), "SOLVE_NO_VARIABLE", "独立変数を含む方程式を入力してください")


def test_bad_unknown_error():
    err(SOLVE([X("x"), EQ, S("1")], [X("y")]), "SOLVE_BAD_UNKNOWN", "未知数")


@pytest.mark.keep  # 028 の仮の作りでも同じエラー。引数を分けたあとも変えない
def test_other_functions_still_take_one_argument():
    m = {"1": {"values": [["1", "2"], ["3", "4"]]}}
    err([{"type": "analysis-func", "content": "det"}, LP, MT("M1", "1"), CM, MT("M1", "1"), RP],
        "ARGUMENT_COUNT", "引数の数が違います", matrices=m)
    err(F("sqrt") + [X("x"), EQ, S("1"), RP], "EQUATION_NOT_ALLOWED", "ここには方程式を書けません")


def test_display_solutions():
    assert 'case "solutions"' in read("static/js/calc/displayResult.js")


@needs_node
def test_copy_latex_solutions():
    item = {"type": "solutions", "equations": ["x + y = 3", "x - y = 1"], "equationsLatex": ["EQA", "EQB"],
            "unknowns": ["x", "y"], "unknownsLatex": ["UXU", "UYU"], "status": "unique",
            "solutions": [{"values": ["2", "1"], "latex": ["VAV", "VBV"], "multiplicity": 1}],
            "free": [], "general": None}
    out = build_latex(SOLVE([X("x")]), item)
    assert out and all(s in out for s in ("UXU", "UYU", "VAV", "VBV")), out
    item2 = dict(item, unknowns=["x"], unknownsLatex=["UXU"],
                 solutions=[{"values": ["1"], "latex": ["VCV"], "multiplicity": 2}])
    out = build_latex(SOLVE([X("x")]), item2)
    assert "VCV" in out and "重複度" in out, out
    out = build_latex(SOLVE([X("x")]), dict(item, status="none", solutions=[]))
    assert "解はありません" in out, out


def test_registry_and_docs():
    e = registry_entry("solve")
    assert "=" in e["example"], e
    wired("solve")
    p = read("PROJECT.md")
    for word in ("solutions", "SOLVE_NOT_EXPRESSIBLE", "SOLVE_NO_VARIABLE", "SOLVE_BAD_UNKNOWN", "EQUATION_NOT_SCALAR"):
        assert word in p, word


# ---- 変えないもの

@pytest.mark.keep
def test_roots_lsq_unchanged():
    r = MatrixCalculator(fn_tokens("roots"), {"1": {"values": [["x**2 - 1"]]}}, ("x",)).evaluate()
    assert r["type"] == "roots" and [num(v["value"]) for v in r["roots"]] == [-1, 1], r
    r = calc("lsq", [["1", "1"], ["1", "2"], ["1", "4"]])
    assert r["type"] == "lsq" and "residual" in r, r


@pytest.mark.keep
def test_check_and_errors_unchanged():
    assert ev([S("1"), EQ, S("1")]) == {"type": "check", "holds": True}
    err([X("x"), EQ, S("1")], "EQUATION_HAS_VARIABLES")
    err([S("1"), CM, S("2")], "COMMA_OUTSIDE_CALL")
    err(F("sin") + [S("1"), CM, S("2"), RP], "ARGUMENT_COUNT", "引数の数が違います")


@pytest.mark.keep
def test_solve_shape_error_unchanged():
    r = calc("solve", [["1"], ["2"]])
    assert r["type"] == "error" and r["code"] == "SOLVE_SHAPE", r
