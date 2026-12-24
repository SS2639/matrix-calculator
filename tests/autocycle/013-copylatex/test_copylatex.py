import json
import shutil
import subprocess
from pathlib import Path

import pytest


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node が必要です")

DET = [{"type": "operation-func", "content": "det"}, {"type": "paren", "content": "("},
       {"type": "matrix", "content": "M1", "matrixId": "1"}, {"type": "paren", "content": ")"}]


def fn(name, typ="analysis-func"):
    return [{"type": typ, "content": name}, {"type": "paren", "content": "("},
            {"type": "matrix", "content": "M1", "matrixId": "1"}, {"type": "paren", "content": ")"}]


def build(tokens, item, symbols=None):
    """displayResult.js の buildResultLatex を node で呼ぶ。"""
    js = _root() / "static" / "js" / "calc" / "displayResult.js"
    script = (
        "import { pathToFileURL } from 'node:url';\n"
        "const m = await import(pathToFileURL(process.argv[process.argv.length - 1]).href);\n"
        "const input = JSON.parse(await new Promise(r => { let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));\n"
        "if (typeof m.buildResultLatex !== 'function') { console.log(JSON.stringify({missing: true})); process.exit(0); }\n"
        "console.log(JSON.stringify({out: m.buildResultLatex(input.tokens, input.item, input.symbols)}));\n"
    )
    path = Path(__file__).with_name("_build_latex_runner.mjs")
    path.write_text(script, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(path), str(js)], input=json.dumps(
            {"tokens": tokens, "item": item, "symbols": symbols or []}),
            capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        path.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert not res.get("missing"), "buildResultLatex が export されていません"
    return res["out"]


def read(rel):
    return (_root() / rel).read_text(encoding="utf-8")


# ---- 013-copylatex: 結果を LaTeX でコピーする

def test_scalar_line():
    out = build(DET, {"type": "scalar", "value": "-2", "latex": "-2"})
    assert out == r"\operatorname{det} ( \text{M1} ) = -2"


def test_matrix_line():
    out = build([{"type": "matrix", "content": "M1", "matrixId": "1"}],
                {"type": "matrix", "values": [["1"]], "latex": r"\begin{bmatrix}1\end{bmatrix}"})
    assert out == r"\text{M1} = \begin{bmatrix}1\end{bmatrix}"


def test_lu_lines():
    out = build(fn("LU"), {"type": "LU", "L": [["1"]], "U": [["2"]], "LLatex": "LL", "ULatex": "UU"})
    assert out.split("\n") == [r"\operatorname{LU} ( \text{M1} )", "L = LL", "U = UU"]


def test_error_returns_null():
    assert build(DET, {"type": "error", "code": "X", "message": "m"}) is None


def test_button_wired():
    js = read("static/js/calc/displayResult.js")
    assert "copy-latex-btn" in js and "navigator.clipboard.writeText" in js
    assert 'aria-label", "LaTeX をコピー"' in js or 'aria-label="LaTeX をコピー"' in js \
        or "LaTeX をコピー" in js
