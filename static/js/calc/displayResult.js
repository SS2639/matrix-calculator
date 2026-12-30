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

function texText(text) {
  return `\\text{${text}}`;
}

function checkLabel(holds) {
  if (holds === true) return "正しい";
  if (holds === false) return "正しくない";
  return "判定できません";
}

function createCopyLatexButton(tokens, item, symbolNames) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "icon-btn copy-latex-btn";
  btn.setAttribute("aria-label", "LaTeX をコピー");
  btn.title = "LaTeX をコピー";
  btn.textContent = "TeX";
  let timer = null;
  const flash = (text) => {
    btn.textContent = text;
    clearTimeout(timer);
    timer = setTimeout(() => { btn.textContent = "TeX"; }, 1500);
  };
  btn.addEventListener("click", async () => {
    const text = buildResultLatex(tokens, item, symbolNames);
    try {
      await navigator.clipboard.writeText(text ?? "");
      flash("コピーしました");
    } catch {
      flash("コピーできません");
    }
  });
  return btn;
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

    case "solutions": {
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      const head = document.createElement("div");
      head.className = "result-equation";
      appendLatexOrText(
        head,
        `${(item.equationsLatex || []).join(",\\ ")} ${texText("の解")}`,
        `${(item.equations || []).join(", ")} の解`,
      );
      body.appendChild(head);
      if (item.status === "none") {
        body.appendChild(createTextDiv("解はありません"));
        break;
      }
      if (item.status === "infinite") {
        const freeNames = item.free || [];
        const isConstant = freeNames.length > 0 && freeNames.every((f) => !(item.unknowns || []).includes(f));
        body.appendChild(createTextDiv(
          isConstant
            ? `一般解（任意定数: ${freeNames.join(", ")}）`
            : `解は無数にあります（自由な未知数: ${freeNames.join(", ")}）`,
        ));
      }
      (item.solutions || []).forEach((sol) => {
        const row = document.createElement("div");
        row.className = "result-equation";
        const mult = sol.multiplicity > 1;
        const latex = (item.unknownsLatex || []).map((u, k) => `${u} = ${(sol.latex || [])[k]}`).join(",\\ ")
          + (mult ? ` ${texText(`（重複度 ${sol.multiplicity}）`)}` : "");
        const fallback = (item.unknowns || []).map((u, k) => `${u} = ${(sol.values || [])[k]}`).join(", ")
          + (mult ? `（重複度 ${sol.multiplicity}）` : "");
        appendLatexOrText(row, latex, fallback);
        body.appendChild(row);
      });
      if (item.status === "infinite" && item.general) {
        const g = item.general;
        appendLabeledMatrix(body, "x₀", g.particular, "x0", matricesContainer, g.particularLatex, tokenManager);
        (g.basis || []).forEach((vec, i) => {
          appendLabeledMatrix(body, `v${i + 1}`, vec, `v${i + 1}`, matricesContainer, (g.basisLatex || [])[i], tokenManager);
        });
      }
      if (item.fundamental) {
        appendLabeledMatrix(body, "基本行列 e^{At}", item.fundamental, "E", matricesContainer, item.fundamentalLatex, tokenManager);
      }
      break;
    }

    case "lsq":
      appendEquation(body, tokens, { suffix: "=", symbolNames: options.symbolNames });
      if (item.status === "infinite") {
        body.appendChild(createTextDiv(`最小二乗解は無数にあります（自由変数 ${item.freeCount} 個）`));
        appendLabeledMatrix(body, "x₀", item.particular, "x0", matricesContainer, item.particularLatex, tokenManager);
        (item.basis || []).forEach((vec, i) => {
          appendLabeledMatrix(body, `v${i + 1}`, vec, `v${i + 1}`, matricesContainer, (item.basisLatex || [])[i], tokenManager);
        });
      } else {
        appendLabeledMatrix(body, "x", item.x, "x", matricesContainer, item.xLatex, tokenManager);
      }
      appendLabeledMatrix(body, "正規方程式 [AᵀA | Aᵀb]", item.normal, "N", matricesContainer, item.normalLatex, tokenManager);
      body.appendChild(createTextDiv(`残差の二乗和: ${item.residual}`));
      break;

    case "gauss":
      appendEquation(body, tokens, { suffix: "=", symbolNames: options.symbolNames });
      body.appendChild(createMatrixBlock(item.start, "G0", matricesContainer, item.startLatex, tokenManager));
      (item.steps || []).forEach((step, i) => {
        const opRow = document.createElement("div");
        opRow.className = "result-equation";
        const rendered = step.opLatex ? renderKatex(step.opLatex) : null;
        if (rendered) appendScroll(opRow, rendered);
        else opRow.textContent = step.opLatex || "";
        body.appendChild(opRow);
        body.appendChild(createMatrixBlock(step.matrix, `G${i + 1}`, matricesContainer, step.matrixLatex, tokenManager));
      });
      body.appendChild(createTextDiv(`階数: ${item.rank}`));
      break;

    case "roots": {
      appendEquation(body, tokens, { symbolNames: options.symbolNames });
      const head = document.createElement("div");
      head.className = "result-equation";
      appendLatexOrText(head, `${item.polyLatex} = 0 ${texText("の解")}`, `${item.poly} = 0 の解`);
      body.appendChild(head);
      (item.roots || []).forEach((root) => {
        const row = document.createElement("div");
        row.className = "result-equation";
        const mult = root.multiplicity > 1 ? ` ${texText(`（重複度 ${root.multiplicity}）`)}` : "";
        const fallback = `${item.variable} = ${root.value}${root.multiplicity > 1 ? `（重複度 ${root.multiplicity}）` : ""}`;
        appendLatexOrText(row, `${item.variable} = ${root.latex}${mult}`, fallback);
        body.appendChild(row);
      });
      break;
    }

    case "check":
      appendEquation(body, tokens, {
        suffix: "→",
        rightLatex: texText(checkLabel(item.holds)),
        rightFallback: checkLabel(item.holds),
        symbolNames: options.symbolNames,
      });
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
  if (item.type !== "error") {
    toolbar.appendChild(createCopyLatexButton(tokens, item, options.symbolNames));
  }
  toolbar.appendChild(deleteBtn);

  resultGroup.appendChild(body);
  resultGroup.appendChild(toolbar);
  resultGroup.appendChild(createTimestampDiv());

  return resultGroup;
}

