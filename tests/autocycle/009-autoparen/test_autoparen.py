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

_PRELUDE = """
import { pathToFileURL } from 'node:url';
const { TokenManager } = await import(pathToFileURL(process.argv[process.argv.length - 1]).href);
function make(tokens = [], cursor = null, draft = null) {
  const tm = Object.create(TokenManager.prototype);
  Object.assign(tm, {
    tokens: tokens.map(([content, type]) => ({ content, type, matrixId: null })),
    cursorIndex: cursor ?? tokens.length, literalDraft: draft, draftUnclosed: false, bar: null,
  });
  tm.renderAll = () => {};
  return tm;
}
function dump(tm) {
  return { tokens: tm.tokens.map((t) => [t.content, t.type]), cursor: tm.cursorIndex };
}
"""


def run_js(body):
    """TokenManager を DOM なしで動かし、最後に out に入れた値を返す。"""
    script = _PRELUDE + body + "\nconsole.log(JSON.stringify(out));"
    js_path = _root() / "static" / "js" / "expr" / "tokenManager.js"
    r = subprocess.run([NODE, "--input-type=module", "-", str(js_path)], input=script,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_operation_func_adds_paren():
    out = run_js("const tm = make(); tm.insertFromPad('det', 'operation-func'); const out = dump(tm);")
    assert out == {"tokens": [["det", "operation-func"], ["(", "paren"]], "cursor": 2}


def test_analysis_func_adds_paren():
    out = run_js("const tm = make(); tm.insertFromPad('solve', 'analysis-func'); const out = dump(tm);")
    assert out == {"tokens": [["solve", "analysis-func"], ["(", "paren"]], "cursor": 2}


@pytest.mark.keep
def test_binary_op_unchanged():
    out = run_js("const tm = make(); tm.insertFromPad('+', 'binary-op'); const out = dump(tm);")
    assert out == {"tokens": [["+", "binary-op"]], "cursor": 1}


@pytest.mark.keep
def test_paren_button_unchanged():
    out = run_js("const tm = make(); tm.insertFromPad('(', 'paren'); const out = dump(tm);")
    assert out == {"tokens": [["(", "paren"]], "cursor": 1}


def test_backspace_removes_func_and_paren():
    out = run_js("const tm = make(); tm.insertFromPad('det', 'operation-func'); const before = tm.tokens.length; tm.deletePrevToken(); const out = {...dump(tm), before};")
    assert out == {"tokens": [], "cursor": 0, "before": 2}


def test_help_mentions_auto_paren():
    help_html = (_root() / "static" / "help.html").read_text(encoding="utf-8")
    assert "関数ボタンを押すと「(」も自動で入ります" in help_html
