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



def apply_op(m, op):
    """行の基本変形 op を 1 回施した行列（行の番号は 1 から）。"""
    m = Matrix(m)
    kind = op.get("kind")
    i = op["i"] - 1
    if kind == "swap":
        j = op["j"] - 1
        assert i != j, op
        m.row_swap(i, j)
    elif kind == "scale":
        c = sympify(op["c"])
        assert simplify(c) != 0, op
        m[i, :] = c * m[i, :]
    elif kind == "add":
        j, c = op["j"] - 1, sympify(op["c"])
        assert i != j and simplify(c) != 0, op
        m[i, :] = m[i, :] + c * m[j, :]
    else:
        raise AssertionError(f"知らない手: {op}")
    return m.applyfunc(simplify)


def check_steps(cells):
    """gauss の結果を確かめ、(結果, 手の一覧) を返す。各手は 1 回の基本変形で、最後は rref。"""
    r = calc("gauss", cells)
    assert r.get("type") == "gauss", r
    same(r["start"], M(cells))
    assert r["startLatex"]
    cur = M(cells)
    for k, s in enumerate(r["steps"]):
        nxt = apply_op(cur, s["op"])
        assert nxt != cur, f"{k + 1} 手目で行列が変わっていません: {s['op']}"
        same(s["matrix"], nxt)
        assert s["opLatex"] and s["matrixLatex"], s
        cur = nxt
    assert cur == M(cells).rref()[0], (cur, M(cells).rref()[0])
    assert r["rank"] == M(cells).rank()
    return r, [s["op"] for s in r["steps"]]


# ---- 025-gauss: 掃き出し法の途中経過（GOAL.md の約束を確かめる）

def test_gauss_two_by_three():
    r, ops = check_steps([["1", "2", "5"], ["3", "4", "6"]])
    same(r["steps"][-1]["matrix"], [[1, 0, -4], [0, 1, Rational(9, 2)]])
    assert r["rank"] == 2


def test_gauss_needs_swap_first():
    r, ops = check_steps([["0", "1"], ["1", "0"]])
    assert ops and ops[0]["kind"] == "swap"
    same(r["steps"][-1]["matrix"], [[1, 0], [0, 1]])


def test_gauss_rank_deficient():
    r, ops = check_steps([["1", "2"], ["2", "4"]])
    assert r["rank"] == 1


def test_gauss_already_reduced_has_no_steps():
    r, ops = check_steps([["1", "0"], ["0", "1"]])
    assert ops == [] and r["rank"] == 2


def test_gauss_fraction_coefficient_string():
    r, ops = check_steps([["2", "4"], ["1", "3"]])
    for op in ops:
        if "c" in op:
            assert isinstance(op["c"], str) and "." not in op["c"], op


def test_gauss_not_matrix_error():
    tokens = [{"type": "analysis-func", "content": "gauss"}, {"type": "paren", "content": "("},
              {"type": "number", "content": "3"}, {"type": "paren", "content": ")"}]
    r = MatrixCalculator(tokens, {}, ()).evaluate()
    assert r.get("type") == "error" and r.get("code") == "MATRIX_SHAPE_ERROR", r


def test_gauss_button_in_equation_tab():
    ops = panel_buttons("equation")
    names = [b["data-op"] for b in ops]
    assert names[0] == "solve" and names.count("gauss") == 1
    g = ops[names.index("gauss")]
    assert "analysis-func" in g["class"].split()
    assert g.get("title", "").startswith("掃き出し法")


def test_gauss_registry_and_names():
    e = registry_entry("gauss")
    assert e["tab"] == "equation" and e.get("example") == "gauss(M1)"
    wired("gauss")


@needs_node
def test_gauss_copy_latex():
    item = {"type": "gauss", "start": [["0", "1"], ["1", "0"]], "startLatex": "S0S",
            "steps": [{"op": {"kind": "swap", "i": 1, "j": 2}, "opLatex": "OP1", "matrix": [["1", "0"], ["0", "1"]],
                       "matrixLatex": "MM1"}], "rank": 2}
    out = build_latex(fn_tokens("gauss"), item)
    assert out, out
    pos = [out.find(s) for s in ("S0S", "OP1", "MM1")]
    assert all(p >= 0 for p in pos) and pos == sorted(pos), out


@pytest.mark.keep
def test_rref_unchanged():
    tokens = fn_tokens("rref")
    r = MatrixCalculator(tokens, {"1": {"values": [["1", "2", "5"], ["3", "4", "6"]]}}, ()).evaluate()
    same(r["values"], [[1, 0, -4], [0, 1, Rational(9, 2)]])
