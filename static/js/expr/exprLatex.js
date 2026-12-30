import { normalizeScalar, parseScalarExpr } from "./scalarValidate.js";

const TEXT_ESCAPES = {
  "\\": "\\textbackslash{}",
  "{": "\\{",
  "}": "\\}",
  "%": "\\%",
  "#": "\\#",
  _: "\\_",
};

function escapeLatexText(value) {
  return String(value).replace(/[\\{}%#_]/g, (ch) => TEXT_ESCAPES[ch]);
}

function symbolLatex(token) {
  const name = typeof token.name === "string" && token.name !== ""
    ? token.name
    : String(token.content ?? "");
  if (name === "" || /[\\{}]/.test(name)) return null;
  return `\\htmlClass{var-scalar}{${name}}`;
}

function functionLatex(token) {
  const raw = String(token.content ?? "");
  const name = raw.endsWith("(") ? raw.slice(0, -1) : raw;
  if (!/^[A-Za-z][A-Za-z0-9]*$/.test(name)) return null;
  return `\\operatorname{${name}}`;
}

function scalarNameLatex(name, names) {
  if (name === "i") return "i";
  if (name === "" || /[\\{}]/.test(name)) return null;
  if (names.has(name)) return `\\htmlClass{var-scalar}{${name}}`;
  return name;
}

function scalarNodeLatex(node, names) {
  if (!node) return null;
  if (node.k === "num") return node.v;
  if (node.k === "name") {
    const base = scalarNameLatex(node.v, names);
    if (base == null) return null;
    return `${base}${"'".repeat(node.primes ?? 0)}`;
  }
  if (node.k === "empty") return "()";
  if (node.k === "group") {
    const inner = scalarNodeLatex(node.x, names);
    if (inner == null) return null;
    return `(${inner})`;
  }
  if (node.k === "unary") {
    const inner = scalarNodeLatex(node.x, names);
    if (inner == null) return null;
    return `${node.op}${inner}`;
  }
  if (node.k === "bin") {
    const left = scalarNodeLatex(node.l, names);
    const right = scalarNodeLatex(node.r, names);
    if (left == null || right == null) return null;
    if (node.op === "**") return `${left}^{${right}}`;
    if (node.op === "*") return `${left}\\cdot ${right}`;
    return `${left} ${node.op} ${right}`;
  }
  if (node.k === "call" && node.callee?.k === "name") {
    const name = node.callee.v;
    if (!/^[A-Za-z][A-Za-z0-9]*$/.test(name)) return null;
    const args = [];
    for (const arg of node.args ?? []) {
      const latex = scalarNodeLatex(arg, names);
      if (latex == null) return null;
      args.push(latex);
    }
    const primes = "'".repeat(node.callee.primes ?? 0);
    return `\\operatorname{${name}}${primes}(${args.join(", ")})`;
  }
  return null;
}

function scalarLatex(token, names) {
  const content = String(token.content ?? "");
  if (content === "") return null;
  return scalarNodeLatex(parseScalarExpr(normalizeScalar(content)), names);
}

function tokenLatex(token, names) {
  switch (token?.type) {
    case "symbol":
      return symbolLatex(token);
    case "scalar":
      return scalarLatex(token, names);
    case "matrix":
      return `\\text{${escapeLatexText(token.content ?? "")}}`;
    case "paren": {
      const content = String(token.content ?? "");
      if (content !== "(" && content !== ")") return null;
      return content;
    }
    case "binary-op": {
      const op = token.content;
      if (op === "*") return "\\cdot";
      if (op === "·") return "\\bullet";
      if (op === "×") return "\\times";
      if (op === "+" || op === "-" || op === "/") return op;
      return null;
    }
    case "equals":
      return "=";
    case "comma":
      return ",";
    case "operation-func":
    case "analysis-func":
      return functionLatex(token);
    default:
      return null;
  }
}

function readParenGroup(tokens, start, names) {
  let depth = 0;
  let end = -1;
  for (let i = start; i < tokens.length; i += 1) {
    const token = tokens[i];
    if (token?.type === "paren" && token.content === "(") depth += 1;
    else if (token?.type === "paren" && token.content === ")") {
      depth -= 1;
      if (depth === 0) {
        end = i;
        break;
      }
    }
  }
  if (end < 0) return null;
  const latex = tokensToLatex(tokens.slice(start, end + 1), names);
  if (latex == null) return null;
  return { latex, next: end + 1 };
}

function readExponent(tokens, index, names) {
  const token = tokens[index];
  if (!token) return null;
  if (token.type === "paren" && token.content === "(") {
    return readParenGroup(tokens, index, names);
  }
  if (token.type === "operation-func" || token.type === "analysis-func") {
    const head = functionLatex(token);
    if (head == null) return null;
    const next = tokens[index + 1];
    if (next?.type === "paren" && next.content === "(") {
      const group = readParenGroup(tokens, index + 1, names);
      if (!group) return null;
      return { latex: `${head} ${group.latex}`, next: group.next };
    }
    return { latex: head, next: index + 1 };
  }
  if (token.type === "symbol" || token.type === "scalar" || token.type === "matrix") {
    const latex = tokenLatex(token, names);
    if (latex == null) return null;
    return { latex, next: index + 1 };
  }
  return null;
}

/** 左辺用。`**` の形が取れないときは null。 */
export function tokensToLatex(tokens, symbolNames) {
  if (!Array.isArray(tokens)) return null;
  const names = symbolNames instanceof Set ? symbolNames : new Set(symbolNames ?? []);
  const parts = [];
  for (let i = 0; i < tokens.length; i += 1) {
    const token = tokens[i];
    if (token?.type === "binary-op" && token.content === "**") {
      if (parts.length === 0) return null;
      const exponent = readExponent(tokens, i + 1, names);
      if (!exponent) return null;
      parts[parts.length - 1] += `^{${exponent.latex}}`;
      i = exponent.next - 1;
      continue;
    }
    const latex = tokenLatex(token, names);
    if (latex == null) return null;
    parts.push(latex);
  }
  return parts.join(" ");
}
