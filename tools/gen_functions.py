"""function_registry.py から、ボタン・予約名・説明を各ファイルへ書き出す。

使い方:
  python tools/gen_functions.py            書き出す
  python tools/gen_functions.py --check    今のファイルと同じなら 0、違えば 1（ファイルは変えない）
  python tools/gen_functions.py --root DIR DIR/function_registry.py を読み、DIR の下を書き換える
"""
import argparse
import html
import importlib.util
import keyword
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def load_registry(root):
    path = root / "function_registry.py"
    spec = importlib.util.spec_from_file_location("_gen_function_registry", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tabs(reg):
    """タブを最初に出てきた順に、行ごとのボタンへまとめる。"""
    tabs = {}
    for f in reg.FUNCTIONS:
        tabs.setdefault(f["tab"], {}).setdefault(f["row"], []).append(f)
    return tabs


def render_index(reg):
    e = html.escape
    out = []
    for tab, rows in _tabs(reg).items():
        out.append(f'        <div class="operator-tab-panel" data-panel="{e(tab)}" role="tabpanel">')
        # 小見出し（group）ごとにまとめる。group の無い項目は今までどおり行だけ
        # 小見出しの無い項目は、同じ row 番号の小見出しがあればそこへ入れる
        # （op-row の通し番号が row と一致し続けるように）
        row_group = {}
        for row in sorted(rows):
            for f in rows[row]:
                if f.get("group") is not None:
                    row_group.setdefault(row, f["group"])
        sections = {}
        for row in sorted(rows):
            for f in rows[row]:
                g = f.get("group")
                if g is None:
                    g = row_group.get(row)
                sections.setdefault(g, {}).setdefault(row, []).append(f)
        for group, grows in sections.items():
            ind = "          "
            if group is not None:
                out.append(f'          <div class="op-group" role="group" aria-label="{e(group)}">')
                out.append(f'            <div class="op-group-title">{e(group)}</div>')
                ind = "            "
            for row in sorted(grows):
                out.append(f'{ind}<div class="op-row">')
                for f in grows[row]:
                    extra = ""
                    if f.get("example"):
                        extra += f' data-example="{e(f["example"])}"'
                    if f.get("returns"):
                        extra += f' data-returns="{e(f["returns"])}"'
                    out.append(
                        f'{ind}  <button type="button" class="op-btn {e(f["cls"])}" '
                        f'title="{e(f["title"])}" data-op="{e(f["name"])}"{extra}>{e(f["label"])}</button>'
                    )
                out.append(f"{ind}</div>")
            if group is not None:
                out.append("          </div>")
        out.append("        </div>")
    return out


def render_symbol_js(reg):
    items = [f'"{n}",' for n in reg.reserved_list() + list(keyword.kwlist)]
    return ["  " + " ".join(items[i:i + 8]) for i in range(0, len(items), 8)]


def render_help(reg):
    out, seen = [], set()
    for f in reg.FUNCTIONS:
        key = (f["label"], f["help"])
        if key in seen:
            continue
        seen.add(key)
        out.append(f'  <li><code>{html.escape(f["label"])}</code>：{f["help"]}</li>')
    return out


def render_project(reg):
    return [" ".join(f"`{n}`" for n in reg.reserved_list())]


def _marks(kind, comment):
    if comment == "html":
        return (f"<!-- BEGIN GENERATED: {kind} (tools/gen_functions.py) -->",
                f"<!-- END GENERATED: {kind} -->")
    return (f"// BEGIN GENERATED: {kind} (tools/gen_functions.py)",
            f"// END GENERATED: {kind}")


# (相対パス, 目印の名前, コメントの形, 描画関数)
TARGETS = [
    ("templates/index.html", "functions", "html", render_index),
    ("static/js/expr/symbolName.js", "reserved", "js", render_symbol_js),
    ("static/help.html", "help", "html", render_help),
    ("PROJECT.md", "reserved", "html", render_project),
]


def replace_block(text, kind, comment, lines, rel):
    begin, end = _marks(kind, comment)
    pat = re.compile(
        r"(?P<b>^[ \t]*" + re.escape(begin) + r"[ \t]*\r?\n)(?P<body>.*?)(?P<e>^[ \t]*"
        + re.escape(end) + r"[ \t]*(?=\r?$))",
        re.S | re.M,
    )
    m = pat.search(text)
    if not m:
        raise SystemExit(f"{rel}: 目印 {begin!r} と {end!r} が見つかりません")
    nl = "\r\n" if "\r\n" in m.group("b") else "\n"
    body = "".join(l + nl for l in lines)
    return text[:m.start("body")] + body + text[m.start("e"):]


def generate(root):
    reg = load_registry(root)
    result = {}
    for rel, kind, comment, render in TARGETS:
        text = (root / rel).read_bytes().decode("utf-8")
        result[rel] = replace_block(text, kind, comment, render(reg), rel)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        result = generate(root)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 1
    changed = [rel for rel, new in result.items()
               if (root / rel).read_bytes().decode("utf-8") != new]
    if args.check:
        if changed:
            print("生成した結果が今のファイルと違います: " + ", ".join(changed))
            return 1
        print("問題なし")
        return 0
    for rel in changed:
        (root / rel).write_bytes(result[rel].encode("utf-8"))
        print(f"書き出し: {rel}")
    if not changed:
        print("変更なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
