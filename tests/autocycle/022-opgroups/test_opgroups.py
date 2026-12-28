# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
# 書き方の決まり（WORKFLOW の「テストの書き方」）:
#   - 振る舞いを確かめる。JS は GOAL で決めた export を call_js で実際に呼ぶ（ソースの文字を探さない）
#   - HTML は html_elements で要素と属性を見る（正規表現で HTML やコードを探さない）
#   - 期待値（件数など）は、今の版で実際に数えた値を書く
#   - 式バーの動き（TokenManager）のように DOM が要るものは features/009-autoparen のテストを参照
import json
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


def read(rel):
    """アプリのファイルを読む（例: read("templates/index.html")）。"""
    return (_root() / rel).read_text(encoding="utf-8")


NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node が必要です")

_JS_RUNNER = r"""
import { pathToFileURL } from 'node:url';
import { existsSync } from 'node:fs';
const [file, name] = process.argv.slice(-2);
if (!existsSync(file)) { console.log(JSON.stringify({error: 'missing-file'})); process.exit(0); }
const m = await import(pathToFileURL(file).href);
if (typeof m[name] !== 'function') { console.log(JSON.stringify({error: 'missing-export'})); process.exit(0); }
const args = JSON.parse(await new Promise(r => { let s = ''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));
const out = await m[name](...args);
console.log(JSON.stringify({out: out === undefined ? null : out}));
"""


def call_js(rel, name, *args):
    """アプリの JS モジュール rel の export name を node で呼び、戻り値（JSON にできるもの）を返す。
    例: call_js("static/js/calc/displayResult.js", "buildResultLatex", tokens, item, [])
    DOM（document / window）に触れないモジュールと関数にだけ使える。"""
    assert NODE, "node が必要です"
    runner = Path(__file__).with_name(f"_js_runner_{Path(__file__).stem}.mjs")
    runner.write_text(_JS_RUNNER, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(runner), str(_root() / rel), name], input=json.dumps(list(args)),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        runner.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res.get("error") != "missing-file", f"{rel} がありません"
    assert res.get("error") != "missing-export", f"{rel} が {name} を export していません"
    return res["out"]


class _Elements(HTMLParser):
    def __init__(self, tag):
        super().__init__()
        self.tag, self.found = tag, []

    def handle_starttag(self, tag, attrs):
        if tag == self.tag:
            self.found.append(dict(attrs))


def html_elements(rel, tag, cls=None):
    """HTML ファイルの tag 要素の属性（dict）の一覧。cls を渡すとその class を持つものだけ。
    例: html_elements("templates/index.html", "button", "op-btn")"""
    p = _Elements(tag)
    p.feed(read(rel))
    return [a for a in p.found if cls is None or cls in (a.get("class") or "").split()]


def css_text():
    return "\n".join(f.read_text(encoding="utf-8") for f in sorted((_root() / "static").rglob("*.css")))


# ---- ブラウザで画面を開く（playwright。Flask の test_client に通信をつなぐので、ポートは使わない）
try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

needs_browser = pytest.mark.skipif(sync_playwright is None, reason="playwright が必要です")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_app(browser, width=1280, height=900):
    """アプリのトップを幅 width で開いた page を返す（毎回まっさらな状態）。"""
    import app as app_module
    from urllib.parse import urlsplit
    client = app_module.app.test_client()
    page = browser.new_context(viewport={"width": width, "height": height}).new_page()

    def handle(route, request):
        u = urlsplit(request.url)
        path = u.path + (f"?{u.query}" if u.query else "")
        headers = {"Content-Type": request.headers.get("content-type", "")}
        r = client.open(path, method=request.method, data=request.post_data_buffer, headers=headers)
        route.fulfill(status=r.status_code, body=r.get_data(),
                      headers={"content-type": r.headers.get("Content-Type", "")})

    page.route("http://app.test/**", handle)
    page.goto("http://app.test/")
    page.wait_for_selector(".op-tab-btn")
    return page


def tab_ids(page):
    return page.eval_on_selector_all(".op-tab-btn", "els => els.map(e => e.dataset.tab)")


