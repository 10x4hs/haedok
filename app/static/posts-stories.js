// 동그라미(스토리) 넘겨 보기 — 커뮤니티 · 둘러보기의 동그라미 줄([data-stories])에서 사람을 누르면
// 그 사람의 최근 게시물을 전체 화면으로 넘겨 본다(/stories/{id} JSON, app/services/feed.py story_slides).
// 한 장에 5초(글이 길면 조금 더), 왼쪽 1/3을 누르면 이전 · 나머지는 다음, 꾹 누르면 멈춤,
// 아래로 밀거나 Esc · ✕ 로 닫기. 한 사람이 끝나면 줄의 다음 사람으로. JS 가 없으면 링크 그대로(/p/{id}).
(() => {
  const row = document.querySelector('[data-stories]');
  if (!row || typeof HTMLDialogElement === 'undefined') return;

  const SLIDE_MS = 5000, LONG_MS = 7000, HOLD_MS = 220;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeImg = u => (typeof u === 'string' && (u.startsWith('https://') || u.startsWith('/'))) ? u : '';

  const dlg = document.createElement('dialog');
  dlg.className = 'st';
  dlg.setAttribute('aria-label', '최근 게시물 넘겨 보기');
  dlg.innerHTML = `
    <div class="st-in">
      <div class="st-stage" aria-hidden="true"><img class="st-bg" alt=""><img class="st-img" alt=""></div>
      <div class="st-top">
        <div class="st-bars" data-bars></div>
        <header class="st-head">
          <a class="st-who" data-who><span class="st-face" data-face></span><b data-name></b><span class="ps-sample" data-sample hidden>샘플</span><time data-when></time></a>
          <button type="button" class="st-pause" data-pause aria-label="멈춤" aria-pressed="false"><svg class="i-pause" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/></svg><svg class="i-play" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z"/></svg></button>
          <button type="button" class="st-x" data-close aria-label="닫기">✕</button>
        </header>
      </div>
      <button type="button" class="st-tap prev" data-prev aria-label="이전 게시물"></button>
      <button type="button" class="st-tap next" data-next aria-label="다음 게시물"></button>
      <div class="st-cap">
        <p class="st-book"><b data-title></b><span data-author></span></p>
        <p class="st-meta" data-meta></p>
        <p class="st-text" data-text></p>
        <a class="st-open" data-open>게시물 보기</a>
      </div>
      <p class="sr" aria-live="polite" data-live></p>
    </div>`;
  document.body.append(dlg);
  const $ = s => dlg.querySelector(s);
  const bars = $('[data-bars]'), img = $('.st-img'), bg = $('.st-bg');

  let queue = [], qi = 0, data = null, si = 0, timer = 0, started = 0, left = 0, paused = false, loading = 0;
  const cache = new Map();

  async function load(id) {
    if (cache.has(id)) return cache.get(id);
    const r = await fetch(`/stories/${id}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
    if (!r.ok) throw new Error(String(r.status));
    const j = await r.json();
    cache.set(id, j);
    return j;
  }

  function markSeen(li) {
    if (!li || !Number(li.dataset.newest)) return;
    let seen = {};
    try { seen = JSON.parse(localStorage.getItem('ps-seen') || '{}') || {}; } catch (_) { seen = {}; }
    seen[li.dataset.story] = Number(li.dataset.newest);
    try { localStorage.setItem('ps-seen', JSON.stringify(seen)); } catch (_) { /* 비공개 창 */ }
    li.classList.add('seen');
  }

  function stop() { clearTimeout(timer); timer = 0; }

  function run(ms) {
    stop();
    left = ms;
    started = performance.now();
    const fill = bars.children[si]?.firstElementChild;
    if (fill) {
      fill.style.transition = 'none';
      fill.style.transform = `scaleX(${1 - ms / dur()})`;
      fill.getBoundingClientRect();
      fill.style.transition = `transform ${ms}ms linear`;
      fill.style.transform = 'scaleX(1)';
    }
    timer = setTimeout(next, ms);
  }

  function dur() {
    const s = data?.slides[si];
    return s && s.text && s.text.length > 70 ? LONG_MS : SLIDE_MS;
  }

  function pause(on) {
    if (on === paused || !data) return;
    paused = on;
    $('[data-pause]').setAttribute('aria-pressed', String(on));
    $('[data-pause]').setAttribute('aria-label', on ? '다시 재생' : '멈춤');
    dlg.classList.toggle('paused', on);
    const fill = bars.children[si]?.firstElementChild;
    if (on) {
      stop();
      left = Math.max(0, left - (performance.now() - started));
      if (fill) {
        const now = getComputedStyle(fill).transform;
        fill.style.transition = 'none';
        fill.style.transform = now === 'none' ? 'scaleX(0)' : now;
      }
    } else {
      run(left || dur());
    }
  }

  function paint() {
    const s = data.slides[si];
    const u = data.user;
    Array.from(bars.children).forEach((b, i) => {
      const f = b.firstElementChild;
      f.style.transition = 'none';
      f.style.transform = `scaleX(${i < si ? 1 : 0})`;
    });
    const src = safeImg(s.img);
    dlg.classList.toggle('is-cover', !s.photo);
    dlg.classList.toggle('no-img', !src);
    img.src = src; bg.src = src;
    img.alt = s.photo ? `${u.name}님이 올린 사진 · ${s.title}` : `${s.title} 표지`;
    $('[data-title]').textContent = s.title;
    $('[data-author]').textContent = s.author ? ` · ${s.author}` : '';
    $('[data-meta]').textContent = [s.rating ? '★'.repeat(s.rating) : '', s.status].filter(Boolean).join('  ');
    $('[data-text]').textContent = s.text || '';
    $('[data-when]').textContent = s.when || '';
    $('[data-open]').href = s.href;
    $('[data-live]').textContent = `${u.name} · ${si + 1}/${data.slides.length} · ${s.title}`;
    if (!paused) run(dur());
  }

  async function openUser(i) {
    const li = queue[i];
    if (!li) return close();
    qi = i;
    const ticket = ++loading;
    dlg.classList.add('loading');
    try {
      const j = await load(li.dataset.story);
      if (ticket !== loading) return;
      data = j; si = 0;
    } catch (_) {
      if (ticket !== loading) return;
      dlg.classList.remove('loading');
      return i + 1 < queue.length ? openUser(i + 1) : close();
    }
    dlg.classList.remove('loading');
    bars.innerHTML = data.slides.map(() => '<span class="st-bar"><i></i></span>').join('');
    const face = li.querySelector('.avatar');
    $('[data-face]').innerHTML = face ? face.outerHTML : '';
    $('[data-name]').textContent = data.user.name;
    $('[data-sample]').hidden = !data.user.sample;
    $('[data-who]').href = `/u/${data.user.id}`;
    markSeen(li);
    // 다음 사람을 미리 받아 둔다
    const nx = queue[i + 1];
    if (nx) load(nx.dataset.story).catch(() => {});
    paint();
  }

  function next() {
    if (!data) return;
    if (si + 1 < data.slides.length) { si++; paint(); return; }
    if (qi + 1 < queue.length) { openUser(qi + 1); return; }
    close();
  }

  function prev() {
    if (!data) return;
    if (si > 0) { si--; paint(); return; }
    if (qi > 0) {
      const i = qi - 1;
      load(queue[i].dataset.story).then(j => { openUser(i).then(() => { si = j.slides.length - 1; paint(); }); }).catch(() => openUser(i));
      return;
    }
    paint(); // 처음이면 이 장을 다시
  }

  function close() {
    stop();
    loading++;
    paused = false;
    dlg.classList.remove('paused', 'loading');
    if (dlg.open) dlg.close();
    data = null;
  }

  row.addEventListener('click', e => {
    const li = e.target.closest('li[data-story]');
    if (!li || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    queue = Array.from(row.querySelectorAll('li[data-story]'));
    dlg.showModal();
    document.documentElement.classList.add('st-lock');
    openUser(queue.indexOf(li));
  });

  dlg.addEventListener('close', () => { stop(); document.documentElement.classList.remove('st-lock'); });
  $('[data-close]').addEventListener('click', close);
  $('[data-pause]').addEventListener('click', () => pause(!paused));
  $('[data-next]').addEventListener('click', () => { if (!held) next(); });
  $('[data-prev]').addEventListener('click', () => { if (!held) prev(); });
  dlg.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); prev(); }
    else if (e.key === ' ') { e.preventDefault(); pause(!paused); }
  });

  // 꾹 누르면 멈춤(떼면 다시), 아래로 밀면 닫기
  let held = false, holdT = 0, y0 = null, x0 = null;
  dlg.addEventListener('pointerdown', e => {
    if (e.target.closest('a, [data-close], [data-pause]')) return;
    held = false; y0 = e.clientY; x0 = e.clientX;
    holdT = setTimeout(() => { held = true; pause(true); }, HOLD_MS);
  });
  const release = e => {
    clearTimeout(holdT);
    if (y0 !== null && e.clientY - y0 > 90 && Math.abs(e.clientX - x0) < 80) { y0 = null; close(); return; }
    y0 = null;
    if (held) { pause(false); setTimeout(() => { held = false; }, 0); }
  };
  dlg.addEventListener('pointerup', release);
  dlg.addEventListener('pointercancel', release);
  document.addEventListener('visibilitychange', () => { if (dlg.open && document.hidden) pause(true); });
})();
