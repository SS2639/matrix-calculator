import { readMatrixName, renderMatrix, renderGroup } from "../workspace/matrixGroup.js";
import { tokensToLatex } from "../expr/exprLatex.js";

const VAR_CLASS_RE = /^var-[a-z]+$/;

function createTextDiv(text) {
  const div = document.createElement("div");
  div.className = "text-div";
  div.textContent = text;
  return div;
}

function createTimestampDiv(now = new Date()) {
  const div = document.createElement("div");
  div.className = "result-group-timestamp";
  const hh = String(now.getHours()).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const ss = String(now.getSeconds()).padStart(2, "0");
  div.textContent = `${hh}:${mm}:${ss}`;
  return div;
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function is2dMatrix(value) {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.every((row) => Array.isArray(row))
  );
}

function isScalarMatrix(value) {
  return is2dMatrix(value) && value.every((row) => row.every((cell) => !Array.isArray(cell)));
}

function joinExpr(tokens) {
  return tokens.map((token) => token.content).join(" ");
}

function formatErrorMessageWithMatrixName(message, matrixId, resolveMatrixNameById) {
  if (!message || !matrixId) return message;
  const matrixName = resolveMatrixNameById?.(matrixId) || readMatrixName(matrixId);
  if (!matrixName) return message;

  const idPattern = escapeRegExp(String(matrixId));
  const withSpace = new RegExp(`行列\\s*${idPattern}(?=\\s*の|\\s|$)`, "g");
  return message.replace(withSpace, `行列${matrixName}`);
}

function katexTrust(context) {
  return context.command === "\\htmlClass" && VAR_CLASS_RE.test(context.class ?? "");
}

function renderKatex(latex) {
  const renderer = globalThis.katex;
  if (typeof latex !== "string" || latex === "" || !renderer) return null;
  const host = document.createElement("span");
  host.className = "result-latex";
  try {
    renderer.render(latex, host, {
      throwOnError: true,
      displayMode: false,
      trust: katexTrust,
      strict: (errorCode) => (errorCode === "htmlExtension" ? "ignore" : "warn"),
    });
  } catch {
    return null;
  }
  return host;
}

function appendScroll(parent, node) {
  const scroll = document.createElement("div");
  scroll.className = "result-matrix-scroll";
  scroll.appendChild(node);
  parent.appendChild(scroll);
  return scroll;
}

function appendLatexOrText(parent, latex, fallbackText) {
  const rendered = renderKatex(latex);
  if (rendered) {
    appendScroll(parent, rendered);
    return;
  }
  const text = document.createElement("span");
  text.className = "text-div";
  text.textContent = fallbackText;
  appendScroll(parent, text);
}

function appendEquation(body, tokens, options = {}) {
  const suffix = options.suffix ?? "";
  const hasRight = Object.prototype.hasOwnProperty.call(options, "rightLatex")
    || Object.prototype.hasOwnProperty.call(options, "rightFallback");
  const rightLatex = typeof options.rightLatex === "string" ? options.rightLatex : null;
  const rightFallback = options.rightFallback ?? "";
  const row = document.createElement("div");
  row.className = "result-equation";
  const left = tokensToLatex(tokens, options.symbolNames);
  const exprStr = joinExpr(tokens);

  if (!hasRight) {
    const formula = left ? (suffix ? `${left} ${suffix}` : left) : null;
    const rendered = formula ? renderKatex(formula) : null;
    if (rendered) appendScroll(row, rendered);
    else appendLatexOrText(row, null, suffix ? `${exprStr} ${suffix}`.trim() : exprStr);
    body.appendChild(row);
    return;
  }

  const middle = suffix || "=";
  if (left && rightLatex && middle === "=") {
    const combined = renderKatex(`${left} = ${rightLatex}`);
    if (combined) {
      appendScroll(row, combined);
      body.appendChild(row);
      return;
    }
  }
  appendLatexOrText(row, left, exprStr);
  const label = document.createElement("span");
  label.className = "result-equation-label";
  label.textContent = middle;
  row.appendChild(label);
  appendLatexOrText(row, rightLatex, rightFallback);
  body.appendChild(row);
}

