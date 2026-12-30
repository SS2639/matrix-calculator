import { SYMBOL_COUNT_MAX } from "../constants.js";
import { classifySymbolName, SYMBOL_NAME_INVALID_MESSAGE } from "../expr/symbolName.js";

/** 改行、空白、カンマ。この3つは名前の途中には残さない。欄の文字はそのまま残す。 */
const NAME_SEPARATOR = /[,\s]+/;
const DEFAULT_TEXT = "x, y, z";

const FUNCTION_DECL = /^([^()]*)\(([^()]*)\)$/;

/**
 * 欄の文字を読む（DOM を使わない）。
 * @param {string} text
 * @returns {{ symbols: Record<string, object>, errors: { name: string, message: string }[] }}
 */
export function parseVariableText(text) {
  const symbols = {};
  const errors = [];
  const taken = new Set();
  let validCount = 0;
  const parts = String(text ?? "").split(NAME_SEPARATOR).filter((part) => part !== "");
  for (const part of parts) {
    const decl = FUNCTION_DECL.exec(part);
    let verdict;
    let variable = null;
    if (decl) {
      const named = classifySymbolName(decl[1], taken);
      const varVerdict = classifySymbolName(decl[2], new Set());
      if (!varVerdict.ok || decl[1] === decl[2]) {
        verdict = { ok: false, message: SYMBOL_NAME_INVALID_MESSAGE };
      } else if (!named.ok) {
        verdict = named.message === SYMBOL_NAME_INVALID_MESSAGE || /数値/.test(named.message)
          ? { ok: false, message: SYMBOL_NAME_INVALID_MESSAGE }
          : named;
      } else {
        verdict = named;
        variable = varVerdict.name;
      }
    } else {
      verdict = classifySymbolName(part, taken);
    }
    if (!verdict.ok) {
      errors.push({ name: part, message: verdict.message });
      continue;
    }
    if (validCount >= SYMBOL_COUNT_MAX) {
      errors.push({
        name: part,
        message: `独立変数の数が上限を超えています（最大 ${SYMBOL_COUNT_MAX}）`,
      });
      continue;
    }
    taken.add(verdict.name);
    validCount += 1;
    symbols[verdict.name] = variable == null
      ? { kind: "scalar" }
      : { kind: "function", of: variable };
  }
  return { symbols, errors };
}

/**
 * 独立変数欄。テキストを区切って、有効な名前だけを symbols にする。
 * @param {{ container: HTMLElement | null }} options
 */
export function createVariableField({ container }) {
  const label = document.createElement("div");
  label.className = "variable-label";
  label.textContent = "独立変数";

  const input = document.createElement("textarea");
  input.className = "variable-input";
  input.rows = 4;
  input.value = DEFAULT_TEXT;
  input.setAttribute("aria-label", "独立変数");
  input.setAttribute("autocomplete", "off");
  input.setAttribute("spellcheck", "false");
  input.setAttribute("autocapitalize", "none");

  const errors = document.createElement("div");
  errors.className = "variable-errors";
  errors.setAttribute("aria-live", "polite");

  container?.append(label, input, errors);

  function renderErrors() {
    errors.replaceChildren();
    for (const item of parseVariableText(input.value).errors) {
      const line = document.createElement("p");
      line.className = "variable-error";
      line.textContent = `${item.name}: ${item.message}`;
      errors.append(line);
    }
  }

  input.addEventListener("input", (event) => {
    if (event.isComposing) return;
    renderErrors();
  });
  input.addEventListener("compositionend", () => {
    renderErrors();
  });

  renderErrors();

  return {
    getText: () => input.value,
    setText(text) {
      input.value = String(text ?? "");
      renderErrors();
    },
    onChange(handler) {
      input.addEventListener("input", handler);
    },
    buildSymbols() {
      return parseVariableText(input.value).symbols;
    },
  };
}
