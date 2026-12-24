import re
from pathlib import Path

import pytest


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


def display_js():
    return (_root() / "static" / "js" / "calc" / "displayResult.js").read_text(encoding="utf-8")


def case_block(name):
    js = display_js()
    start = js.index(f'case "{name}":')
    rest = js[start + len(f'case "{name}":'):]
    m = re.search(r'\n\s*(case "[^"]+":|default:)', rest)
    return rest[: m.start()] if m else rest


def error_code_path():
    """case "error" と、そこから呼ばれる関数（同じファイル内）の本文をつないだもの。"""
    js = display_js()
    block = case_block("error")
    called = set(re.findall(r"\b([A-Za-z_]\w*)\(", block))
    bodies = [block]
    for name in called:
        m = re.search(rf"\nfunction {name}\([^)]*\)\s*\{{(.*?)\n\}}", js, re.S)
        if m:
            bodies.append(m.group(1))
    return "\n".join(bodies)


# ---- 012-errlatex: エラーの式も KaTeX で描く

def test_error_uses_latex_of_tokens():
    path = error_code_path()
    assert "tokensToLatex(" in path or "appendEquation(" in path, \
        "エラーの式を tokensToLatex（または appendEquation）で描いていません"


def test_error_renders_with_katex():
    path = error_code_path()
    assert "renderKatex(" in path or "appendEquation(" in path or "appendLatexOrText(" in path


@pytest.mark.keep
def test_error_still_marks_class_and_code():
    block = case_block("error")
    assert 'classList.add("error")' in block
    assert "item.code" in block
