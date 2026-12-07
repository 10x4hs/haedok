// 신고 이유 고르기 — 한 줄 반응(reader.js)과 대결방 공유 문장(race.html)이 같이 쓴다.
// '신고' 버튼을 누르면 이유 버튼 줄이 펼쳐지고, 고르면 JSON 으로 보낸다.
// 이유 키는 서버(app/services/reports.py REASONS)와 같다. 이미 신고한 것도 서버는 조용히 성공으로 답한다.
// haedokReport(버튼, 주소, notify(글, 'success' | 'error'), 펼칠 곳(없으면 버튼 바로 뒤))
(() => {
  const REASONS = [['spam', '광고·도배'], ['abuse', '불쾌한 내용'], ['spoiler', '가리지 않은 스포일러'], ['other', '기타']];
  const csrf = () => (document.querySelector('meta[name="csrf"]') || {}).content || '';
  let seq = 0;

  const close = (btn, box, focus) => {
    box.remove();
    btn.setAttribute('aria-expanded', 'false');
    if (focus) btn.focus();
  };

  window.haedokReport = (btn, url, notify, where) => {
    const openId = btn.getAttribute('aria-controls');
    const open = openId && document.getElementById(openId);
    if (open) { close(btn, open, true); return; }          // 한 번 더 누르면 접는다

    const box = document.createElement('div');
    box.className = 'rp-pick'; box.id = `rpPick${++seq}`;
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', '신고 이유');
    const cap = document.createElement('span');
    cap.className = 'rp-cap'; cap.textContent = '어떤 문제가 있나요?';
    box.appendChild(cap);
    REASONS.forEach(([key, label]) => {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = label;
      b.addEventListener('click', async () => {
        box.querySelectorAll('button').forEach(x => { x.disabled = true; });
        const r = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() },
          body: JSON.stringify({ reason: key }),
        }).catch(() => null);
        const d = r ? await r.json().catch(() => ({})) : {};
        close(btn, box, false);
        if (r && r.ok) {
          btn.textContent = '신고함'; btn.disabled = true; btn.removeAttribute('aria-controls');
          notify('신고를 받았어요. 운영자가 살펴볼게요', 'success');
        } else {
          btn.focus();
          notify(typeof d.detail === 'string' ? d.detail : '신고하지 못했어요. 잠시 뒤에 다시 해 주세요', 'error');
        }
      });
      box.appendChild(b);
    });
    const cancel = document.createElement('button');
    cancel.type = 'button'; cancel.className = 'rp-cancel'; cancel.textContent = '취소';
    cancel.addEventListener('click', () => close(btn, box, true));
    box.appendChild(cancel);
    box.addEventListener('keydown', e => {
      if (e.key === 'Escape') { e.stopPropagation(); close(btn, box, true); }
    });

    btn.setAttribute('aria-expanded', 'true');
    btn.setAttribute('aria-controls', box.id);
    if (where) where.appendChild(box); else btn.after(box);
    box.querySelector('button').focus();
  };
})();