export function displayResult(tokensData, result, matricesContainer, resultLog, options = {}) {
  const item = renderResultItem(tokensData, result, matricesContainer, options);
  // 保存用に、描いたときの式と結果を持たせておく
  item.persistData = { tokens: tokensData, result };
  const firstResultGroup = resultLog.querySelector(".result-group");
  if (firstResultGroup) {
    resultLog.insertBefore(item, firstResultGroup);
    return;
  }
  resultLog.appendChild(item);
}

/** コピー用の LaTeX 文字列を作る（DOM を使わない）。エラーのときは null。 */
export function buildResultLatex(tokens, item, symbolNames) {
  if (!item || item.type === "error") return null;
  const left = tokensToLatex(tokens, symbolNames) || "";
  const lab = (label, latex) => `${label} = ${latex ?? ""}`;
  switch (item.type) {
    case "scalar":
      return `${left} = ${typeof item.latex === "string" && item.latex !== "" ? item.latex : String(item.value ?? "")}`;
    case "matrix":
      return `${left} = ${item.latex ?? ""}`;
    case "check":
      return `${left} \\quad ${texText(checkLabel(item.holds))}`;
    case "solutions": {
      const lines = [left, `${(item.equationsLatex || []).join(",\\ ")} ${texText("の解")}`];
      if (item.status === "none") {
        lines.push(texText("解はありません"));
        return lines.join("\n");
      }
      if (item.status === "infinite") {
        const names = (item.free || []).map((f) => {
          const k = (item.unknowns || []).indexOf(f);
          return k >= 0 ? (item.unknownsLatex || [])[k] : f;
        });
        const isConstant = (item.free || []).length > 0 &&
          (item.free || []).every((f) => !(item.unknowns || []).includes(f));
        const lead = isConstant ? "一般解（任意定数: " : "解は無数にあります（自由な未知数: ";
        lines.push(`${texText(lead)}${names.join(",\\ ")}${texText("）")}`);
      }
      (item.solutions || []).forEach((sol) => {
        const eqs = (item.unknownsLatex || []).map((u, k) => `${u} = ${(sol.latex || [])[k] ?? ""}`).join(",\\ ");
        const mult = sol.multiplicity > 1 ? ` ${texText(`（重複度 ${sol.multiplicity}）`)}` : "";
        lines.push(eqs + mult);
      });
      if (item.status === "infinite" && item.general) {
        const g = item.general;
        lines.push(lab("x_{0}", g.particularLatex));
        (g.basis || []).forEach((_, i) => {
          lines.push(lab(`v_{${i + 1}}`, (g.basisLatex || [])[i]));
        });
      }
      if (item.fundamental) {
        lines.push(lab("e^{At}", item.fundamentalLatex));
      }
      return lines.join("\n");
    }
    case "solve": {
      const lines = [left];
      if (item.status === "unique") {
        lines.push(lab("x", item.xLatex));
      } else if (item.status === "infinite") {
        lines.push(texText(`解は無数にあります（自由変数 ${item.freeCount} 個）`));
        lines.push(lab("x_{0}", item.particularLatex));
        (item.basis || []).forEach((_, i) => {
          lines.push(lab(`v_{${i + 1}}`, (item.basisLatex || [])[i]));
        });
      } else {
        lines.push(texText("解はありません"));
      }
      return lines.join("\n");
    }
    case "lsq": {
      const lines = [left];
      if (item.status === "infinite") {
        lines.push(texText(`最小二乗解は無数にあります（自由変数 ${item.freeCount} 個）`));
        lines.push(lab("x_{0}", item.particularLatex));
        (item.basis || []).forEach((_, i) => {
          lines.push(lab(`v_{${i + 1}}`, (item.basisLatex || [])[i]));
        });
      } else {
        lines.push(lab("x", item.xLatex));
      }
      lines.push(lab("[A^{T}A \\mid A^{T}b]", item.normalLatex));
      lines.push(lab(texText("残差の二乗和"), item.residualLatex));
      return lines.join("\n");
    }
    case "gauss": {
      const lines = [left, item.startLatex ?? ""];
      (item.steps || []).forEach((step) => {
        lines.push(step.opLatex ?? "");
        lines.push(step.matrixLatex ?? "");
      });
      lines.push(texText(`階数 ${item.rank}`));
      return lines.join("\n");
    }
    case "roots": {
      const lines = [left, `${item.polyLatex ?? ""} = 0 ${texText("の解")}`];
      (item.roots || []).forEach((root) => {
        const mult = root.multiplicity > 1 ? ` ${texText(`（重複度 ${root.multiplicity}）`)}` : "";
        lines.push(`${item.variable} = ${root.latex ?? ""}${mult}`);
      });
      return lines.join("\n");
    }
    case "eig": {
      const lines = [left];
      const eig = Array.isArray(item.eigenvaluesLatex)
        ? item.eigenvaluesLatex.join(", ")
        : (item.eigenvalues || []).join(", ");
      lines.push(`\\text{固有値: } ${eig}`);
      lines.push(lab("P", item.PLatex));
      return lines.join("\n");
    }
    case "QR":
      return [left, lab("Q", item.QLatex), lab("R", item.RLatex)].join("\n");
    case "LU":
      return [left, lab("L", item.LLatex), lab("U", item.ULatex)].join("\n");
    case "SVD":
      return [left, lab("U", item.ULatex), lab("\\Sigma", item.SLatex), lab("V", item.VLatex)].join("\n");
    case "jord":
      return [left, lab("P", item.PLatex), lab("J", item.JLatex)].join("\n");
    case "diag":
      return [left, lab("P", item.PLatex), lab("D", item.DLatex)].join("\n");
    case "basis": {
      const lines = [left];
      const kindLabel = item.kind === "null" ? "零空間" : "列空間";
      if (!item.dim) {
        lines.push(texText(`${kindLabel}の基底：{0}（次元 0）`));
      } else {
        lines.push(texText(`${kindLabel}の基底（次元 ${item.dim}）`));
        (item.vectors || []).forEach((_, i) => {
          lines.push(lab(`v_{${i + 1}}`, (item.vectorsLatex || [])[i]));
        });
      }
      return lines.join("\n");
    }
    default:
      return null;
  }
}
