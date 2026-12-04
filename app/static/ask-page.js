// 책에게 물어보기 전체 화면 — 자바스크립트가 있으면 답을 끝난 문장부터 흘려 받아 '최근 문답' 맨 위에 쓴다.
// 흘려 받기를 못 쓰면 폼을 원래대로 보낸다(서버가 답하고 이 화면으로 돌아온다). 글은 모두 textContent 로 넣는다.
(() => {
  const S = window.haedokAskStream;
  const form = document.querySelector('form.ask-form[data-stream]');
  const list = document.getElementById('askHistory');
  if (!S || !form || !list || !S.supported()) return;
  const input = form.querySelector('[name="question"]');
  const button = form.querySelector('button');
  const csrf = form.querySelector('[name="csrf"]').value;
  let lastId = Number(form.dataset.lastId) || 0, busy = false;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };

  function flash(text) {
    let p = document.querySelector('.ask-flash');
    if (!p) {
      p = el('p', 'form-err ask-flash');
      p.setAttribute('role', 'alert');
      form.before(p);
    }
    p.textContent = text;
  }

  function pagesOf(pages) {
    const box = el('span', 'ask-pages');
    box.setAttribute('aria-label', '근거가 된 쪽');
    pages.forEach(p => box.append(el('em', '', `${p}쪽`)));
    return box;
  }

  form.addEventListener('submit', async e => {
    const q = S.normalize(input.value);
    if (!q) return;  // 빈 질문은 원래대로 보낸다(서버가 '질문을 적어 주세요')
    e.preventDefault();
    if (busy) return;
    busy = true; button.disabled = true;
    document.querySelector('.ask-flash')?.remove();
    const qi = el('li', 'ask-q');
    qi.append(el('p', '', q));
    const a = el('li', 'ask-a wait');
    const text = el('p', '', '읽은 쪽에서 찾는 중…');
    a.append(el('span', 'ask-label', 'AI 답변 · 틀릴 수 있어요'), text);
    list.setAttribute('aria-busy', 'true');  // 다 받을 때까지 화면 읽기 프로그램은 기다렸다 한 번 읽는다
    list.prepend(qi, a);
    document.getElementById('askExample')?.remove();
    let streaming = false;
    const onText = t => {
      if (!streaming) { streaming = true; a.classList.remove('wait'); text.textContent = ''; }
      text.append(t);
    };
    let data = null;
    try {
      data = await S.ask(form.dataset.stream, { csrf, question: q, onText });
    } catch (err) {
      // 받다가 끊겼으면 저장된 답부터 찾는다(두 번 묻지 않게). 없으면 예전 길 — 폼을 그대로 보낸다
      if (err instanceof S.Broken) data = await S.recover(form.dataset.history, q, lastId);
      if (!data) {
        form.submit();
        return;
      }
    }
    busy = false; button.disabled = false;
    if (data.kind === 'ok' || data.kind === 'not_found') {
      lastId = Math.max(lastId, data.id || 0);
      text.textContent = data.answer;  // 받은 글과 같다('찾지 못함' 이면 그 문구로 바뀐다)
      a.classList.remove('wait');
      a.classList.toggle('none', data.kind !== 'ok');
      if (data.pages && data.pages.length) a.append(pagesOf(data.pages));
      list.querySelector('#latest')?.removeAttribute('id');
      qi.id = 'latest';
      // 최근 5개만 남는다 — 화면도 같게(새것이 위)
      while (list.querySelectorAll('.ask-q').length > 5) { list.lastElementChild.remove(); list.lastElementChild.remove(); }
      input.value = '';
    } else {
      qi.remove(); a.remove();
      flash(data.answer || '지금은 답하기 어려워요. 잠시 뒤에 다시 물어봐 주세요.');
    }
    list.setAttribute('aria-busy', 'false');
  });
})();
