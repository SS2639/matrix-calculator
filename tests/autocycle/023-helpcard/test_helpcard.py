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


# ---- 023-helpcard: 関数ボタンの説明カード

def registry():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_helpcard_registry", _root() / "function_registry.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def by_name():
    out = {}
    for f in registry().FUNCTIONS:
        out.setdefault(f["name"], []).append(f)
    return out


def test_helpcard_registry_has_example_and_returns():
    for f in registry().FUNCTIONS:
        ex, ret = f.get("example"), f.get("returns")
        assert isinstance(ex, str) and ex.strip(), f["name"]
        assert isinstance(ret, str) and ret.strip(), f["name"]
        assert f["label"] in ex, (f["name"], ex)


def test_helpcard_returns_spot_check():
    reg = by_name()
    assert "数" in reg["det"][0]["returns"]
    assert "行列" in reg["inv"][0]["returns"]
    assert "固有値" in reg["eig"][0]["returns"]
    assert "解" in reg["solve"][0]["returns"]


def test_helpcard_buttons_carry_registry_text():
    reg = by_name()
    buttons = [b for b in html_elements("templates/index.html", "button", "op-btn") if b.get("data-op") in reg]
    assert len(buttons) == len(registry().FUNCTIONS)
    for b in buttons:
        pairs = {(f["example"], f["returns"]) for f in reg[b["data-op"]]}
        assert (b.get("data-example"), b.get("data-returns")) in pairs, b


def _visible_cards(page):
    return page.eval_on_selector_all(
        '[role="tooltip"]',
        "els => els.filter(e => { const r = e.getBoundingClientRect();"
        " return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })"
        ".map(e => ({id: e.id, text: e.innerText}))")


def _wait_card(page, timeout=300):
    page.wait_for_function(
        """() => [...document.querySelectorAll('[role="tooltip"]')].some(e => {
             const r = e.getBoundingClientRect();
             return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })""",
        timeout=timeout)
    cards = _visible_cards(page)
    assert len(cards) == 1, cards
    return cards[0]


def _wait_no_card(page, timeout=500):
    page.wait_for_function(
        """() => ![...document.querySelectorAll('[role="tooltip"]')].some(e => {
             const r = e.getBoundingClientRect();
             return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })""",
        timeout=timeout)


@needs_browser
def test_helpcard_hover_shows_card_quickly(browser):
    f = by_name()["charpoly"][0]
    page = open_app(browser, 1280)
    open_tab(page, "matrix")
    page.hover('[data-op="charpoly"]')
    card = _wait_card(page)
    for text in ("特性多項式", f["example"], f["returns"]):
        assert text in card["text"], (text, card)
    page.mouse.move(5, 5)
    _wait_no_card(page)
    open_tab(page, "arithmetic")
    page.hover('[data-op="+"]')
    page.wait_for_timeout(400)
    assert _visible_cards(page) == []


@needs_browser
def test_helpcard_keyboard_focus(browser):
    page = open_app(browser, 1280)
    open_tab(page, "matrix")
    page.focus('[data-op="det"]')
    card = _wait_card(page)
    assert "行列式" in card["text"]
    assert card["id"] and page.get_attribute('[data-op="det"]', "aria-describedby") == card["id"]
    page.keyboard.press("Escape")
    _wait_no_card(page)


@needs_browser
def test_helpcard_no_native_title_double(browser):
    page = open_app(browser, 1280)
    open_tab(page, "matrix")
    page.hover('[data-op="inv"]')
    _wait_card(page)
    assert page.get_attribute('[data-op="inv"]', "title") is None


@needs_browser
def test_helpcard_inside_viewport(browser):
    page = open_app(browser, 1025, 700)
    open_tab(page, "matrix")
    for op in ("inv", "col"):
        page.hover(f'[data-op="{op}"]')
        _wait_card(page)
        box = page.evaluate("""() => { const e = [...document.querySelectorAll('[role="tooltip"]')]
            .find(e => e.getBoundingClientRect().width > 0); const r = e.getBoundingClientRect();
            return [r.left, r.top, r.right, r.bottom, innerWidth, innerHeight]; }""")
        l, t, r, b, w, h = box
        assert l >= 0 and t >= 0 and r <= w and b <= h, (op, box)
        page.mouse.move(5, 5)
        _wait_no_card(page)


@pytest.mark.keep
def test_helpcard_titles_stay_in_html():
    for b in html_elements("templates/index.html", "button", "operation-func"):
        assert b.get("title"), b


@needs_browser
@pytest.mark.keep
def test_helpcard_click_still_inserts(browser):
    page = open_app(browser, 1280)
    open_tab(page, "matrix")
    page.hover('[data-op="det"]')
    page.click('[data-op="det"]')
    assert page.inner_text(".expression-bar").split() == ["det", "("]