/** エラー行: 式は KaTeX、「→」とメッセージ・[コード] は文字で出す。 */
function appendErrorRow(body, tokens, item, resolveMatrixNameById, symbolNames, code) {
  const message = formatErrorMessageWithMatrixName(item.message, item.matrixId, resolveMatrixNameById);
  appendEquation(body, tokens, {
    suffix: "→",
    rightLatex: null,
    rightFallback: `${message}${code ? ` [${code}]` : ""}`,
    symbolNames,
  });
}

/**
 * 表示用行列ブロック。スクロールの外に「追加」を置く。
 * コピー元は描画前の values。latex や DOM の文字は読まない。
 */
function createMatrixBlock(matrix, matrixName, appendTarget, latex, tokenManager) {
  const block = document.createElement("div");
  block.className = "matrix-block";
  const matrixScroll = document.createElement("div");
  matrixScroll.className = "result-matrix-scroll";
  const rendered = renderKatex(latex);
  matrixScroll.appendChild(rendered || renderMatrix(matrix, true));
  block.appendChild(matrixScroll);

  if (appendTarget) {
    const values = Array.isArray(matrix)
      ? matrix.map((row) => (Array.isArray(row) ? row.slice() : row))
      : matrix;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "追加";
    btn.className = "matrix-btn result-log-matrix-btn";
    if (matrixName) btn.title = `${matrixName} をワークスペースへ追加`;
    btn.addEventListener("click", () => {
      appendTarget.appendChild(renderGroup(values, true, matrixName, {
        tokenManager,
      }));
    });
    block.appendChild(btn);
  }

  return block;
}

function appendLabeledMatrix(body, label, matrix, matrixName, appendTarget, latex, tokenManager) {
  body.appendChild(createTextDiv(label));
  body.appendChild(createMatrixBlock(matrix, matrixName, appendTarget, latex, tokenManager));
}

