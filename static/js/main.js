import { readMatrixName, renderGroup } from './workspace/matrixGroup.js';
import { TokenManager } from './expr/tokenManager.js';
import { createCalcRunner } from './calc/calcRunner.js';
import { initHelp } from './help.js';
import { createVariableField } from './workspace/variableField.js';

const tokenManager = new TokenManager('.expression-bar');

const expressionBarEl = document.querySelector('.expression-bar');
const clearBtn = document.querySelector('.clear-btn');
const backspaceBtn = document.querySelector('.backspace-btn');
clearBtn?.addEventListener('click', () => {
  tokenManager.clearAll();
  expressionBarEl?.focus({ preventScroll: true });
});
backspaceBtn?.addEventListener('click', () => {
  tokenManager.deletePrevToken();
  expressionBarEl?.focus({ preventScroll: true });
});

const addMatrixBtn = document.querySelector('.add-matrix-btn');
const matricesContainer = document.querySelector('.matrices-container');
const variableField = createVariableField({
  container: document.querySelector('.variable-panel'),
});

window.addEventListener('DOMContentLoaded', () => {
  addMatrixBtn?.click();
});

if (addMatrixBtn && matricesContainer) {
  addMatrixBtn.addEventListener('click', () => {
    const zeroMatrix = Array.from({ length: 3 }, () =>
      Array.from({ length: 3 }, () => '0')
    );
    matricesContainer.prepend(renderGroup(zeroMatrix, false, '', { tokenManager }));
  });
}

function handleOpClick(op, typeHint, btn) {
  const type =
    typeHint ||
    (Array.from(btn.classList).find((c) => c !== 'op-btn') ?? 'operation-func');
  tokenManager.insertFromPad(op, type);
}

function initOperatorPad() {
  const operatorPad = document.querySelector('.operator-pad');
  if (!operatorPad) return;

  operatorPad.addEventListener('click', (e) => {
    const calc = e.target.closest('.calc-btn');
    if (calc) {
      e.preventDefault();
      runCalc();
      return;
    }
    const btn = e.target.closest('.op-btn');
    if (!btn || !operatorPad.contains(btn)) return;
    const op = btn.getAttribute('data-op') ?? '';
    const typeHint = Array.from(btn.classList).find(
      (c) =>
        c !== 'op-btn' &&
        (c === 'binary-op' ||
          c === 'operation-func' ||
          c === 'analysis-func' ||
          c === 'scalar-op-btn' ||
          c === 'paren')
    );
    handleOpClick(op, typeHint, btn);
  });
}

function initOperatorTabs() {
  const tabs = document.querySelectorAll('.op-tab-btn');
  const panels = document.querySelectorAll('.operator-tab-panel');
  if (tabs.length === 0 || panels.length === 0) return;

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      const id = tab.getAttribute('data-tab');
      tabs.forEach((item) => {
        const on = item.getAttribute('data-tab') === id;
        item.classList.toggle('is-active', on);
        item.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      panels.forEach((panel) => {
        panel.classList.toggle('is-active', panel.getAttribute('data-panel') === id);
      });
    });
  });
}

function setCalcButtonsStopMode(isStopMode) {
  document.querySelectorAll('.calc-btn').forEach((btn) => {
    btn.textContent = isStopMode ? '停止' : '=';
    btn.classList.toggle('is-stop', isStopMode);
    btn.setAttribute('aria-label', isStopMode ? '計算停止' : '計算');
  });
}

initOperatorTabs();
initOperatorPad();
initHelp();

const resultLog = document.querySelector('.result-log');
const calcRunner = createCalcRunner({
  tokenManager,
  matricesContainer,
  resultLog,
  resolveMatrixNameById: readMatrixName,
  getSymbols: () => variableField.buildSymbols(),
  onRunStateChange: (state) => {
    setCalcButtonsStopMode(state === 'running' || state === 'cancelling');
  },
});

function runCalc() {
  if (calcRunner.isRunning()) {
    if (!window.confirm('計算を停止しますか？')) return;
    calcRunner.cancel();
    return;
  }
  void calcRunner.run();
}

document.addEventListener('keydown', (e) => {
  if (e.key !== '=' || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
  const inputFocused = e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA';
  const helpOpen = document.body.classList.contains('help-open');
  if (inputFocused || helpOpen) {
    tokenManager.markUnclosedDraft();
    return;
  }
  e.preventDefault();
  if (!tokenManager.flushLiteralDraftForSubmit().ok) return;
  runCalc();
});
