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
    # 計算させたテストのあと、アプリの計算用の子プロセスを止める（残ると採点の一時フォルダを消せない）
    import app as app_module
    ex = getattr(app_module, "CALC_EXECUTOR", None)
    if ex is not None:
        ex.shutdown(wait=True, cancel_futures=True)
        app_module.CALC_EXECUTOR = None


def open_app(browser, width=1280, height=900):
    """アプリのトップを幅 width で開いた page を返す（毎回まっさらな状態）。"""
    import app as app_module
    from urllib.parse import urlsplit
    client = app_module.app.test_client()
    page = browser.new_context(viewport={"width": width, "height": height}).new_page()
    page.set_default_timeout(5000)   # ボタンが無いときに 30 秒ずつ待たない（採点の制限時間を守る）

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



# ---- 027 の補助: 式を組み立てて、サーバーへ送られたトークンを見る

def watch_requests(page):
    """/parse_tokens に送られたトークンの一覧（送るたびに 1 件ずつ増える）。"""
    sent = []

    def on_request(req):
        if "parse_tokens" in req.url and req.method == "POST":
            try:
                sent.append(json.loads(req.post_data or "{}").get("tokens", []))
            except ValueError:
                sent.append([])
    page.on("request", on_request)
    return sent


def matrix_token(page):
    """最初の行列ブロックの「式に入れる」ボタンを押す（M1 が式に入る）。"""
    page.locator("[data-matrix-id]").first.locator(".token-btn").first.click()


def results(page):
    return page.locator(".result-log .result-group").count()


def wait_results(page, n, timeout=15000):
    page.wait_for_function(f"document.querySelectorAll('.result-log .result-group').length >= {n}", timeout=timeout)


def bar_types(page):
    return page.eval_on_selector_all(
        ".expression-bar .token", "els => els.map(e => [...e.classList].filter(c => c !== 'token'))")


def click_op(page, op, tab="arithmetic"):
    open_tab(page, tab)
    page.click(f'.op-btn[data-op="{op}"]')


# ---- 027-calcbtn: 計算ボタンの独立と「=」「,」のボタン（GOAL.md の約束を確かめる）

def test_equals_and_comma_buttons_in_arithmetic():
    ops = [b.get("data-op") for b in html_elements("templates/index.html", "button", "op-btn")]
    assert ops.count("=") == 1 and ops.count(",") == 1


@needs_browser
def test_calc_button_place_and_label(browser):
    page = open_app(browser)
    assert page.locator(".calc-btn").count() == 1
    assert page.locator(".expression-actions .calc-btn").count() == 1
    assert page.locator(".operator-pad .calc-btn").count() == 0
    btn = page.locator(".calc-btn")
    assert btn.inner_text().strip() == "計算" and btn.get_attribute("aria-label") == "計算"


@needs_browser
def test_calc_button_visible_on_every_tab(browser):
    page = open_app(browser)
    for tab in tab_ids(page):
        open_tab(page, tab)
        assert page.is_visible(".calc-btn"), tab


@needs_browser
def test_equals_button_inserts_token(browser):
    page = open_app(browser)
    sent = watch_requests(page)
    matrix_token(page)
    click_op(page, "=")
    matrix_token(page)
    assert ["equals"] in bar_types(page)
    page.click(".calc-btn")
    wait_results(page, 1)
    assert {"type": "equals", "content": "="} in [{"type": t.get("type"), "content": t.get("content")} for t in sent[-1]]
    # 027 の時点ではエラー、028 からは検算の結果になる。どちらでも結果ログに 1 件出ればよい（画面が止まらない）
    assert page.locator(".result-log .result-group").count() == 1


@needs_browser
def test_comma_button_inserts_token(browser):
    page = open_app(browser)
    sent = watch_requests(page)
    matrix_token(page)
    click_op(page, ",")
    matrix_token(page)
    page.click(".calc-btn")
    wait_results(page, 1)
    assert {"type": "comma", "content": ","} in [{"type": t.get("type"), "content": t.get("content")} for t in sent[-1]]


@needs_browser
def test_enter_runs_calc(browser):
    page = open_app(browser)
    click_op(page, "det", "matrix")
    matrix_token(page)
    click_op(page, ")")
    page.focus(".expression-bar")
    page.keyboard.press("Enter")
    wait_results(page, 1)
    assert page.locator(".result-log .result-group.error").count() == 0


@needs_browser
def test_enter_commits_draft_then_calcs(browser):
    page = open_app(browser)
    sent = watch_requests(page)
    page.focus(".expression-bar")
    page.keyboard.press("v")
    page.keyboard.type("12")
    page.keyboard.press("Enter")
    wait_results(page, 1)
    assert [t.get("content") for t in sent[-1]] == ["12"]


@needs_browser
def test_equals_key_inserts_token_without_calc(browser):
    page = open_app(browser)
    sent = watch_requests(page)
    matrix_token(page)
    page.focus(".expression-bar")
    page.keyboard.press("=")
    page.wait_for_timeout(800)
    assert ["equals"] in bar_types(page)
    assert sent == [] and results(page) == 0


@needs_node
def test_tokens_to_latex_equals_comma():
    tokens = [{"type": "scalar", "content": "1"}, {"type": "equals", "content": "="},
              {"type": "scalar", "content": "1"}, {"type": "comma", "content": ","},
              {"type": "scalar", "content": "2"}]
    out = call_js("static/js/expr/exprLatex.js", "tokensToLatex", tokens, [])
    assert isinstance(out, str) and "=" in out and "," in out, out
    assert out.index("=") < out.index(","), out


def test_help_explains_calc_and_equals():
    h = read("static/help.html")
    assert "Enterは未対応" not in h
    assert "Enter" in h and "計算" in h


@needs_browser
@pytest.mark.keep
def test_det_result_still_shown(browser):
    page = open_app(browser)
    click_op(page, "det", "matrix")
    matrix_token(page)
    click_op(page, ")")
    page.click(".calc-btn")
    wait_results(page, 1)
    assert page.locator(".result-log .result-group.error").count() == 0
