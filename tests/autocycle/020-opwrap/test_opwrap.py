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


_LAYOUT_JS = """() => {
  const bad = [];
  for (const e of document.querySelectorAll('.operator-tab-panel.is-active .op-btn')) {
    if (e.offsetParent) e.scrollIntoView({block: 'center', inline: 'nearest'});
    const pad = document.querySelector('.operator-pad').getBoundingClientRect();
    const r = e.getBoundingClientRect();
    const name = e.dataset.op;
    if (r.width === 0 || r.height === 0) { bad.push(name + ': 見えない'); continue; }
    if (e.scrollWidth > e.clientWidth + 1) bad.push(name + ': 文字が切れている');
    if (r.left < pad.left - 1 || r.right > pad.right + 1) bad.push(name + ': 演算パッドの枠の外');
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!hit || !e.contains(hit)) bad.push(name + ': ほかの要素に隠れている');
  }
  return bad;
}"""


def layout_problems(page):
    """すべてのタブを順に開き、崩れているボタンを「タブ / data-op: 理由」で返す。"""
    out = []
    for tab in tab_ids(page):
        open_tab(page, tab)
        out += [f"{tab} / {p}" for p in page.evaluate(_LAYOUT_JS)]
    return out


# ---- 020-opwrap: 演算ボタンが枠の外に出ない・文字が切れない

_SIZE_JS = """() => [...document.querySelectorAll('.operator-tab-panel.is-active .op-btn')]
  .filter(e => e.offsetParent)
  .map(e => { const r = e.getBoundingClientRect();
              return [e.dataset.op, Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10]; })"""


def button_sizes(page):
    """すべてのタブのボタンの (タブ, data-op, 幅, 高さ)。"""
    out = []
    for tab in tab_ids(page):
        open_tab(page, tab)
        out += [(tab, *s) for s in page.evaluate(_SIZE_JS)]
    return out


@needs_browser
@pytest.mark.parametrize("width", [960, 1025])
def test_opwrap_no_broken_buttons(browser, width):
    page = open_app(browser, width)
    assert layout_problems(page) == []


@needs_browser
@pytest.mark.keep
def test_opwrap_no_broken_buttons_at_1280(browser):
    page = open_app(browser, 1280)
    assert layout_problems(page) == []


@needs_browser
@pytest.mark.parametrize("width", [900])
def test_opwrap_buttons_keep_size_when_narrow(browser, width):
    page = open_app(browser, width)
    small = [(t, op, w, h) for t, op, w, h in button_sizes(page) if w < 59.5 or abs(h - 50) > 0.5]
    assert small == []


@needs_browser
@pytest.mark.keep
def test_opwrap_button_size_unchanged_at_1280(browser):
    page = open_app(browser, 1280)
    sizes = button_sizes(page)
    assert sizes, "ボタンが見つかりません"
    assert [s for s in sizes if s[2] < 59.5 or abs(s[3] - 50) > 0.5] == []


@needs_browser
@pytest.mark.keep
def test_opwrap_click_still_inserts(browser):
    page = open_app(browser, 1280)
    open_tab(page, "matrix")
    page.click('[data-op="det"]')
    assert page.inner_text(".expression-bar").split() == ["det", "("]
