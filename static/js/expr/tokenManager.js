import { CELL_MAX_LENGTH } from "../constants.js";
import { isClosedScalarExpr } from "./scalarValidate.js";

class Token {
  constructor(content, type, matrixId = null) {
    this.content = content;
    this.type = type;
    this.matrixId = matrixId;
  }

  render(parent) {
    const el = document.createElement("span");
    el.classList.add("token");
    el.classList.add(this.type);
    el.textContent = this.content;

    parent.appendChild(el);
    return el;
  }
}

export class TokenManager {
  constructor(selector) {
    this.bar = document.querySelector(selector);
    this.tokens = [];
    this.cursorIndex = 0;
    /** @type {string | null} */
    this.literalDraft = null;
    this.draftUnclosed = false;
    this.cursorEl = this.createCursorElement();
    if (!this.bar) {
      console.error(`TokenManager: element not found for selector "${selector}"`);
      return;
    }
    this.initExpressionBarFocus();
    this.initKeyControls();
    this.renderAll();
  }

  /** クリックで式バーにフォーカス（カーソル表示・キー入力の前提） */
  initExpressionBarFocus() {
    if (!this.bar) return;
    this.bar.addEventListener(
      "mousedown",
      (e) => {
        if (e.button !== 0) return;
        this.bar.focus({ preventScroll: true });
      },
      true
    );
  }

  createCursorElement() {
    const el = document.createElement("span");
    el.classList.add("cursor");
    return el;
  }

  addToken(content, type, matrixId = null) {
    const token = new Token(content, type, matrixId);
    this.tokens.splice(this.cursorIndex, 0, token);
    this.cursorIndex++;
    this.renderAll();
  }

  /**
   * 下書きを確定してトークン化。空ならトークンを作らず成功。
   * 閉じていなければ下書きを残し、赤枠を付ける。
   * @returns {{ ok: true, committed: boolean } | { ok: false, committed: false }}
   */
  commitLiteralDraft() {
    if (this.literalDraft == null || this.literalDraft === "") {
      this.literalDraft = null;
      this.draftUnclosed = false;
      this.renderAll();
      return { ok: true, committed: false };
    }
    if (!isClosedScalarExpr(this.literalDraft)) {
      this.draftUnclosed = true;
      this.renderAll();
      return { ok: false, committed: false };
    }
    const committedLiteral = this.literalDraft;
    this.literalDraft = null;
    this.draftUnclosed = false;
    this.addToken(committedLiteral, "scalar");
    return { ok: true, committed: true };
  }

  /**
   * 計算直前など。閉じていなければ赤枠を付け、トークンは作らない。
   * 閉じたときは addToken で cursor が進む。
   */
  flushLiteralDraftForSubmit() {
    return this.commitLiteralDraft();
  }

  /**
   * 入力欄やヘルプにフォーカスがあるときの `=`。
   * 閉じていない下書きだけ赤枠を付け、確定も計算もしない。
   */
  markUnclosedDraft() {
    if (this.literalDraft == null || this.literalDraft === "") return;
    if (isClosedScalarExpr(this.literalDraft)) return;
    this.draftUnclosed = true;
    this.renderAll();
  }

  deletePrevToken() {
    if (this.literalDraft != null) {
      this.draftUnclosed = false;
      if (this.literalDraft === "") {
        this.literalDraft = null;
        this.renderAll();
        return;
      }
      this.literalDraft = this.literalDraft.slice(0, -1);
      this.renderAll();
      return;
    }
    if (this.cursorIndex > 0) {
      const prev = this.tokens[this.cursorIndex - 1];
      const prev2 = this.cursorIndex > 1 ? this.tokens[this.cursorIndex - 2] : null;
      const isPair =
        prev.type === "paren" &&
        prev.content === "(" &&
        prev2 &&
        (prev2.type === "operation-func" || prev2.type === "analysis-func");
      const n = isPair ? 2 : 1;
      this.tokens.splice(this.cursorIndex - n, n);
      this.cursorIndex -= n;
      this.renderAll();
    }
  }

  deleteNextToken() {
    if (this.literalDraft != null) return;
    if (this.cursorIndex < this.tokens.length) {
      this.tokens.splice(this.cursorIndex, 1);
      this.renderAll();
    }
  }