function renderResultItem(tokens, item, matricesContainer, options = {}) {
  const { resolveMatrixNameById, tokenManager } = options;
  const resultGroup = document.createElement("div");
  resultGroup.classList.add("result-group");

  const body = document.createElement("div");
  body.className = "result-group-body";

  const toolbar = document.createElement("div");
  toolbar.className = "result-group-toolbar";
  const exprStr = joinExpr(tokens);

  switch (item.type) {
    case "scalar":
      appendEquation(body, tokens, {
        rightLatex: item.latex,
        rightFallback: String(item.value ?? ""),
        symbolNames: options.symbolNames,
      });
      break;

    case "matrix":
      appendEquation(body, tokens, { suffix: "=", symbolNames: options.symbolNames });
      body.appendChild(createMatrixBlock(item.values, "Result", matricesContainer, item.latex, tokenManager));
      break;

    case "solve":
      appendEquation(body, tokens, { suffix: "=", symbolNames: options.symbolNames });
      if (item.status === "unique") {
        appendLabeledMatrix(body, "x", item.x, "x", matricesContainer, item.xLatex, tokenManager);
      } else if (item.status === "infinite") {
        body.appendChild(createTextDiv(`解は無数にあります（自由変数 ${item.freeCount} 個）`));
        appendLabeledMatrix(body, "x₀", item.particular, "x0", matricesContainer, item.particularLatex, tokenManager);
        (item.basis || []).forEach((vec, i) => {
          appendLabeledMatrix(body, `v${i + 1}`, vec, `v${i + 1}`, matricesContainer, (item.basisLatex || [])[i], tokenManager);
        });
      } else {
        body.appendChild(createTextDiv("解はありません"));
      }
      break;

    case "error":
      resultGroup.classList.add("error");
      appendErrorRow(body, tokens, item, resolveMatrixNameById, options.symbolNames, item.code);
      break;

    case "eig":
      if (Array.isArray(item.eigenvalues) && isScalarMatrix(item.P)) {
        const eigLatex = Array.isArray(item.eigenvaluesLatex)
          ? item.eigenvaluesLatex.join(", ")
          : null;
        appendEquation(body, tokens, {
          suffix: "= 固有値:",
          rightLatex: eigLatex,
          rightFallback: item.eigenvalues.join(", "),
          symbolNames: options.symbolNames,
        });
        appendLabeledMatrix(body, "P", item.P, "P", matricesContainer, item.PLatex, tokenManager);
      } else {
        body.appendChild(createTextDiv(`${exprStr} → 固有値分解の結果形式が不正です`));
      }
      break;

    case "QR":
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      appendLabeledMatrix(body, "Q", item.Q, "Q", matricesContainer, item.QLatex, tokenManager);
      appendLabeledMatrix(body, "R", item.R, "R", matricesContainer, item.RLatex, tokenManager);
      break;

    case "LU":
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      appendLabeledMatrix(body, "L", item.L, "L", matricesContainer, item.LLatex, tokenManager);
      appendLabeledMatrix(body, "U", item.U, "U", matricesContainer, item.ULatex, tokenManager);
      break;

    case "SVD":
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      appendLabeledMatrix(body, "U", item.U, "U", matricesContainer, item.ULatex, tokenManager);
      appendLabeledMatrix(body, "Σ", item.S, "S", matricesContainer, item.SLatex, tokenManager);
      appendLabeledMatrix(body, "V", item.V, "V", matricesContainer, item.VLatex, tokenManager);
      break;

    case "jord":
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      appendLabeledMatrix(body, "P", item.P, "P", matricesContainer, item.PLatex, tokenManager);
      appendLabeledMatrix(body, "J", item.J, "J", matricesContainer, item.JLatex, tokenManager);
      break;

    case "diag":
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      appendLabeledMatrix(body, "P", item.P, "P", matricesContainer, item.PLatex, tokenManager);
      appendLabeledMatrix(body, "D", item.D, "D", matricesContainer, item.DLatex, tokenManager);
      break;

    case "basis": {
      appendEquation(body, tokens, { suffix: "=", symbolNames: options.symbolNames });
      const kindLabel = item.kind === "null" ? "零空間" : "列空間";
      if (!item.dim) {
        body.appendChild(createTextDiv(`${kindLabel}の基底：{0}（次元 0）`));
      } else {
        body.appendChild(createTextDiv(`${kindLabel}の基底（次元 ${item.dim}）`));
        (item.vectors || []).forEach((vec, i) => {
          appendLabeledMatrix(body, `v${i + 1}`, vec, `v${i + 1}`, matricesContainer, (item.vectorsLatex || [])[i], tokenManager);
        });
      }
      break;
    }

    default:
      body.appendChild(createTextDiv(`${exprStr} は不明な結果形式 (${item.type})`));
      break;
  }

  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.textContent = "x";
  deleteBtn.className = "icon-btn delete-btn result-log-delete-btn";
  deleteBtn.setAttribute("aria-label", "この結果を削除");
  deleteBtn.addEventListener("click", () => {
    resultGroup.remove();
  });
  toolbar.appendChild(deleteBtn);

  resultGroup.appendChild(body);
  resultGroup.appendChild(toolbar);
  resultGroup.appendChild(createTimestampDiv());

  return resultGroup;
}

export function displayResult(tokensData, result, matricesContainer, resultLog, options = {}) {
  const item = renderResultItem(tokensData, result, matricesContainer, options);
  const firstResultGroup = resultLog.querySelector(".result-group");
  if (firstResultGroup) {
    resultLog.insertBefore(item, firstResultGroup);
    return;
  }
  resultLog.appendChild(item);
}
