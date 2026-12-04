# 소개 영상 · 기능 클립 출처

`haedok-demo.mp4`(첫 화면 소개 영상, 세로 720×1280, 약 31초)는 2026-12-01에 만든 광고 영상의 소리 없는 판이에요.
만드는 법과 원본은 `demo/film/`(README · `make.sh` · `index.html`)에 있어요.
`../clips/*.mp4`(첫 화면·사용법의 짧은 영상, 1200×900)는 2026-11-19에 로컬에서 실제로 돌려 녹화한 화면이에요.

- **소리: 없음.** 이 파일들에는 오디오 트랙이 없어요(`tests/test_intro.py`가 확인).
  음악이 있는 공유용 판은 저장소에 넣지 않았어요 — 음악은 Kevin MacLeod "EDM Detection Mode"
  (incompetech.com, Creative Commons: By Attribution 4.0)예요.
- **소개 영상의 화면:** 예시 계정(하린 · 민준 · 서연)과 샘플 독자(`app/services/showcase.py`)로 채운 로컬 앱을
  실제로 찍은 화면에 큰 글자와 움직임을 얹었어요. 앱 화면 자체는 고치지 않았어요.
- **계정·데이터(클립):** 예시 계정과 `scripts/readme_shots.py --seed`, `scripts/seed_*.py`로 심은 예시 데이터예요.
- **사진:** `scripts/readme_photos.py` · `scripts/showcase_photos.py`가 앱의 표지 그림으로 그린 합성 사진이에요(개인 사진 없음).
- **책 본문:** 김유정 「동백꽃」(1936). 작가가 1937년에 세상을 떠나 저작권이 끝난 작품으로, 위키문헌에서 앱이 불러온 본문이에요.
- **AI 답(클립):** 녹화 때 앱에 설정된 실제 AI 서비스가 돌려준 답을 고치지 않고 그대로 담았어요.
- **화면 속 표지:** 앱이 평소에 보여 주는 서점 표지 그대로예요.
- **글꼴:** Pretendard, Noto Serif KR — SIL Open Font License 1.1.
