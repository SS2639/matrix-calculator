// 関数ボタンの説明カード（ホバー・フォーカスで出る）
const CARD_ID = 'help-card';

export function initHelpCard() {
  const buttons = Array.from(document.querySelectorAll('.op-btn[data-example]'));
  if (buttons.length === 0) return;

  // ブラウザ標準の吹き出しと二重に出ないよう、title は data-help-title に移す
  buttons.forEach((btn) => {
    const title = btn.getAttribute('title');
    if (title !== null) {
      btn.dataset.helpTitle = title;
      btn.removeAttribute('title');
    }
  });

  const card = document.createElement('div');
  card.id = CARD_ID;
  card.className = 'help-card';
  card.setAttribute('role', 'tooltip');
  card.hidden = true;
  document.body.append(card);

  let current = null;

  function place(btn) {
    const margin = 8;
    const b = btn.getBoundingClientRect();
    const w = card.offsetWidth;
    const h = card.offsetHeight;
    const vw = document.documentElement.clientWidth;
    const vh = document.documentElement.clientHeight;
    let top = b.bottom + 6;
    if (top + h > vh - margin) top = b.top - h - 6;
    top = Math.max(margin, Math.min(top, vh - h - margin));
    let left = b.left;
    left = Math.max(margin, Math.min(left, vw - w - margin));
    card.style.left = `${left}px`;
    card.style.top = `${top}px`;
  }

  function show(btn) {
    if (current && current !== btn) current.removeAttribute('aria-describedby');
    current = btn;
    const title = document.createElement('div');
    title.className = 'help-card-title';
    title.textContent = btn.dataset.helpTitle ?? '';
    const example = document.createElement('div');
    example.className = 'help-card-example';
    const code = document.createElement('code');
    code.textContent = btn.dataset.example ?? '';
    example.append('例: ', code);
    const returns = document.createElement('div');
    returns.className = 'help-card-returns';
    returns.textContent = `結果: ${btn.dataset.returns ?? ''}`;
    card.replaceChildren(title, example, returns);
    card.hidden = false;
    place(btn);
    btn.setAttribute('aria-describedby', CARD_ID);
  }

  function hide(btn) {
    if (btn && current !== btn) return;
    card.hidden = true;
    if (current) current.removeAttribute('aria-describedby');
    current = null;
  }

  buttons.forEach((btn) => {
    btn.addEventListener('mouseenter', () => show(btn));
    btn.addEventListener('mouseleave', () => hide(btn));
    btn.addEventListener('focus', () => show(btn));
    btn.addEventListener('blur', () => hide(btn));
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') hide(null);
  });
  // タブを切り替えるとボタンが隠れるので、カードも閉じる
  document.querySelectorAll('.op-tab-btn').forEach((tab) =>
    tab.addEventListener('click', () => hide(null))
  );
}
