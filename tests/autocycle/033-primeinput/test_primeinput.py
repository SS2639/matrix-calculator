# 変えてはいけない動きを守る回帰テストには @pytest.mark.keep を付ける（実装前に通らなければならない。check_tests が確かめる）
# 書き方の決まり（WORKFLOW の「テストの書き方」）:
#   - 振る舞いを確かめる。JS は GOAL で決めた export を call_js で実際に呼ぶ（ソースの文字を探さない）
#   - HTML は html_elements で要素と属性を見る（正規表現で HTML やコードを探さない）
#   - 期待値（件数など）は、今の版で実際に数えた値を書く
#   - 式バーの動き（TokenManager）のように DOM が要るものは features/009-autoparen のテストを参照
import json
import shutil
import subprocess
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


# ---- 033-primeinput

class _Panels(HTMLParser):
    """各タブ（data-panel）の中のボタン（data-op）を並び順に集める。"""

    def __init__(self):
        super().__init__()
        self.stack, self.panels = [], {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            self.stack.append(a.get("data-panel"))
        panel = next((p for p in reversed(self.stack) if p), None)
        if tag == "button" and panel and a.get("data-op"):
            self.panels.setdefault(panel, []).append(a)

    def handle_endtag(self, tag):
        if tag == "div" and self.stack:
            self.stack.pop()


def panel_buttons(name):
    p = _Panels()
    p.feed(read("templates/index.html"))
    return p.panels.get(name, [])


VF = "static/js/workspace/variableField.js"
SV = "static/js/expr/scalarValidate.js"
FUNC_X = {"kind": "function", "of": "x"}
SC = {"kind": "scalar"}


def watch_payloads(page):
    """/parse_tokens に送られた本文（tokens・symbols）の一覧。"""
    sent = []

    def on_request(req):
        if "parse_tokens" in req.url and req.method == "POST":
            try:
                sent.append(json.loads(req.post_data or "{}"))
            except ValueError:
                sent.append({})
    page.on("request", on_request)
    return sent


def set_variables(page, text):
    page.fill(".variable-input", text)


def press_in_bar(page, *keys):
    page.focus(".expression-bar")
    for k in keys:
        page.keyboard.press(k)


# ---- 独立変数の欄

@needs_node
def test_parse_function_declaration():
    out = call_js(VF, "parseVariableText", "x, y(x), z")
    assert out["symbols"] == {"x": SC, "y": FUNC_X, "z": SC}
    assert list(out["symbols"]) == ["x", "y", "z"]
    assert out["errors"] == []


@needs_node
def test_parse_function_only_does_not_add_x():
    out = call_js(VF, "parseVariableText", "y(x)")
    assert out["symbols"] == {"y": FUNC_X}


@needs_node
def test_parse_duplicate_function_name():
    out = call_js(VF, "parseVariableText", "y, y(x)")
    assert out["symbols"] == {"y": SC}
    assert [e["name"] for e in out["errors"]] == ["y(x)"]
    assert out["errors"][0]["message"] == "同じ名前の独立変数があります"


@needs_node
def test_parse_bad_declarations():
    for text in ("sin(x)", "y(1)", "x(x)", "y(x"):
        out = call_js(VF, "parseVariableText", text)
        assert out["symbols"] == {}, text
        assert [e["name"] for e in out["errors"]] == [text], (text, out)
        assert out["errors"][0]["message"] == "この名前は使えません", (text, out)


@needs_browser
def test_function_sent_to_server(browser):
    page = open_app(browser)
    sent = watch_payloads(page)
    set_variables(page, "x, y(x)")
    press_in_bar(page, "v", "1", "Enter")
    wait_results(page, 1)
    assert sent[-1].get("symbols") == {"x": SC, "y": FUNC_X}
    assert page.locator(".variable-error").count() == 0


# ---- 「′」の入力

def test_prime_button_after_comma():
    ops = [b.get("data-op") for b in panel_buttons("arithmetic")]
    assert ops.count("′") == 1
    assert ops.index("′") == ops.index(",") + 1
    btn = [b for b in panel_buttons("arithmetic") if b.get("data-op") == "′"][0]
    assert "prime-op" in btn.get("class", "").split()


@needs_node
def test_closed_with_primes():
    for text in ("y′′ + y", "y′(0)", "y″", "y'", "y′′′ - 2*y"):
        assert call_js(SV, "isClosedScalarExpr", text) is True, text


@pytest.mark.keep
@needs_node
def test_not_closed_prime_after_non_name():
    for text in ("2′", "(x)′", "′y"):
        assert call_js(SV, "isClosedScalarExpr", text) is False, text


@needs_node
def test_left_side_latex_has_prime():
    out = call_js("static/js/expr/exprLatex.js", "tokensToLatex", [{"type": "scalar", "content": "y′′ + y"}], ["x", "y"])
    assert out, out
    assert "''" in out or "\\prime" in out, out


@needs_browser
def test_quote_key_appends_prime_to_draft(browser):
    page = open_app(browser)
    sent = watch_payloads(page)
    set_variables(page, "x, y(x)")
    press_in_bar(page, "v", "y", "'", "'", "Enter")
    wait_results(page, 1)
    assert [t.get("content") for t in sent[-1]["tokens"]] == ["y′′"]


@needs_browser
def test_prime_button_keeps_draft_open(browser):
    page = open_app(browser)
    sent = watch_payloads(page)
    set_variables(page, "x, y(x)")
    press_in_bar(page, "v", "y")
    click_op(page, "′")
    press_in_bar(page, "+", "1", "Enter")
    wait_results(page, 1)
    # 「′」で確定していれば y′ と + 1 が別のトークンになる
    assert [t.get("content") for t in sent[-1]["tokens"]] == ["y′+1"]


@needs_browser
def test_dsolve_from_bar(browser):
    page = open_app(browser)
    sent = watch_payloads(page)
    set_variables(page, "x, y(x)")
    click_op(page, "dsolve", "equation")
    press_in_bar(page, "v", "y", "'", "'", "+", "y", "=", "v", "0")
    click_op(page, ")")
    page.click(".calc-btn")
    wait_results(page, 1)
    assert page.locator(".result-log .result-group.error").count() == 0
    card = page.locator(".result-log .result-group").first.inner_text()
    assert "一般解" in card and "任意定数" in card, card


# ---- 一般解の表示

DSOLVE_ITEM = {
    "type": "solutions", "equations": ["y'' + y = 0"], "equationsLatex": ["y'' + y = 0"],
    "unknowns": ["y"], "unknownsLatex": ["y"], "status": "infinite",
    "solutions": [{"values": ["C1*sin(x) + C2*cos(x)"], "latex": ["C_{1} \\sin{x} + C_{2} \\cos{x}"], "multiplicity": 1}],
    "free": ["C1", "C2"], "general": None,
}


@needs_node
def test_copy_latex_general_solution():
    out = call_js("static/js/calc/displayResult.js", "buildResultLatex", [], DSOLVE_ITEM, [])
    assert "一般解" in out and "任意定数" in out, out
    assert "自由な未知数" not in out, out


# ---- 変えないもの

@pytest.mark.keep
def test_arithmetic_buttons_kept():
    old = ["+", "-", "*", "/", "**", "val", "(", ")", "=", ","]
    ops = [b.get("data-op") for b in panel_buttons("arithmetic")]
    assert [o for o in ops if o in old] == old


@pytest.mark.keep
@needs_node
def test_copy_latex_solve_infinite_unchanged():
    item = dict(DSOLVE_ITEM, unknowns=["x1", "x2"], unknownsLatex=["x_{1}", "x_{2}"], free=["x2"],
                solutions=[{"values": ["3 - x2", "x2"], "latex": ["3 - x_{2}", "x_{2}"], "multiplicity": 1}])
    out = call_js("static/js/calc/displayResult.js", "buildResultLatex", [], item, [])
    assert "自由な未知数" in out, out


@pytest.mark.keep
@needs_browser
def test_default_variables_sent_as_scalars(browser):
    page = open_app(browser)
    sent = watch_payloads(page)
    press_in_bar(page, "v", "1", "Enter")
    wait_results(page, 1)
    assert sent[-1].get("symbols") == {"x": SC, "y": SC, "z": SC}
