import { SYMBOL_NAME_MAX_CHARS } from "../constants.js";

export { SYMBOL_NAME_MAX_CHARS };

const SYMBOL_NAME_RE = new RegExp(
  `^[A-Za-z][A-Za-z0-9_]{0,${SYMBOL_NAME_MAX_CHARS - 1}}$`
);
const NUMERIC_NAME_RE = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;

const RESERVED_SYMBOL_NAMES = new Set([
  "Matrix", "rref", "det", "inv", "t", "H", "tr", "eig", "QR", "jord",
  "norm", "LU", "SVD", "rank", "solve", "charpoly", "diag", "null", "col",
  "sqrt", "exp", "log", "abs",
  "sin", "cos", "tan", "asin", "acos", "atan",
  "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
  "pi", "E", "i",
  "dot", "cross", "grad", "div", "rot", "laplacian",
  "Integer", "Float", "Rational",
  "False", "None", "True", "and", "as", "assert", "async", "await", "break",
  "class", "continue", "def", "del", "elif", "else", "except", "finally", "for",
  "from", "global", "if", "import", "in", "is", "lambda", "nonlocal", "not",
  "or", "pass", "raise", "return", "try", "while", "with", "yield",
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
