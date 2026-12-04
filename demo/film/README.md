# 광고 영상

첫 화면의 소개 영상(`app/static/demo/haedok-demo.mp4`, 소리 없음)과 공유용 영상(음악 있음)을 만드는 곳이에요.
세로 1080×1920, 약 31초, 128 BPM 음악의 박마다 컷이 바뀌어요.

| 구간 | 내용 | 참고한 광고 |
|---|---|---|
| 0~11초 | 검은 화면에 굵은 낱말이 박마다. 3·2·1 은 흰 화면으로 뒤집혀요 | Apple "Don't Blink" |
| 11초 | 음악이 터지는 박에 분홍 화면 "함께" | |
| 12~25초 | 기울어진 앱 화면이 휙 들어오는 몽타주, 숫자는 세어 올라가요 | iPhone · MacBook 제품 영상 |
| 25초~ | 어둠 속에서 빛이 훑고 지나가며 偕讀 | Google Pixel 의 마무리 |

기법(글자 리듬 · 확대 · 색 뒤집기)만 따랐고, 다른 회사의 로고 · 영상 · 음악은 쓰지 않았어요.

## 만드는 법

`index.html` 의 `window.render(t)` 가 시간 t 만의 순수 함수라, 언제 찍어도 같은 그림이 나와요.
`render.py` 가 30fps 로 한 장씩 찍고 ffmpeg 가 묶어요.

**준비** — 예시 데이터가 든 앱을 8147번에 띄워요(README 의 '시드 세계'와 같아요):

```sh
export DATABASE_URL="sqlite+aiosqlite:///$PWD/scratch-film.db"
DWELL_SCALE=0.01 SECRET_KEY=film .venv/bin/uvicorn app.main:app --port 8147 &
.venv/bin/python scripts/readme_shots.py --seed "$DATABASE_URL"
for s in board races chat goals mileage posts; do .venv/bin/python scripts/seed_$s.py "$DATABASE_URL"; done
.venv/bin/python scripts/seed_showcase.py "$DATABASE_URL"
```

**만들기** — `demo/film/make.sh` (ffmpeg, uv, `playwright install chromium` 필요). 결과는 `demo/film/out/`.

글꼴 · 음악 · 찍은 화면은 저장소에 넣지 않아요(`make.sh` 가 받아 오고 다시 찍어요).

## 고치는 곳

- 낱말과 박: `index.html` 의 `WORDS`(도입) · `SHOTS`(몽타주). 숫자는 박 번호예요(한 박 0.46875초).
- 음악을 바꾸면 `BEAT`(60 ÷ BPM), `AUDIO_START`, `make.sh` 의 `START` 와 주소를 같이 바꿔요.
- 첫 화면 영상은 소리가 없어야 하고 길이는 30~50초여야 해요(`tests/test_intro.py`).

## 출처

- 음악: "EDM Detection Mode" Kevin MacLeod (incompetech.com), Creative Commons: By Attribution 4.0.
  공유용 영상을 올릴 때 이 줄을 설명란에 적어요. 첫 화면 영상에는 소리가 없어요.
- 글꼴: Pretendard, Noto Serif KR — SIL Open Font License 1.1.
- 화면: 예시 계정과 샘플 독자(`app/services/showcase.py`)로 채운 로컬 앱을 실제로 찍은 것.
- 책 본문: 김유정 「동백꽃」(1936, 저작권 만료).
