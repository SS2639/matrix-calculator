import { SYMBOL_NAME_MAX_CHARS } from "../constants.js";

export { SYMBOL_NAME_MAX_CHARS };

const SYMBOL_NAME_RE = new RegExp(
  `^[A-Za-z][A-Za-z0-9_]{0,${SYMBOL_NAME_MAX_CHARS - 1}}$`
);
const NUMERIC_NAME_RE = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

// 予約名は function_registry.py から tools/gen_functions.py が書き出す（手で直さない）
const RESERVED_SYMBOL_NAMES = new Set([
  // BEGIN GENERATED: reserved (tools/gen_functions.py)
  "Matrix", "sqrt", "exp", "log", "abs", "sin", "cos", "tan",
  "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh", "acosh",
  "atanh", "det", "tr", "norm", "t", "H", "inv", "LU",
  "QR", "SVD", "jord", "diag", "eig", "charpoly", "rref", "rank",
  "null", "col", "solve", "lsq", "gauss", "roots", "dsolve", "grad",
  "div", "rot", "laplacian", "E", "Float", "Integer", "Rational", "cross",
  "dot", "i", "pi", "False", "None", "True", "and", "as",
  "assert", "async", "await", "break", "class", "continue", "def", "del",
  "elif", "else", "except", "finally", "for", "from", "global", "if",
  "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass",
  "raise", "return", "try", "while", "with", "yield",
  // END GENERATED: reserved
]);

const SYMBOL_NAME_NUMERIC_MESSAGE = "独立変数名に数値は使えません";
export const SYMBOL_NAME_INVALID_MESSAGE = "この名前は使えません";
const SYMBOL_NAME_DUPLICATE_MESSAGE = "同じ名前の独立変数があります";

/**
 * 独立変数名をサーバと同じ規則で分類する。空文字は呼び出し側で扱う。
 * @param {string} name 前後の空白を除いた名前
 * @param {Set<string>} takenNames 他ブロックの確定済み名前
 */
export function classifySymbolName(name, takenNames) {
  if (NUMERIC_NAME_RE.test(name)) {
    return { ok: false, message: SYMBOL_NAME_NUMERIC_MESSAGE };
  }
  if (
    name.startsWith("__")
    || RESERVED_SYMBOL_NAMES.has(name)
    || !SYMBOL_NAME_RE.test(name)
  ) {
    return { ok: false, message: SYMBOL_NAME_INVALID_MESSAGE };
  }
  if (takenNames.has(name)) {
    return { ok: false, message: SYMBOL_NAME_DUPLICATE_MESSAGE };
  }
  return { ok: true, name };
}