  clearAll() {
    this.tokens = [];
    this.cursorIndex = 0;
    this.literalDraft = null;
    this.draftUnclosed = false;
    this.renderAll();
  }

  updateMatrixName(matrixId, newName) {
    let updated = false;
    for (const t of this.tokens) {
      if (t.matrixId === matrixId) {
        t.content = newName;
        updated = true;
      }
    }
    if (updated) this.renderAll();
  }

  moveCursor(direction) {
    let committed = false;
    if (this.literalDraft != null) {
      const r = this.commitLiteralDraft();
      if (!r.ok) return;
      committed = r.committed;
    }
    if (direction === "left" && this.cursorIndex > 0) this.cursorIndex--;
    else if (
      direction === "right" &&
      !committed &&
      this.cursorIndex < this.tokens.length
    ) {
      this.cursorIndex++;
    } else if (direction === "home") this.cursorIndex = 0;
    else if (direction === "end") this.cursorIndex = this.tokens.length;
    this.renderAll();
  }

  resolveCursorIndexByTokenClick(index, event, tokenEl) {
    if (!event || !tokenEl) return index + 1;
    const bounds = tokenEl.getBoundingClientRect();
    const width = bounds.width;
    if (!Number.isFinite(width) || width <= 0) return index + 1;
    const offsetX = event.clientX - bounds.left;
    return offsetX < width / 2 ? index : index + 1;
  }

  handleTokenClick(index, event, tokenEl) {
    const r = this.commitLiteralDraft();
    if (!r.ok) return;
    this.cursorIndex = this.resolveCursorIndexByTokenClick(index, event, tokenEl);
    this.renderAll();
  }

  renderAll() {
    if (!this.bar) return;
    this.bar.innerHTML = "";
    for (let i = 0; i <= this.tokens.length; i++) {
      if (i === this.cursorIndex) {
        if (this.literalDraft != null) {
          const d = document.createElement("span");
          d.classList.add("token", "scalar", "is-draft");
          if (this.draftUnclosed) d.classList.add("is-unclosed");
          if (this.literalDraft === "") {
            d.classList.add("is-empty-placeholder");
            d.textContent = "\u200b";
          } else {
            d.textContent = this.literalDraft;
          }
          this.bar.appendChild(d);
        }
        this.bar.appendChild(this.cursorEl);
      }
      if (i < this.tokens.length) {
        const t = this.tokens[i];
        const el = t.render(this.bar);
        el.addEventListener("click", (event) => this.handleTokenClick(i, event, el));
      }
    }
  }

  /**
   * 直前の * を ** にまとめる。まとめたときは true。
   */
  absorbStarAsPower() {
    const prev = this.cursorIndex > 0 ? this.tokens[this.cursorIndex - 1] : null;
    if (prev && prev.type === "binary-op" && prev.content === "*") {
      prev.content = "**";
      this.renderAll();
      return true;
    }
    return false;
  }

  /**
   * 下書きが無いときの二項演算子。* の直後の * は ** になる。
   */
  insertBinaryOperatorFromKey(op) {
    if (op === "*") {
      if (this.absorbStarAsPower()) return;
      this.addToken("*", "binary-op");
      return;
    }
    this.addToken(op, "binary-op");
  }

  appendDraftChar(ch) {
    const next = `${this.literalDraft ?? ""}${ch}`;
    if (next.length > CELL_MAX_LENGTH) return;
    this.literalDraft = next;
    this.draftUnclosed = false;
    this.renderAll();
  }

  /**
   * 演算子パッドから。下書きがあれば先に確定し、閉じていなければトークンは置かない。
   * @param {string} op data-op
   * @param {string} type トークン型クラス名に対応する type
   */
  insertFromPad(op, type) {
    if (op === "val") {
      if (this.literalDraft == null) {
        this.literalDraft = "";
        this.draftUnclosed = false;
        this.renderAll();
      }
      this.bar?.focus({ preventScroll: true });
      return;
    }
    if (op === "′") {
      if (this.literalDraft != null) this.appendDraftChar("′");
      this.bar?.focus({ preventScroll: true });
      return;
    }
    const r = this.commitLiteralDraft();
    if (!r.ok) {
      this.bar?.focus({ preventScroll: true });
      return;
    }
    if (op === "*") {
      if (!this.absorbStarAsPower()) {
        this.addToken("*", "binary-op");
      }
      this.bar?.focus({ preventScroll: true });
      return;
    }
    if (op === "**") {
      this.addToken("**", "binary-op");
      this.bar?.focus({ preventScroll: true });
      return;
    }
    if (op === "=" || op === ",") {
      this.addToken(op, op === "=" ? "equals" : "comma");
      this.bar?.focus({ preventScroll: true });
      return;
    }
    this.addToken(op, type);
    if (type === "operation-func" || type === "analysis-func") {
      this.addToken("(", "paren");
    }
    this.bar?.focus({ preventScroll: true });
  }

