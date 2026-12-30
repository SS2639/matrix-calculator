const SCALAR_NORMALIZE = {
  "＋": "+",
  "－": "-",
  "＊": "*",
  "／": "/",
  "（": "(",
  "）": ")",
  "＝": "=",
  "×": "*",
  "÷": "/",
  "−": "-",
};

/** サーバの `_OP_NORMALIZE` と同じ置換。 */
export function normalizeScalar(text) {
  return String(text ?? "").replace(/[＋－＊／（）＝×÷−]/g, (ch) => SCALAR_NORMALIZE[ch] ?? ch);
}

/**
 * 正規化のあと、Python の式として構文が閉じているか。名前の宣言は見ない。
 * 空文字は閉じているものとして扱う。
 * @param {string | null | undefined} draft
 */
export function isClosedScalarExpr(draft) {
  const text = normalizeScalar(draft).trim();
  if (text === "") return true;
  return parseScalarExpr(text) != null;
}

/**
 * 結果ログ左辺用。閉じた式なら構文木、そうでなければ null。
 * @param {string} text 正規化済み
 */
export function parseScalarExpr(text) {
  const parser = new ScalarParser(text);
  const node = parser.parseAdd();
  if (!node) return null;
  parser.skip();
  if (parser.i !== parser.n) return null;
  return node;
}

class ScalarParser {
  /**
   * @param {string} text
   */
  constructor(text) {
    this.text = text;
    this.i = 0;
    this.n = text.length;
  }

  peek(offset = 0) {
    const index = this.i + offset;
    return index < this.n ? this.text[index] : "";
  }

  skip() {
    while (this.peek() === " " || this.peek() === "\t") this.i += 1;
  }

  parseAdd() {
    let left = this.parseMul();
    if (!left) return null;
    for (;;) {
      this.skip();
      const op = this.peek();
      if (op !== "+" && op !== "-") break;
      this.i += 1;
      const right = this.parseMul();
      if (!right) return null;
      left = { k: "bin", op, l: left, r: right };
    }
    return left;
  }

  parseMul() {
    let left = this.parseFactor();
    if (!left) return null;
    for (;;) {
      this.skip();
      if (this.peek() === "*" && this.peek(1) === "*") break;
      const op = this.peek();
      if (op !== "*" && op !== "/") break;
      this.i += 1;
      const right = this.parseFactor();
      if (!right) return null;
      left = { k: "bin", op, l: left, r: right };
    }
    return left;
  }

  parseFactor() {
    this.skip();
    const op = this.peek();
    if (op === "+" || op === "-") {
      this.i += 1;
      const inner = this.parseFactor();
      if (!inner) return null;
      return { k: "unary", op, x: inner };
    }
    return this.parsePower();
  }

  parsePower() {
    const base = this.parsePrimary();
    if (!base) return null;
    this.skip();
    if (this.peek() === "*" && this.peek(1) === "*") {
      this.i += 2;
      const exponent = this.parseFactor();
      if (!exponent) return null;
      return { k: "bin", op: "**", l: base, r: exponent };
    }
    return base;
  }

  parsePrimary() {
    this.skip();
    if (this.peek() === "(") {
      this.i += 1;
      this.skip();
      if (this.peek() === ")") {
        this.i += 1;
        return { k: "empty" };
      }
      const inner = this.parseAdd();
      if (!inner) return null;
      this.skip();
      if (this.peek() !== ")") return null;
      this.i += 1;
      return { k: "group", x: inner };
    }
    if (/[A-Za-z_]/.test(this.peek())) {
      const start = this.i;
      this.i += 1;
      while (/[A-Za-z0-9_]/.test(this.peek())) this.i += 1;
      const nameText = this.text.slice(start, this.i);
      let primes = 0;
      for (;;) {
        const ch = this.peek();
        if (ch === "′" || ch === "'") primes += 1;
        else if (ch === "″") primes += 2;
        else break;
        this.i += 1;
      }
      return this.parseCalls({ k: "name", v: nameText, primes });
    }
    if (/[0-9]/.test(this.peek()) || this.peek() === ".") return this.parseNumber();
    return null;
  }

  /**
   * @param {{ k: string, v?: string }} node
   */
  parseCalls(node) {
    for (;;) {
      this.skip();
      if (this.peek() !== "(") return node;
      this.i += 1;
      /** @type {object[]} */
      const args = [];
      this.skip();
      if (this.peek() !== ")") {
        for (;;) {
          const arg = this.parseAdd();
          if (!arg) return null;
          args.push(arg);
          this.skip();
          if (this.peek() !== ",") break;
          this.i += 1;
          this.skip();
          if (this.peek() === ")") break;
        }
      }
      this.skip();
      if (this.peek() !== ")") return null;
      this.i += 1;
      node = { k: "call", callee: node, args };
    }
  }

  parseNumber() {
    const start = this.i;
    let sawDigit = false;
    while (/[0-9]/.test(this.peek())) {
      this.i += 1;
      sawDigit = true;
    }
    if (this.peek() === ".") {
      this.i += 1;
      while (/[0-9]/.test(this.peek())) {
        this.i += 1;
        sawDigit = true;
      }
    }
    if (!sawDigit) return null;
    if (this.peek() === "e" || this.peek() === "E") {
      this.i += 1;
      if (this.peek() === "+" || this.peek() === "-") this.i += 1;
      let expDigits = false;
      while (/[0-9]/.test(this.peek())) {
        this.i += 1;
        expDigits = true;
      }
      if (!expDigits) return null;
    }
    return { k: "num", v: this.text.slice(start, this.i) };
  }
}
