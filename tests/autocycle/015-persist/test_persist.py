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

RUNNER = r"""
import { pathToFileURL } from 'node:url';
import { existsSync } from 'node:fs';
const file = process.argv[process.argv.length - 1];
if (!existsSync(file)) { console.log(JSON.stringify({missing: true})); process.exit(0); }
const m = await import(pathToFileURL(file).href);
const input = JSON.parse(await new Promise(r => { let s=''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => r(s)); }));
function makeStorage(initial, broken) {
  const data = new Map(Object.entries(initial || {}));
  const fail = () => { throw new Error('storage disabled'); };
  return {
    data,
    getItem: broken ? fail : (k) => (data.has(k) ? data.get(k) : null),
    setItem: broken ? fail : (k, v) => { data.set(k, String(v)); },
    removeItem: broken ? fail : (k) => { data.delete(k); },
  };
}
const out = {};
for (const step of input.steps) {
  const st = makeStorage(step.initial, step.broken);
  if (step.op === 'consts') { out[step.id] = {key: m.STORAGE_KEY, max: m.MAX_SAVED_RESULTS}; continue; }
  try {
    if (step.op === 'roundtrip') {
      const ok = m.saveState(st, step.state);
      out[step.id] = {ok, loaded: m.loadState(st), raw: st.data.get(m.STORAGE_KEY) ?? null};
    } else if (step.op === 'save') {
      out[step.id] = {ok: m.saveState(st, step.state), raw: st.data.get(m.STORAGE_KEY) ?? null};
    } else if (step.op === 'load') {
      out[step.id] = {loaded: m.loadState(st)};
    } else if (step.op === 'clear') {
      m.saveState(st, step.state);
      m.clearState(st);
      out[step.id] = {loaded: m.loadState(st)};
    }
  } catch (e) { out[step.id] = {threw: String(e)}; }
}
console.log(JSON.stringify(out));
"""


def run(steps):
    js = _root() / "static" / "js" / "workspace" / "persist.js"
    path = Path(__file__).with_name(f"_persist_runner_{Path(__file__).stem}.mjs")
    path.write_text(RUNNER, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(path), str(js)], input=json.dumps({"steps": steps}),
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    finally:
        path.unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert not res.get("missing"), "static/js/workspace/persist.js がありません"
    return res


KEY = "matrixCalc.workspace.v1"


def state(n_results=1):
    return {
        "version": 1,
        "matrices": [{"name": "M1", "values": [["1", "2"], ["3", "4"]]},
                     {"name": "A", "values": [["x"]]}],
        "variables": "x, y",
        "results": [{"tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
                     "result": {"type": "scalar", "value": str(i), "latex": str(i)}}
                    for i in range(n_results)],
    }


def read(rel):
    return (_root() / rel).read_text(encoding="utf-8")


# ---- 015-persist: 行列・独立変数・結果ログをブラウザに保存して戻す

def test_constants():
    res = run([{"id": "c", "op": "consts"}])
    assert res["c"] == {"key": KEY, "max": 50}


def test_roundtrip():
    s = state()
    res = run([{"id": "r", "op": "roundtrip", "state": s}])
    assert res["r"]["ok"] is True
    assert res["r"]["loaded"] == s


def test_load_empty_is_null():
    assert run([{"id": "e", "op": "load"}])["e"]["loaded"] is None


def test_main_wires_persist():
    main = read("static/js/main.js")
    assert "persist.js" in main and "loadState" in main and "saveState" in main
    assert "localStorage" in main or "localStorage" in read("static/js/workspace/persist.js")
