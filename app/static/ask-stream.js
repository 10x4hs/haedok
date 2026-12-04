// 책에게 물어보기 — 답을 흘려 받는다(fetch + text/event-stream). 서버는 스포일러 규칙을 통과한 '끝난 문장'만
// 보낸다(app/services/rag.py 의 CiteFilter). 리더의 시트(ask.js)와 전체 화면(ask-page.js)이 함께 쓴다.
//   ask(url, {csrf, question, onText}) → 끝 이벤트(done)의 내용 {kind, answer, pages, id, building, question}
//   Off    : 흘려 받기를 쓸 수 없다(ReadableStream 없음 · 연결 실패 · 4xx/5xx · 다른 형식). 서버는 아직 답을 만들지 않았다.
//   Broken : 받다가 끊겼다. 서버가 이미 답을 저장했을 수 있으니 recover() 로 기록을 먼저 본다.
(() => {
  class Off extends Error {}
  class Broken extends Error {}

  const supported = () =>
    typeof fetch === 'function' && typeof ReadableStream === 'function' && typeof TextDecoder === 'function' &&
    typeof Response === 'function' && 'body' in Response.prototype;

  // 서버가 저장하는 모양과 같게: 공백을 하나로, 300자까지
  const normalize = q => String(q || '').trim().split(/\s+/).join(' ').slice(0, 300);

  // 받은 글에서 끝난 이벤트(빈 줄로 끝남)를 꺼내 onEvent(name, data) 로 넘기고, 아직 덜 온 꼬리를 돌려준다
  function drain(buf, onEvent) {
    let at;
    while ((at = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, at);
      buf = buf.slice(at + 2);
      let name = 'message', data = null;
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) name = line.slice(6).trim();
        else if (line.startsWith('data:')) data = (data == null ? '' : data + '\n') + line.slice(5).replace(/^ /, '');
      }
      if (data == null) continue;  // ': 주석' 같은 줄
      let parsed;
      try { parsed = JSON.parse(data); } catch { continue; }
      onEvent(name, parsed);
    }
    return buf;
  }

  async function ask(url, { csrf, question, onText = () => {} }) {
    if (!supported()) throw new Off('unsupported');
    let r;
    try {
      r = await fetch(url, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, Accept: 'text/event-stream' },
        body: JSON.stringify({ question }),
      });
    } catch {
      throw new Off('network');
    }
    const type = (r.headers && r.headers.get('content-type')) || '';
    if (!r.ok || !r.body || !type.includes('text/event-stream')) throw new Off(`http ${r.status}`);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = '', done = null;
    const onEvent = (name, data) => {
      if (name === 'text' && typeof data.text === 'string') onText(data.text);
      else if (name === 'done') done = data;
    };
    try {
      for (;;) {
        const { value, done: end } = await reader.read();
        if (end) break;
        buf = drain(buf + dec.decode(value, { stream: true }), onEvent);
      }
      drain(buf + dec.decode() + '\n\n', onEvent);
    } catch {
      throw new Broken('read');
    }
    if (!done) throw new Broken('no done');
    return done;
  }

  // 끊긴 뒤: 서버가 답을 저장했는지 기록에서 찾는다(맨 위가 같은 질문이고 afterId 보다 새것). 없으면 null
  async function recover(historyUrl, question, afterId) {
    try {
      const r = await fetch(historyUrl, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (!r.ok) return null;
      const top = ((await r.json()).items || [])[0];
      if (!top || !(top.id > afterId) || top.question !== normalize(question)) return null;
      return { kind: top.found ? 'ok' : 'not_found', answer: top.answer, pages: top.pages || [], id: top.id, question: top.question };
    } catch {
      return null;
    }
  }

  window.haedokAskStream = { ask, recover, supported, normalize, drain, Off, Broken };
})();
