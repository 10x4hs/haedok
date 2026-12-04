# 프로젝트 보고서

해독(偕讀) 팀 프로젝트 보고서와 그 재료예요.

| 파일 | 내용 |
|---|---|
| [`report.md`](report.md) | 보고서 원본(학교 양식 목차 + 디자인 문서 · ADR · 포스트모템 요소) |
| `report.docx` | 같은 내용의 Word 파일(A4, 표지 · 목차 필드 · 쪽 번호) — HWP 양식에 옮길 때 씀 |
| `report.pdf` | 같은 내용의 PDF(미리보기용) |
| [`TODO-before-submit.md`](TODO-before-submit.md) | 제출 전에 사람이 채우거나 확인할 항목 |
| [`research.md`](research.md) | 조사 노트 — 출처, 확인 여부, 저장소에서 잰 숫자 |
| `diagrams/*.mmd` → `img/fig*.png` | Mermaid 그림 원본과 렌더링 |
| `img/scr-*.jpg` | `docs/images/`의 예시 계정 스크린샷을 묶은 그림 |
| `img/chart-*.png` | 저장소 데이터(주별 커밋, 테스트 수)와 수익 가정으로 그린 차트(`tools/make_charts.py`) |

채울 자리는 [`TODO-before-submit.md`](TODO-before-submit.md)에 모아 두었어요.

## 다시 만들기

```bash
# 그림(Mermaid → PNG). 크롬이 없으면 PUPPETEER_EXECUTABLE 에 Chromium 경로
bash docs/report/tools/render_diagrams.sh
# 스크린샷 묶음 · 차트
uv run --no-project --with pillow python docs/report/tools/compose_screens.py
uv run --no-project --with matplotlib python docs/report/tools/make_charts.py
# report.md → report.docx · report.pdf (PDF 는 Playwright Chromium 필요)
uv run --no-project --with python-docx --with playwright --with pypdf python docs/report/tools/build.py
```

Word 로 열면 목차를 갱신할지 물어요. '예'를 누르면 Word 기준 쪽 번호로 다시 매겨져요.
