import re
from pathlib import Path


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


def display_js():
    return (_root() / "static" / "js" / "calc" / "displayResult.js").read_text(encoding="utf-8")


def case_block(name):
    """switch の case "name": から次の case / default までの本文を返す。"""
    js = display_js()
    start = js.index(f'case "{name}":')
    rest = js[start + len(f'case "{name}":'):]
    m = re.search(r'\n\s*(case "[^"]+":|default:)', rest)
    return rest[: m.start()] if m else rest


def test_basis_has_equation_line():
    block = case_block("basis")
    assert "appendEquation(body, tokens" in block


def test_equation_uses_equals_suffix():
    block = case_block("basis")
    assert re.search(r'appendEquation\(body,\s*tokens,\s*\{[^}]*suffix:\s*"="', block)