  initKeyControls() {
    document.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if ((e.key === "=" || e.key === ",") && !e.isComposing) {
        if (document.body.classList.contains("help-open")) return;
        e.preventDefault();
        if (!e.repeat) this.insertFromPad(e.key, e.key === "=" ? "equals" : "comma");
        return;
      }
      if (
        (e.key === "ArrowLeft" || e.key === "ArrowRight") &&
        document.activeElement !== this.bar
      ) {
        e.preventDefault();
        this.bar?.focus({ preventScroll: true });
        this.moveCursor(e.key === "ArrowLeft" ? "left" : "right");
        return;
      }
      if ((e.key === "v" || e.key === "V") && this.literalDraft == null) {
        if (e.repeat || e.isComposing || document.body.classList.contains("help-open")) return;
        e.preventDefault();
        this.insertFromPad("val", "scalar");
        return;
      }
      if (document.activeElement !== this.bar) return;

      const draftChar = scalarDraftChar(e);

      if (
        e.key === "ArrowLeft" ||
        e.key === "ArrowRight" ||
        e.key === "ArrowUp" ||
        e.key === "ArrowDown"
      ) {
        e.preventDefault();
        if (e.key === "ArrowLeft") this.moveCursor("left");
        else if (e.key === "ArrowRight") this.moveCursor("right");
        else if (e.key === "ArrowUp") this.moveCursor("home");
        else this.moveCursor("end");
        return;
      }

      if (e.key === "Home" || e.key === "End") {
        e.preventDefault();
        this.moveCursor(e.key === "Home" ? "home" : "end");
        return;
      }

      if (e.key === "Backspace") {
        e.preventDefault();
        this.deletePrevToken();
        return;
      }
      if (e.key === "Delete") {
        e.preventDefault();
        this.deleteNextToken();
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        this.clearAll();
        return;
      }

      if (e.key === "Enter") {
        if (this.literalDraft != null) {
          e.preventDefault();
          this.commitLiteralDraft();
        }
        return;
      }

      if (this.literalDraft != null) {
        if (
          e.repeat &&
          this.literalDraft === "" &&
          (e.key === "v" || e.key === "V")
        ) {
          e.preventDefault();
          return;
        }
        if (draftChar != null) {
          e.preventDefault();
          this.appendDraftChar(draftChar);
        }
        return;
      }

      if (draftChar != null && /[0-9A-Za-z. ]/.test(draftChar)) {
        e.preventDefault();
        return;
      }

      if (draftChar === "(" || draftChar === ")") {
        e.preventDefault();
        this.addToken(draftChar, "paren");
        return;
      }

      if (
        draftChar === "+" ||
        draftChar === "-" ||
        draftChar === "*" ||
        draftChar === "/"
      ) {
        e.preventDefault();
        this.insertBinaryOperatorFromKey(draftChar);
      }
    });
  }
}

/**
 * 下書きに足せる1文字。テンキーは記号へ寄せる。
 * @param {KeyboardEvent} event
 * @returns {string | null}
 */
function scalarDraftChar(event) {
  if (event.code === "NumpadDecimal") return ".";
  if (/^Numpad[0-9]$/.test(event.code)) return event.code.slice(-1);
  if (event.code === "NumpadAdd") return "+";
  if (event.code === "NumpadSubtract") return "-";
  if (event.code === "NumpadMultiply") return "*";
  if (event.code === "NumpadDivide") return "/";
  if (event.key === " ") return " ";
  if (event.key === "'") return "′";
  if (/^[0-9A-Za-z.+*/()\-]$/.test(event.key)) return event.key;
  return null;
}
