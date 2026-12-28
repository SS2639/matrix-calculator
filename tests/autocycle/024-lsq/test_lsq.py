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



# ---- 024-lsq: 最小二乗解（GOAL.md の約束を 1 つずつ確かめる）

def test_lsq_overdetermined():
    r = calc("lsq", [["1", "0", "6"], ["1", "1", "0"], ["1", "2", "0"]])
    assert r.get("type") == "lsq" and r.get("status") == "unique", r
    same(r["x"], [[5], [-3]])
    same(r["normal"], [[3, 3, 6], [3, 5, 0]])
    assert num(r["residual"]) == 6
    assert r["xLatex"] and r["normalLatex"] and r["residualLatex"]


def test_lsq_one_column_fraction():
    r = calc("lsq", [["1", "1"], ["1", "2"], ["1", "4"]])
    assert r.get("type") == "lsq" and r.get("status") == "unique", r
    same(r["x"], [[Rational(7, 3)]])
    assert num(r["residual"]) == Rational(14, 3)


def test_lsq_consistent_has_zero_residual():
    r = calc("lsq", [["1", "1", "3"], ["1", "-1", "1"]])
    assert r.get("status") == "unique", r
    same(r["x"], [[2], [1]])
    assert num(r["residual"]) == 0


def test_lsq_infinite():
    r = calc("lsq", [["1", "1", "1"], ["1", "1", "3"]])
    assert r.get("type") == "lsq" and r.get("status") == "infinite", r
    assert r["freeCount"] == 1 and len(r["basis"]) == 1
    same(r["particular"], [[2], [0]])
    v = M(r["basis"][0])
    assert v[0] + v[1] == 0 and v != Matrix([[0], [0]])
    assert num(r["residual"]) == 2


def test_lsq_shape_error():
    r = calc("lsq", [["1"], ["2"]])
    assert r.get("type") == "error" and r.get("code") == "SOLVE_SHAPE", r


def test_lsq_button_after_solve():
    ops = panel_buttons("equation")
    assert [b["data-op"] for b in ops][:2] == ["solve", "lsq"]
    lsq = ops[1]
    assert "analysis-func" in lsq["class"].split()
    assert lsq.get("title", "").startswith("最小二乗解")


def test_lsq_registry_and_names():
    e = registry_entry("lsq")
    assert e["tab"] == "equation" and e.get("example") == "lsq(M1)"
    wired("lsq")


@needs_node
def test_lsq_copy_latex():
    item = {"type": "lsq", "status": "unique", "x": [["5"], ["-3"]], "xLatex": "XLX",
            "normal": [["3", "3", "6"], ["3", "5", "0"]], "normalLatex": "NLN", "residual": "6", "residualLatex": "RLR"}
    out = build_latex(fn_tokens("lsq"), item)
    assert out and all(s in out for s in ("XLX", "NLN", "RLR")), out


@pytest.mark.keep
def test_solve_unchanged():
    r = calc("solve", [["1", "1", "3"], ["1", "-1", "1"]])
    assert r["type"] == "solutions" and r["status"] == "unique"  # 029 で結果を solutions にそろえた
    same([[v] for v in r["solutions"][0]["values"]], [[2], [1]])
    assert calc("solve", [["1", "1", "1"], ["1", "1", "3"]])["status"] == "none"
