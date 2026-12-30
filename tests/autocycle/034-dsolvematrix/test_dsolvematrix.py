# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from sympy import I, Matrix, Symbol, cos, exp, eye, simplify, sin, sympify, zeros

from expr_calc import MatrixCalculator


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


t = Symbol("t")
LOC = {n: Symbol(n) for n in ("x", "y", "t", "C1", "C2", "C3")}
LOC["i"] = I
C = [LOC["C1"], LOC["C2"], LOC["C3"]]

LP = {"type": "paren", "content": "("}
RP = {"type": "paren", "content": ")"}
CM = {"type": "comma", "content": ","}


def MT(mid):
    return [{"type": "matrix", "content": f"M{mid}", "matrixId": mid}]


def S(v):
    return [{"type": "scalar", "content": v}]


def FN(name, *args):
    out = [{"type": "analysis-func", "content": name}, LP]
    for k, a in enumerate(args):
        if k:
            out.append(CM)
        out.extend(a)
    out.append(RP)
    return out


def dsolve(A, x0=None, names=("x", "y")):
    mats = {"1": {"values": A}}
    args = [MT("1")]
    if x0 is not None:
        mats["2"] = {"values": x0}
        args.append(MT("2"))
    return MatrixCalculator(FN("dsolve", *args), mats, names).evaluate()


def val(s):
    return sympify(s, locals=LOC)


def mat(rows):
    return Matrix([[val(c) for c in row] for row in rows])


def zero(e):
    return simplify(e) == 0


def sols(r, status, n):
    assert r.get("type") == "solutions", r
    assert r["status"] == status, r
    assert r["unknowns"] == [f"x{k + 1}" for k in range(n)], r
    assert r["general"] is None, r
    assert "fundamental" in r and "fundamentalLatex" in r, r
    assert len(r["solutions"]) == 1 and len(r["solutions"][0]["values"]) == n, r
    return r


def fundamental(r):
    return mat(r["fundamental"])


def is_fundamental(E, A):
    """t = 0 で単位行列、微分すると A e^{At}。"""
    A = Matrix(A)
    assert (E.subs(t, 0) - eye(A.rows)).applyfunc(simplify) == zeros(A.rows), E
    assert (E.diff(t) - A * E).applyfunc(simplify) == zeros(A.rows), E


def same(E, expected):
    assert (E - Matrix(expected)).applyfunc(simplify) == zeros(*E.shape), (E, expected)


def xs(r):
    return Matrix([val(v) for v in r["solutions"][0]["values"]])


def error(r, code):
    assert r.get("type") == "error", r
    assert r.get("code") == code, r


# ---- 一般解

def test_diagonal_general():
    r = sols(dsolve([["2", "0"], ["0", "3"]]), "infinite", 2)
    assert r["free"] == ["C1", "C2"]
    E = fundamental(r)
    same(E, [[exp(2 * t), 0], [0, exp(3 * t)]])
    same(xs(r), E * Matrix(C[:2]))


def test_rotation_real_form():
    r = sols(dsolve([["0", "1"], ["-1", "0"]]), "infinite", 2)
    E = fundamental(r)
    assert not E.has(I), r["fundamental"]
    assert not xs(r).has(I), r["solutions"]
    same(E, [[cos(t), sin(t)], [-sin(t), cos(t)]])


def test_jordan_block():
    r = sols(dsolve([["1", "1"], ["0", "1"]]), "infinite", 2)
    same(fundamental(r), [[exp(t), t * exp(t)], [0, exp(t)]])


def test_one_by_one():
    r = sols(dsolve([["2"]]), "infinite", 1)
    same(fundamental(r), [[exp(2 * t)]])
    assert r["free"] == ["C1"]


def test_general_solution_satisfies_system():
    A = Matrix([[1, -2], [1, 3]])
    r = sols(dsolve([["1", "-2"], ["1", "3"]]), "infinite", 2)
    is_fundamental(fundamental(r), A)
    assert not fundamental(r).has(I)
    x = xs(r)
    assert (x.diff(t) - A * x).applyfunc(simplify) == zeros(2, 1)


# ---- 初期値

def test_initial_value():
    r = sols(dsolve([["0", "1"], ["-1", "0"]], [["1"], ["0"]]), "unique", 2)
    assert r["free"] == []
    same(xs(r), [[cos(t)], [-sin(t)]])
    assert len(r["equations"]) == 4


# ---- エラー

def test_non_square():
    error(dsolve([["1", "2", "3"], ["4", "5", "6"]]), "NON_SQUARE_MATRIX")


def test_initial_value_shape():
    error(dsolve([["1", "0"], ["0", "1"]], [["1", "2"]]), "DSOLVE_SHAPE")
    error(dsolve([["1", "0"], ["0", "1"]], [["1"], ["2"], ["3"]]), "DSOLVE_SHAPE")


def test_too_many_arguments():
    mats = {k: {"values": [["1"]]} for k in ("1", "2", "3")}
    r = MatrixCalculator(FN("dsolve", MT("1"), MT("2"), MT("3")), mats, ("x",)).evaluate()
    error(r, "ARGUMENT_COUNT")


# ---- 画面（TeX のコピー）

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node が必要です")


def build_latex(item):
    js = _root() / "static" / "js" / "calc" / "displayResult.js"
    script = (
        "import { pathToFileURL } from 'node:url';\n"
        "const m = await import(pathToFileURL(process.argv[process.argv.length - 1]).href);\n"
        "const input = JSON.parse(await new Promise(r => { let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));\n"
        "console.log(JSON.stringify({out: m.buildResultLatex([], input, [])}));\n"
    )
    path = Path(__file__).with_name(f"_latex_runner_{Path(__file__).stem}.mjs")
    path.write_text(script, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(path), str(js)], input=json.dumps(item),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        path.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])["out"]


@needs_node
def test_copy_latex_has_fundamental():
    r = dsolve([["2", "0"], ["0", "3"]])
    assert r.get("type") == "solutions", r
    out = build_latex(r)
    assert "e^{At}" in out and r["fundamentalLatex"] in out, out


# ---- 変えないもの

@pytest.mark.keep
def test_function_equation_column_still_ode():
    mats = {"1": {"values": [["y' = y"]]}}
    r = MatrixCalculator(FN("dsolve", MT("1")), mats, ("x", "y(x)")).evaluate()
    assert r.get("type") == "solutions" and r["unknowns"] == ["y"], r


@pytest.mark.keep
def test_dsolve_expression_unchanged():
    r = MatrixCalculator(FN("dsolve", S("y′ - y")), {}, ("x", "y(x)")).evaluate()
    assert r.get("type") == "solutions" and r["status"] == "infinite" and r["free"] == ["C1"], r