def open_tab(page, tab):
    page.click(f'.op-tab-btn[data-tab="{tab}"]')


class _Pad(HTMLParser):
    """演算パッドを読む: タブ（data-tab, 文字）と、パネルごとのボタン・小見出しのまとまり。
    panels[パネル] = {"ops": [data-op...], "groups": [{"title", "role", "label", "ops"}...]}"""

    VOID = {"input", "br", "img", "meta", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.tabs, self.panels = [], {}
        self.stack = []            # (tag, 役割)
        self.panel = self.group = self.button = self.tab = self.title = None

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        role = None
        if tag == "button" and "op-tab-btn" in cls:
            role, self.tab = "tab", {"id": a.get("data-tab"), "text": ""}
            self.tabs.append(self.tab)
        elif "operator-tab-panel" in cls:
            role, self.panel = "panel", a.get("data-panel")
            self.panels[self.panel] = {"ops": [], "groups": []}
        elif self.panel and "op-group" in cls:
            role = "group"
            self.group = {"title": "", "role": a.get("role"), "label": a.get("aria-label"), "ops": []}
            self.panels[self.panel]["groups"].append(self.group)
        elif self.group is not None and "op-group-title" in cls:
            role, self.title = "title", True
        elif tag == "button" and self.panel and "op-btn" in cls:
            role, self.button = "button", True
            self.panels[self.panel]["ops"].append(a.get("data-op"))
            if self.group is not None:
                self.group["ops"].append(a.get("data-op"))
        self.stack.append((tag, role))

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        while self.stack:
            t, role = self.stack.pop()
            if role:
                setattr(self, {"tab": "tab", "panel": "panel", "group": "group",
                               "title": "title", "button": "button"}[role], None)
            if t == tag:
                break

    def handle_data(self, data):
        if self.tab is not None:
            self.tab["text"] += data.strip()
        if self.title:
            self.group["title"] += data.strip()


def pad():
    p = _Pad()
    p.feed(read("templates/index.html"))
    return p


# ---- 022-opgroups: 「行列操作」タブのボタンを小見出しで分ける

GROUPS = [
    ("基本", ["det", "tr", "norm", "t", "H", "inv"]),
    ("分解", ["LU", "QR", "SVD", "jord", "diag"]),
    ("固有値", ["eig", "charpoly"]),
    ("階数・空間", ["rref", "rank", "null", "col"]),
]


def test_opgroups_matrix_groups():
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    groups = pad().panels["matrix"]["groups"]
    titles = [g["title"] for g in groups]
    assert [t for t in titles if t in dict(GROUPS)] == [t for t, _ in GROUPS]
    for g in groups:
        if g["title"] in dict(GROUPS):
            old = dict(GROUPS)[g["title"]]
            assert [o for o in g["ops"] if o in old] == old, g


def test_opgroups_all_matrix_buttons_in_groups():
    # 元からあるものは変えない。あとの機能で関数が足されるのは許す（I-031）
    m = pad().panels["matrix"]
    assert m["ops"] == [op for g in m["groups"] for op in g["ops"]]
    assert {op for _, ops in GROUPS for op in ops} <= set(m["ops"])


def test_opgroups_accessible_names():
    groups = pad().panels["matrix"]["groups"]
    assert len(groups) >= len(GROUPS)
    for g in groups:
        assert g["role"] == "group", g
        assert g["label"] == g["title"], g


@needs_browser
def test_opgroups_titles_visible(browser):
    page = open_app(browser, 1025)
    open_tab(page, "matrix")
    titles = page.eval_on_selector_all(
        '.operator-tab-panel[data-panel="matrix"] .op-group-title',
        "els => els.filter(e => e.offsetParent).map(e => e.innerText.trim())")
    assert titles == [t for t, _ in GROUPS]


@pytest.mark.keep
def test_opgroups_other_panels_unchanged():
    for name, panel in pad().panels.items():
        if name != "matrix":
            assert panel["groups"] == [], name


@pytest.mark.keep
def test_opgroups_generator_in_sync():
    r = subprocess.run([sys.executable, "tools/gen_functions.py", "--check"], cwd=_root(),
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
