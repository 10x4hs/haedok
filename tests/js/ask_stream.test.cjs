// haedokAskStream(ask-stream.js) — 흘려 받은 답을 '끝난 문장' 단위로 그리는지, 끊기거나 못 쓰면 알맞은 오류를
// 던지는지. 가짜 fetch 와 손으로 미는 ReadableStream 으로 돌린다. 실행: node tests/js/ask_stream.test.cjs
'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../../app/static/ask-stream.js'), 'utf8');
const enc = new TextEncoder();

function load(fetchImpl, extra = {}) {
  const window = {};
  const ctx = {
    window, fetch: fetchImpl, ReadableStream, TextDecoder, Response, JSON, String, Error, Promise, ...extra,
  };
  vm.runInNewContext(SRC, ctx);
  return window.haedokAskStream;
}

// 손으로 미는 흐름: push(바이트) · end() · fail()
function pushable() {
  let ctl;
  const stream = new ReadableStream({ start(c) { ctl = c; } });
  return {
    stream,
    push: bytes => ctl.enqueue(bytes),
    end: () => ctl.close(),
    fail: () => ctl.error(new Error('끊김')),
  };
}

const sse = (event, data) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
const tick = () => new Promise(r => setImmediate(r));
const okResponse = stream => new Response(stream, { status: 200, headers: { 'content-type': 'text/event-stream; charset=utf-8' } });

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('끝난 문장마다 한 번씩 그린다 — 이벤트가 덜 왔으면 아무것도 그리지 않는다', async () => {
  const p = pushable();
  const S = load(async () => okResponse(p.stream));
  const shown = [];
  const run = S.ask('/s', { csrf: 't', question: '왜요?', onText: t => shown.push(t) });
  const first = enc.encode(sse('start', {}) + sse('text', { text: '김첨지는 비를 맞았어요 (1쪽).' }));
  // 한 이벤트를 반으로 — 한글 글자 바이트 가운데에서 자른다
  const cut = first.length - 9;
  p.push(first.slice(0, cut));
  await tick();
  assert.deepEqual(shown, [], '덜 온 문장은 그리지 않는다');
  p.push(first.slice(cut));
  await tick();
  assert.deepEqual(shown, ['김첨지는 비를 맞았어요 (1쪽).']);
  p.push(enc.encode(sse('text', { text: ' 아내가 아팠어요.' })));
  await tick();
  assert.deepEqual(shown, ['김첨지는 비를 맞았어요 (1쪽).', ' 아내가 아팠어요.']);
  const done = { kind: 'ok', answer: shown.join(''), pages: [1], id: 7, building: false, question: '왜요?' };
  p.push(enc.encode(sse('done', done)));
  p.end();
  assert.deepEqual(await run, done);
  assert.equal(shown.join(''), done.answer, '이어 붙인 글이 끝 이벤트의 답과 같다');
});

test('한 바이트씩 와도 같은 문장 · 같은 끝', async () => {
  const body = enc.encode(sse('start', {}) + sse('text', { text: '첫 문장이에요.' }) + sse('text', { text: '\n둘째 줄!' })
    + sse('done', { kind: 'ok', answer: '첫 문장이에요.\n둘째 줄!', pages: [2], id: 3 }));
  const p = pushable();
  const S = load(async () => okResponse(p.stream));
  const shown = [];
  const run = S.ask('/s', { csrf: 't', question: 'q', onText: t => shown.push(t) });
  for (const b of body) { p.push(Uint8Array.of(b)); }
  p.end();
  const done = await run;
  assert.deepEqual(shown, ['첫 문장이에요.', '\n둘째 줄!']);
  assert.equal(done.id, 3);
});

test('흘려 받기를 못 쓰면 Off — 서버가 아직 아무것도 안 했으니 예전 길로 가도 된다', async () => {
  const notFound = load(async () => new Response('{"detail":"Not Found"}', { status: 404, headers: { 'content-type': 'application/json' } }));
  await assert.rejects(notFound.ask('/s', { csrf: 't', question: 'q' }), e => e instanceof notFound.Off);
  const html = load(async () => new Response('<p>hi</p>', { status: 200, headers: { 'content-type': 'text/html' } }));
  await assert.rejects(html.ask('/s', { csrf: 't', question: 'q' }), e => e instanceof html.Off);
  const offline = load(async () => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(offline.ask('/s', { csrf: 't', question: 'q' }), e => e instanceof offline.Off);
  let called = false;
  const old = load(async () => { called = true; }, { ReadableStream: undefined });
  assert.equal(old.supported(), false);
  await assert.rejects(old.ask('/s', { csrf: 't', question: 'q' }), e => e instanceof old.Off);
  assert.equal(called, false, 'ReadableStream 이 없으면 부르지도 않는다');
});

test('끝 이벤트 없이 끊기면 Broken — 그 전에 온 문장은 그렸다', async () => {
  const p = pushable();
  const S = load(async () => okResponse(p.stream));
  const shown = [];
  const run = S.ask('/s', { csrf: 't', question: 'q', onText: t => shown.push(t) });
  p.push(enc.encode(sse('text', { text: '한 문장.' })));
  await tick();
  p.fail();
  await assert.rejects(run, e => e instanceof S.Broken);
  assert.deepEqual(shown, ['한 문장.']);

  const q = pushable();
  const S2 = load(async () => okResponse(q.stream));
  const run2 = S2.ask('/s', { csrf: 't', question: 'q' });
  q.push(enc.encode(sse('start', {})));
  q.end();
  await assert.rejects(run2, e => e instanceof S2.Broken);
});

test('recover — 맨 위 기록이 같은 질문이고 더 새것일 때만 저장된 답으로 쓴다', async () => {
  const items = [{ id: 9, question: '왜 울어요?', answer: '비가 와서요 (1쪽).', pages: [1], found: true }];
  const S = load(async () => new Response(JSON.stringify({ items }), { status: 200, headers: { 'content-type': 'application/json' } }));
  const plain = x => JSON.parse(JSON.stringify(x));  // vm 안에서 만든 객체라 모양만 비교한다
  assert.deepEqual(plain(await S.recover('/h', '  왜   울어요? ', 8)),
    { kind: 'ok', answer: '비가 와서요 (1쪽).', pages: [1], id: 9, question: '왜 울어요?' });
  assert.equal(await S.recover('/h', '왜 울어요?', 9), null, '이미 본 기록이면 아니다');
  assert.equal(await S.recover('/h', '다른 질문', 0), null);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try {
      await fn();
      console.log(`ok - ${name}`);
    } catch (e) {
      failed++;
      console.log(`not ok - ${name}\n${e && e.stack}`);
    }
  }
  process.exit(failed ? 1 : 0);
})();
