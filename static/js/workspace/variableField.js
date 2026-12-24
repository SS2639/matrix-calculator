import { SYMBOL_COUNT_MAX } from "../constants.js";
import { classifySymbolName } from "../expr/symbolName.js";

/** 改行、空白、カンマ。この3つは名前の途中には残さない。欄の文字はそのまま残す。 */
const NAME_SEPARATOR = /[,\s]+/;
const DEFAULT_TEXT = "x, y, z";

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

  function namesIn(text) {
    return String(text ?? "").split(NAME_SEPARATOR).filter((part) => part !== "");
  }

  function classifyAll() {
    /** @type {Set<string>} */
    const taken = new Set();
    let validCount = 0;
    return namesIn(input.value).map((name) => {
      const verdict = classifySymbolName(name, taken);
      if (!verdict.ok) return { name, ok: false, message: verdict.message };
      if (validCount >= SYMBOL_COUNT_MAX) {
        return {
          name,
          ok: false,
          message: `独立変数の数が上限を超えています（最大 ${SYMBOL_COUNT_MAX}）`,
        };
      }
      taken.add(verdict.name);
      validCount += 1;
      return { name: verdict.name, ok: true, message: "" };
    });
  }

  function renderErrors() {
    errors.replaceChildren();
    for (const item of classifyAll()) {
      if (item.ok) continue;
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
      const symbols = {};
      for (const item of classifyAll()) {
        if (!item.ok) continue;
        symbols[item.name] = { kind: "scalar" };
      }
      return symbols;
    },
  };
}
