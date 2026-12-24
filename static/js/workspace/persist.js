/** 作業内容（行列・独立変数・結果ログ）の保存と復元。DOM を使わない。 */

export const STORAGE_KEY = "matrixCalc.workspace.v1";
export const MAX_SAVED_RESULTS = 50;

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

function isValidState(s) {
  if (!isObject(s) || s.version !== 1) return false;
  if (typeof s.variables !== "string") return false;
  if (!Array.isArray(s.matrices) || !Array.isArray(s.results)) return false;
  const matricesOk = s.matrices.every(
    (m) =>
      isObject(m) &&
      typeof m.name === "string" &&
      Array.isArray(m.values) &&
      m.values.every((row) => Array.isArray(row) && row.every((c) => typeof c === "string"))
  );
  if (!matricesOk) return false;
  return s.results.every((r) => isObject(r) && Array.isArray(r.tokens) && isObject(r.result));
}

/** 保存する。成功なら true、失敗しても例外は投げず false。 */
export function saveState(storage, state) {
  try {
    const results = Array.isArray(state?.results)
      ? state.results.slice(0, MAX_SAVED_RESULTS)
      : [];
    storage.setItem(STORAGE_KEY, JSON.stringify({ ...state, results }));
    return true;
  } catch {
    return false;
  }
}

/** 読み込む。無い・壊れている・形が違うときは null。 */
export function loadState(storage) {
  try {
    const raw = storage.getItem(STORAGE_KEY);
    if (raw === null || raw === undefined) return null;
    const parsed = JSON.parse(raw);
    return isValidState(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function clearState(storage) {
  try {
    storage.removeItem(STORAGE_KEY);
  } catch {
    /* 何もしない */
  }
}
