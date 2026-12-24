import { displayResult } from "./displayResult.js";
import { cancelCalcRequest, fetchParsedTokens } from "./api.js";

function clearMatrixErrorHighlights() {
  document.querySelectorAll(".matrix-cell-error").forEach((el) => {
    el.classList.remove("matrix-cell-error");
  });
}

function highlightMatrixCellError(result, matricesRoot = document) {
  if (!result || result.type !== "error") return;
  const matrixId = result.matrixId;
  const row = Number(result.row);
  const col = Number(result.col);
  if (!matrixId || !Number.isInteger(row) || !Number.isInteger(col)) return;

  const group = matricesRoot.querySelector(`.matrix-group[data-matrix-id="${matrixId}"]`);
  if (!group) return;

  const table = group.querySelector("table");
  if (!table || row < 1 || col < 1 || row > table.rows.length || col > table.rows[0].cells.length) return;

  const targetInput = table.rows[row - 1].cells[col - 1].querySelector("input");
  if (!targetInput) return;
  targetInput.classList.add("matrix-cell-error");
  targetInput.focus({ preventScroll: true });
}

function buildTokensData(tokenManager) {
  return tokenManager.tokens.map((t) => {
    const item = {
      content: t.content,
      type: t.type,
      matrixId: t.matrixId,
    };
    if (t.type === "symbol") {
      item.name = t.name ?? t.content;
    }
    return item;
  });
}

function buildMatricesData(tokensData, matricesRoot = document) {
  const usedMatrixIds = new Set(tokensData.filter((t) => t.type === "matrix").map((t) => t.matrixId));
  const matricesData = {};

  matricesRoot.querySelectorAll(".matrix-group").forEach((group) => {
    const id = group.dataset.matrixId;
    if (!usedMatrixIds.has(id)) return;

    const table = group.querySelector("table");
    if (!table) return;
    const values = Array.from(table.rows).map((row) =>
      Array.from(row.cells).map((cell) => {
        const input = cell.querySelector("input");
        return input ? (input.value || "") : "";
      })
    );
    matricesData[id] = { values };
  });

  return matricesData;
}

function showError(tokensData, result, matricesContainer, resultLog, options = {}) {
  const { matricesRoot = document } = options;
  displayResult(tokensData, result, matricesContainer, resultLog, options);
  highlightMatrixCellError(result, matricesRoot);
}

function createRunningTimer(resultLog) {
  const indicator = document.createElement("div");
  indicator.className = "calc-running-indicator";
  resultLog.prepend(indicator);
  const startedAtMs = Date.now();
  const emit = () => {
    const elapsedSec = (Date.now() - startedAtMs) / 1000;
    indicator.textContent = `実行中: ${elapsedSec.toFixed(1)}秒`;
  };
  emit();
  const timerId = window.setInterval(emit, 100);
  return () => {
    window.clearInterval(timerId);
    indicator.remove();
  };
}

export function createCalcRunner({
  tokenManager,
  matricesContainer,
  resultLog,
  matricesRoot = document,
  resolveMatrixNameById,
  onRunStateChange,
  getSymbols,
}) {
  let isRunning = false;
  let isCancelling = false;
  /** @type {AbortController | null} */
  let abortController = null;
  let activeRequestId = null;

  const notifyRunState = () => {
    if (typeof onRunStateChange !== "function") return;
    if (isCancelling) onRunStateChange("cancelling");
    else if (isRunning) onRunStateChange("running");
    else onRunStateChange("idle");
  };

  const resultOptions = { resolveMatrixNameById, tokenManager };

  const run = async () => {
    if (!resultLog || isRunning) return;
    const flush = tokenManager.flushLiteralDraftForSubmit();
    if (!flush.ok) return;
    isRunning = true;
    isCancelling = false;
    abortController = new AbortController();
    activeRequestId = `calc_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    notifyRunState();
    clearMatrixErrorHighlights();
    const stopRunningTimer = createRunningTimer(resultLog);

    try {
      const tokensData = buildTokensData(tokenManager);
      const symbols = typeof getSymbols === "function" ? getSymbols() : {};
      const viewOptions = {
        ...resultOptions,
        symbolNames: Object.keys(symbols),
      };
      const unknownToken = tokensData.find((token) => {
        if (token.type !== "symbol") return false;
        return typeof token.name !== "string" || !Object.prototype.hasOwnProperty.call(symbols, token.name);
      });
      if (unknownToken) {
        const name = typeof unknownToken.name === "string" ? unknownToken.name : "";
        displayResult(
          tokensData,
          {
            type: "error",
            code: "UNKNOWN_SYMBOL",
            message: `未宣言の独立変数です: ${name}`,
            name,
          },
          matricesContainer,
          resultLog,
          viewOptions
        );
        return;
      }

      const matricesData = buildMatricesData(tokensData, matricesRoot);
      const result = await fetchParsedTokens(tokensData, matricesData, {
        signal: abortController.signal,
        requestId: activeRequestId,
        symbols,
      });
      if (result.type === "error") {
        if (result.code === "REQUEST_ABORTED") return;
        showError(tokensData, result, matricesContainer, resultLog, { ...viewOptions, matricesRoot });
        return;
      }
      displayResult(tokensData, result, matricesContainer, resultLog, viewOptions);
    } finally {
      abortController = null;
      activeRequestId = null;
      isCancelling = false;
      stopRunningTimer();
      isRunning = false;
      notifyRunState();
    }
  };

  const cancel = () => {
    if (!isRunning || !abortController) return false;
    isCancelling = true;
    notifyRunState();
    void cancelCalcRequest(activeRequestId).then((cancelResult) => {
      if (!cancelResult || cancelResult.status !== "ok" || cancelResult.cancelled !== true) {
        console.warn("cancel request was not confirmed by server", cancelResult);
      }
    });
    abortController.abort();
    return true;
  };

  return {
    run,
    cancel,
    isRunning: () => isRunning,
  };
}
