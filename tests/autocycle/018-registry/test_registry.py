# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない）
import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest


def _root():
    for d in Path(__file__).resolve().parents:
        if (d / "expr_calc.py").exists():
            return d
    raise RuntimeError("expr_calc.py が見つかりません")


def read(rel, root=None):
    return ((root or _root()) / rel).read_text(encoding="utf-8")


def registry():
    sys.path.insert(0, str(_root()))
    import importlib
    import function_registry
    return importlib.reload(function_registry)


class _Panels(HTMLParser):
    """タブごとのボタン（data-op, 表示, class, title, 行番号）を集める。"""
    def __init__(self):
        super().__init__()
        self.panel, self.row, self.depth, self.btn = None, -1, 0, None
        self.panels = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "div" and "operator-tab-panel" in cls:
            self.panel, self.row = a.get("data-panel"), -1
            self.panels[self.panel] = []
        elif tag == "div" and "op-row" in cls and self.panel:
            self.row += 1
        elif tag == "button" and "op-btn" in cls and self.panel:
            kind = next(c for c in cls if c != "op-btn")
            self.btn = {"name": a.get("data-op"), "cls": kind, "title": a.get("title"),
                        "row": self.row, "label": ""}
            self.panels[self.panel].append(self.btn)

    def handle_data(self, data):
        if self.btn is not None:
            self.btn["label"] += data.strip()

    def handle_endtag(self, tag):
        if tag == "button":
            self.btn = None


def panels(root=None):
    p = _Panels()
    p.feed(read("templates/index.html", root))
    return p.panels


def run_gen(*args, root=None):
    gen = (root or _root()) / "tools" / "gen_functions.py"
    assert gen.exists(), "tools/gen_functions.py がありません"
    return subprocess.run([sys.executable, str(gen), *args], capture_output=True, text=True,
                          encoding="utf-8", cwd=str(root or _root()), timeout=120)


NODE = shutil.which("node")


def js_reserved_ok(names):
    """symbolName.js の classifySymbolName で、各名前が使えるか（ok）を返す。"""
    js = _root() / "static" / "js" / "expr" / "symbolName.js"
    runner = Path(__file__).with_name(f"_sym_runner_{Path(__file__).stem}.mjs")
    runner.write_text(
        "import { pathToFileURL } from 'node:url';\n"
        "const m = await import(pathToFileURL(process.argv[process.argv.length - 1]).href);\n"
        "const names = JSON.parse(await new Promise(r => { let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));\n"
        "console.log(JSON.stringify(Object.fromEntries(names.map(n => [n, m.classifySymbolName(n, new Set()).ok]))));\n",
        encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(runner), str(js)], input=json.dumps(sorted(names)),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        runner.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def project_reserved(root=None):
    line = next(l for l in read("PROJECT.md", root).splitlines() if l.startswith("`Matrix`"))
    return set(re.findall(r"`([^`]+)`", line))


# 今（018 より前）の予約名。018 のあとも同じ集合であること
CURRENT_RESERVED = {
    "Matrix", "rref", "det", "inv", "t", "H", "tr", "eig", "QR", "jord",
    "norm", "LU", "SVD", "rank", "solve", "charpoly", "diag", "null", "col",
    "sqrt", "exp", "log", "abs", "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "pi", "E", "i",
    "dot", "cross", "grad", "div", "rot", "laplacian", "Integer", "Float", "Rational",
}


# ---- 018-registry: 関数の一覧を 1 か所にまとめ、ボタン・予約名・説明を生成する

def test_registry_matches_buttons():
    reg = registry()
    got = {tab: btns for tab, btns in panels().items() if tab != "arithmetic"}
    want = {}
    for f in reg.FUNCTIONS:
        want.setdefault(f["tab"], []).append(
            {"name": f["name"], "cls": f["cls"], "title": f["title"], "row": f["row"], "label": f["label"]})
    assert got == want


def test_reserved_names_unchanged():
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    reg = registry()
    names = reg.reserved_names()
    assert CURRENT_RESERVED <= names
    assert names - CURRENT_RESERVED <= {f["name"] for f in reg.FUNCTIONS}


def test_server_uses_registry():
    from expr_calc import _RESERVED_SYMBOL_NAMES
    assert set(_RESERVED_SYMBOL_NAMES) == registry().reserved_names()


def test_project_md_lists_all_reserved():
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    assert CURRENT_RESERVED <= project_reserved()
    assert project_reserved() == registry().reserved_names()


def test_generated_files_in_sync():
    r = run_gen("--check")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.keep
def test_button_count_and_titles_unchanged():
    btns = [b for tab in panels().values() for b in tab]
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    old = CURRENT_RESERVED | {"+", "-", "*", "/", "**", "val", "(", ")"} | {"·", "×"}
    assert len([b for b in btns if b["name"] in old]) == 49
    assert next(b for b in btns if b["name"] == "charpoly")["title"] == "特性多項式"
