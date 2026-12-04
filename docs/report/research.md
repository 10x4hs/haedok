# 보고서 조사 노트

해독(偕讀) 프로젝트 보고서(`report.md`)를 쓰기 전에 모은 자료다. 출처마다 한 줄 요약과, 보고서에서 어디에 썼는지를 적었다.
조사일: 2026-12-04. 도구: `agent-reach web read/search`(Exa · Jina), 기본 웹 검색. Exa 검색은 도중에 요청 한도(약 1시간)에 걸려, 뒤쪽 비교 서비스 조사는 기본 웹 검색으로 이어 했다.

표시: ✅ 원문에서 직접 확인 · ⚠️ 2차 자료(기사 · 요약)로만 확인 · ❓ 확인하지 못함

---

## 1. 개발 문서 쓰는 법 — 실리콘밸리 회사들의 형식

| # | 출처 | 핵심 | 보고서에서 빌린 것 |
|---|---|---|---|
| D1 ✅ | Malte Ubl, "Design Docs at Google" (2020) — https://www.industrialempathy.com/posts/design-docs-at-google/ | 디자인 문서의 뼈대: Context and scope → **Goals and non-goals**(비목표는 "목표가 될 법했지만 일부러 뺀 것") → The actual design(시스템 맥락 그림 · API · 데이터 저장) → **Alternatives considered**(대안마다 트레이드오프) → **Cross-cutting concerns**(보안 · 개인정보 · 관측성). 큰 프로젝트는 10~20쪽이 알맞다. | 1.2 목표/비목표 표, 3.5 고려한 대안, 3.2 보안 · 개인정보 |
| D2 ✅ | Amazon PR/FAQ — https://workingbackwards.com/concepts/working-backwards-pr-faq-process/ | 만들기 전에 보도자료(PR)와 FAQ를 먼저 쓴다(Working Backwards). FAQ는 외부(고객) 질문과 내부(재무 · 운영 등) 질문으로 나누고, 낙관적이되 현실적이어야 한다. | 1.3 "누가 · 왜 쓰는가"를 고객 문장으로 먼저 쓰기, 4.1 남은 질문 |
| D3 ✅ | Amazon 2017 주주 서한(Six-Page Narratives) — https://www.aboutamazon.com/news/company-news/2017-letter-to-shareholders | 슬라이드 대신 서술형 6쪽 메모를 회의 시작에 함께 읽는다. 좋은 메모는 하루 이틀이 아니라 한두 주가 걸린다는 "범위에 대한 현실적 기대"가 중요하다. | 본문을 표 나열이 아니라 서술(-다 체 문단)로 쓰는 원칙 |
| D4 ✅ | Rust RFC 템플릿 — https://raw.githubusercontent.com/rust-lang/rfcs/master/0000-template.md | Summary · Motivation · Guide-level · Reference-level explanation · **Drawbacks** · **Rationale and alternatives** · **Prior art** · Unresolved questions · Future possibilities. | 1.3 기존 시스템(Prior art), 4.1 한계(Drawbacks), 4.2 제언(Future possibilities) |
| D5 ✅ | Gergely Orosz, "Scaling Engineering Teams via RFCs" (Uber) — https://blog.pragmaticengineer.com/scaling-engineering-teams-via-writing-things-down-rfcs/ | Uber의 RFC 템플릿(백엔드): 승인자 · 요약 · 아키텍처 변경 · 서비스 SLA · 의존성 · 부하/성능 테스트 · 보안 · **Testing & rollout** · **Metrics & monitoring**. 모바일/웹은 UI & UX · 네트워크 · 접근성 · 분석이 더해진다. | 3.6.9 테스트 · 출시, 3.2 기능 스위치(롤아웃) |
| D6 ✅ | Michael Nygard, "Documenting Architecture Decisions" (2011) — https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions · https://adr.github.io/ | ADR = 짧은 문서 하나에 결정 하나: Title · Context · Decision("We will …") · Status(제안/채택/대체됨) · **Consequences**(좋은 것만이 아니라 모든 결과). 뒤집힌 결정도 지우지 않고 "superseded"로 남긴다. | 3.5.6 설계 결정 기록(ADR 표 — 상태 열 포함, 되돌린 결정도 기록) |
| D7 ✅ | Google SRE Book 15장 "Postmortem Culture" — https://sre.google/sre-book/postmortem-culture/ | 포스트모템 = 사건 · 영향 · 대응 · 근본 원인 · 재발 방지 조치의 기록. 사용자에게 보이는 장애, 데이터 손실, 롤백 같은 개입이 있으면 쓴다. **비난 없는(blameless)** 글쓰기: 사람이 아니라 시스템의 원인을 찾는다. | 3.6.10 장애 회고(사건마다 영향 · 원인 · 조치 · 배운 점) |
| D8 ✅ | Google SRE Book 27장 "Reliable Product Launches at Scale" — https://sre.google/sre-book/reliable-product-launches/ | 출시 조정(LCE)과 **출시 체크리스트**(구조 · 의존성 · 용량 · 장애 모드 · 클라이언트 동작 · 롤아웃 계획), 점진적 출시와 기능 플래그. | 3.6.9 배포 전 점검표, 기능 스위치 설명 |
| D9 ✅ | Figma 엔지니어링 블로그, "How Figma's multiplayer technology works" — https://www.figma.com/blog/how-figmas-multiplayer-technology-works/ | 출시한 기능의 사후 기술 글: 배경 → 검토한 방식(OT · CRDT)과 버린 이유 → 실제 구조 → 핵심 교훈. | 3.5 실시간(소켓 대신 폴링) 서술 방식 |

**뽑은 공통 패턴** — 맥락/범위 → 목표 · 비목표 → 설계(그림) → 고려한 대안과 트레이드오프 → 보안 · 개인정보 같은 횡단 관심사 → 테스트 · 출시 · 지표 → 위험 · 한계 → 장애 회고(비난 없이) → 남은 질문 · 다음 단계.

## 2. 설계 결정의 근거

### 2.1 읽기 속도 (쪽 읽기 시간 3~60초 규칙, `app/services/pace.py`)

| # | 출처 | 확인한 내용 |
|---|---|---|
| R1 ✅ | Brysbaert, M. (2019). How many words do we read per minute? A review and meta-analysis of reading rate. *Journal of Memory and Language*, 109, 104047. https://doi.org/10.1016/j.jml.2019.104047 (본문: https://gwern.net/doc/psychology/linguistics/2019-brysbaert.pdf) | 190개 연구(18,573명) 메타분석. 영어 성인 묵독 평균 논픽션 238 wpm, 픽션 260 wpm. **한국어는 5개 묵독 연구에서 226 wpm, 낭독 133 wpm**(Table 5). |
| R2 ✅ | Trauzettel-Klosinski, S., Dietz, K., & IReST Study Group (2012). Standardized Assessment of Reading Performance: The New International Reading Speed Texts IReST. *IOVS*, 53(9), 5452. https://iovs.arvojournals.org/article.aspx?articleid=2166061 | 17개 언어 낭독 평균 184 단어/분, **370 ± 80 음절/분**, 863 글자/분. |
| R3 ✅ | Rayner, K., Schotter, E. R., Masson, M. E. J., Potter, M. C., & Treiman, R. (2016). So Much to Read, So Little Time. *Psychological Science in the Public Interest*, 17(1), 4–34. https://journals.sagepub.com/doi/10.1177/1529100615623267 | 속도와 이해는 맞바꾸는 관계다. 250 wpm에서 500~750 wpm으로 두세 배 빨리 읽으면서 같은 이해를 유지하기는 어렵다. → '평균의 1.5배'를 넘는 속도는 훑어 넘기기로 본다. |
| R4 ✅ | Legge, G. E., & Cheung, S.-H. (2004). Psychophysics of Reading: Implications for Displaying Text. SID 04 Digest (Invited Paper 49.1). https://legge.psych.umn.edu/sites/legge.psych.umn.edu/files/2020-08/Legge%20Cheung%202004%20Psychophysics%20of%20reading-%20Implications%20for%20displaying%20text.pdf | 대비가 높은 글자는 **임계 글자 크기(약 0.25도) 위에서는 읽기 속도가 글자 크기와 무관**하다. → 쪽 읽기 시간에 글자 크기를 넣지 않는다. |
| R5 ❓ | Carver(1992)의 훑어읽기 450 wpm | `pace.py` 주석에만 있고 원문은 이번에 확인하지 못했다. 보고서에서는 R3으로 대신 근거를 댄다. |

**계산 확인** — 한국어 226 어절/분 × 어절당 약 2.8음절 ≈ 630음절/분(어절당 음절 수는 코드 주석의 값, ❓ 원출처 미확인). 낭독 133 × 2.8 ≈ 370음절/분으로 R2의 다언어 평균과 맞는다. 규칙은 이 평균의 약 1.5배(한글 분당 1,000자, 영어 분당 400단어)다.

### 2.2 RAG · 스포일러 가드 · AI 평가

| # | 출처 | 확인한 내용 | 보고서에서 |
|---|---|---|---|
| A1 ✅ | Lewis, P. et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020. https://arxiv.org/abs/2005.11401 | RAG = 사전학습 모델(파라메트릭 기억) + 검색 가능한 벡터 색인(비파라메트릭 기억). | 3.5.4 책에게 물어보기 |
| A2 ✅ | OWASP Top 10 for LLM Applications 2025 — LLM08 Vector and Embedding Weaknesses. https://genai.owasp.org/llmrisk/llm082025-vector-and-embedding-weaknesses/ | 접근 제어가 맞지 않으면 임베딩을 통해 민감한 내용이 새어 나간다. 대책: **권한을 아는(permission-aware) 벡터 저장소**, 데이터셋의 논리적 분할. | 스포일러 가드를 "권한 = 내가 읽은 쪽"인 접근 제어로 설명 |
| A3 ✅ | OWASP LLM02:2025 Sensitive Information Disclosure. https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/ | 모델 출력으로 민감 정보가 드러나는 위험, 입력 검증 · 정제. | 답의 쪽 표시 정리(`clean_cites`)를 출력 검증으로 설명 |
| A4 ✅ | Es, S. et al. (2023). Ragas: Automated Evaluation of Retrieval Augmented Generation. https://arxiv.org/abs/2309.15217 | 정답 없이도 RAG의 검색 · 생성 품질을 재는 평가 틀(문맥 관련성 · 충실성 등). | `scripts/eval_rag.py`(검색 재현율 · 답 낱말 · 유출 0건)를 같은 맥락의 자체 평가로 소개 |
| A5 ✅ | pgvector README — https://github.com/pgvector/pgvector | Postgres 안에서 정확/근사 최근접 검색, 코사인 거리 연산자 `<=>`, ACID · JOIN 등 Postgres 기능을 그대로 쓴다. | 3.2.2 벡터를 같은 DB에 둔 이유 |

### 2.3 서버리스 + Postgres, 실시간, PWA

| # | 출처 | 확인한 내용 | 보고서에서 |
|---|---|---|---|
| P1 ✅ | Vercel Functions Limits — https://vercel.com/docs/functions/limitations | 요청 본문 기본 **4.5 MB**, 최대 실행 시간은 플랜 · 설정에 따른다(문서 기준 Hobby 기본 300초). 이 프로젝트는 `vercel.json`에서 `maxDuration: 60`으로 정했다. | 업로드 4 MB, AI 시간 예산 40초의 근거 |
| P2 ✅ | Vercel KB, "Do Vercel Functions support WebSocket connections?" — https://vercel.com/kb/guide/do-vercel-serverless-functions-support-websocket-connections | **2026-12 현재 Vercel Functions는 WebSocket을 공개 베타로 지원**(Fluid Compute). | 폴링을 고른 이유는 "소켓이 안 돼서"가 아니라 "인스턴스마다 메모리 브로커가 따로라서"임을 정확히 적음. 공유 브로커 + 소켓을 제언에 넣음 |
| P3 ✅ | Neon, Connection pooling — https://neon.com/docs/connect/connection-pooling | 풀러(PgBouncer)는 최대 10,000 연결, 웹 · 서버리스 앱은 풀 연결, **스키마 마이그레이션 · LISTEN/NOTIFY는 직접 연결**. | 운영 마이그레이션을 `DATABASE_URL_UNPOOLED`로 하는 이유 |
| P4 ✅ | web.dev, "What are Progressive Web Apps?" — https://web.dev/articles/what-are-pwas | 하나의 코드베이스로 모든 기기에 닿고, 설치하면 홈 화면 · 독립 창에서 앱처럼 동작한다. | 3.3.2 네이티브 앱 대신 PWA |
| P5 ✅ | Chrome Developers, Trusted Web Activity — https://developer.chrome.com/docs/android/trusted-web-activity | TWA는 Custom Tabs 기반 프로토콜로 PWA를 안드로이드 앱 안에서 연다(Bubblewrap · Digital Asset Links). | Android APK(TWA)와 `/.well-known/assetlinks.json` |

## 3. 비슷한 서비스 (1.3 기존 시스템과의 차이점)

| # | 서비스 | 확인한 사실 | 출처 |
|---|---|---|---|
| C1 ✅ | StoryGraph — Buddy Reads(2022-01), Readalongs(2023-11) | Buddy read는 최대 15명, **책의 특정 지점에 반응을 남기면 친구가 그 지점까지 읽기 전에는 보이지 않는다**. Readalong은 최대 1,000명, 구간별 포럼을 그 지점에 도달할 때까지 잠글 수 있다. | https://roadmap.thestorygraph.com/changelog/buddy-reads- · https://roadmap.thestorygraph.com/changelog/readalongs- · https://thestorygraph.freshdesk.com/support/solutions/articles/79000141943 |
| C2 ✅ | Fable | 북클럽에 시작 · 끝 등 **마일스톤**을 자동으로 만들고, 장(chapter)별 **스포일러 없는 토론방**을 둔다. 읽기 목표 · 통계도 있다. | https://help.fable.co/article/73-how-do-i-create-milestones-for-my-bookclub · https://help.fable.co/article/88-what-are-rooms · https://fable.co/ |
| C3 ⚠️ | Goodreads | 2013-03-28 아마존이 인수 발표. 당시 회원 1,600만 명, 북클럽 3만여 개(보도 기준). 연간 Reading Challenge는 '읽음'으로 표시한 책 권수를 센다(사용자가 직접 표시, 커뮤니티 글로 확인). | https://press.aboutamazon.com/2013/3/amazon-com-to-acquire-goodreads · https://techcrunch.com/2013/03/28/amazon-acquires-social-reading-site-goodreads/ · https://www.goodreads.com/topic/show/1211731-how-do-i-do-things-on-goodreads?page=2 |
| C4 ⚠️ | 밀리의 서재 | 2016년 설립, 2017년 월정액 전자책 구독 시작(국내 첫 전자책 구독으로 소개됨). 전자책 · 오디오북 · 웹소설 무제한, 이용자 글쓰기 공간 '밀리로드'. 보유 권수 · 가격은 시점마다 다르게 보도돼 보고서에 숫자를 쓰지 않음. | https://byline.network/2020/09/8-73/ · https://apps.apple.com/kr/app/id1213788923 |
| C5 ✅ | 리디셀렉트 | 매달 고른 신간 · 베스트셀러를 무제한으로 보는 구독형 전자책 서비스. | https://ridihelp.ridibooks.com/support/solutions/articles/154000208053 · https://select.ridibooks.com/intro |
| C6 ⚠️ | 그믐 | 장강명 작가 등이 만든 무료 온라인 독서모임 플랫폼. 모임은 최대 29일, 책 이야기만 나눈다(2022~2024 기사 기준, 현재 운영 방식 미확인). | https://view.asiae.co.kr/article/2022071807255266164 |

**정리** — '앞서 읽은 사람의 반응을 내 위치까지만 보여 주는' 기능은 StoryGraph · Fable이 이미 한다. 해독이 다른 점은 (1) 진도를 **사용자가 적는 쪽 번호가 아니라 서버가 잰 읽은 시간으로 인정**한다는 것, (2) 저작권이 끝난 한국어 고전을 **앱 안에서 바로** 읽는다는 것, (3) 그 인정된 진도로 **대결 · 마일리지 · 목표**가 공정하게 돌아간다는 것, (4) AI 답변도 같은 스포일러 경계(읽은 쪽까지)를 지킨다는 것이다. StoryGraph · Fable의 진도가 정확히 어떻게 기록되는지(직접 입력인지)는 공식 문서에서 확인하지 못했다 ❓ — 보고서에는 "확인한 범위에서 시간 검증은 보이지 않는다"로만 적었다.

## 4. 동기 부분의 통계

| # | 출처 | 확인한 내용 |
|---|---|---|
| M1 ⚠️ | 문화체육관광부, 「2023 국민 독서실태 조사」(2024-04-18 발표) — https://www.mcst.go.kr/kor/s_notice/press/pressView.jsp?pSeq=21011 | 성인 연간 종합독서율 43.0%(1994년 조사 이래 최저), 종합독서량 3.9권, 학생 95.8%. (보도자료 페이지는 검색 결과로 확인, 원문 PDF는 열지 않음) |
| M2 ⚠️ | 문화체육관광부, 「2025 국민 독서실태 조사」(2026-03 발표) — https://www.mcst.go.kr/kor/s_notice/press/pressView.jsp?pSeq=22278 · https://www.newdaily.co.kr/site/data/html/2026/03/06/2026030600138.html | 성인 종합독서율 38.5%(처음으로 40% 아래), 독서량 2.4권, 학생 94.6%. 20대 75.3%로 성인 중 가장 높고 '독서 공유(텍스트힙)' 흐름이 언급됨. |

## 5. 저장소 안에서 잰 숫자 (보고서의 숫자는 모두 여기서)

브랜치 `10x4hs/hardening`(PR #66, 2026-12-04 기준)을 임시 폴더에 풀어 직접 쟀다.

| 항목 | 값 | 잰 방법 |
|---|---|---|
| 테스트 | 701개 수집, **700 통과 · 1 건너뜀**(Pillow 미설치 환경), 약 147초 | `pytest -q` (PR #66 본문은 701 통과 — Pillow가 있는 환경) |
| 정적 분석 | 오류 0 | `ruff check .` |
| 테스트 함수 | 657개(`def test_`), 매개변수화로 701개 수집 | `grep` / `pytest --co` |
| 라우트 | HTTP 라우트 168개(고유 경로 147개, FastAPI 자동 문서 화면 · 정적 파일 마운트 제외) + WebSocket 1개. 그중 JSON API(`/api/…`) 37개 · 관리자(`/admin…`) 24개 · 화면 등 나머지 107개 | 앱을 import해 라우터를 펼쳐 셈 |
| DB 테이블 | 50개 | `Base.metadata.tables` |
| 마이그레이션 | 20개 | `migrations/versions/*.py` |
| 코드 줄 수 | 앱 Python 18,970 · 템플릿 HTML 4,911(80개) · JS 4,668(25개) · CSS 3,817(17개) · 테스트 Python 13,247(72개) · 스크립트 4,130 · 마이그레이션 1,375 | `wc -l` |
| 서비스 모듈 | 30개(`app/services/*.py`, `__init__` 제외) | `ls` |
| 커밋 | 278개(병합 커밋 포함), 병합 제외 178개 중 160개에 Claude 공동 작성 표시 | `git rev-list`, `Co-Authored-By` 트레일러 |
| 기간 | 2026-09-11 첫 커밋 ~ 2026-12-04 | `git log` |
| PR | 병합 55개(#1~#65 중), 열린 PR #66 포함 | `gh pr list --state merged` |
| RAG 평가(가짜 공급자) | 질문 17개 · 검색 10/17 · **스포일러 유출 0건(14번 확인)** | `AI_PROVIDER=fake python scripts/eval_rag.py` |
| 고전 카탈로그 | 1,376권 | `app/data/catalog.json` 길이 |

실사용자 수 · 설문 · 운영 지표는 저장소에 없고, 보고서에도 지어내지 않았다.

---

# v2 추가 조사 (2026-12-04)

v1을 검토한 뒤 받은 요구(수익 모델, 더 많은 보고서 형식, AI 활용의 근거, 그림 재설계)에 맞춰 새로 연 자료다. 모두 직접 열어 본 것만 적었다. 도구: `agent-reach web read/search`, 중간에 한도(1시간)에 걸린 뒤로는 `curl`로 페이지를 받아 본문을 뽑았다.

## 7. 새로 읽은 문서와 빌린 것

### 7.1 엔지니어링 설계 문서 · RFC · 공개 회고 (11건)

| # | 문서 | 빌린 것 |
|---|---|---|
| D10 ✅ | Kubernetes KEP 템플릿 — https://github.com/kubernetes/enhancements/blob/master/keps/NNNN-kep-template/README.md | Goals / Non-Goals, Risks and Mitigations, Test Plan, Graduation Criteria, Production Readiness Review, Drawbacks → 표 3(목표 · 비목표), 표 23(위험), 3.6.6(테스트) |
| D11 ✅ | PEP 1 — https://peps.python.org/pep-0001/ | Rejected Ideas(기각한 생각과 이유를 남긴다), Security Implications, How to Teach This → 표 15의 '대체됨' 행, 3.7.5의 '설명할 수 있는 코드' |
| ✅ | Go 제안서 템플릿 — https://github.com/golang/proposal/blob/master/design/TEMPLATE.md | Abstract → Background → Proposal → Rationale(대안과 트레이드오프) → Compatibility → Implementation → Open issues. '결론 먼저'와 '잃은 것' 열 |
| ✅ | Chromium 디자인 문서 목록 — https://www.chromium.org/developers/design-documents/ | 다른 문서가 전제하는 '기초 개념 문서'를 먼저 둔다 → 보고서 앞의 '용어' 절(표 2) |
| ✅ | GitLab Architecture Design Workflow — https://handbook.gitlab.com/handbook/engineering/architecture/workflow/ | 설계 문서를 MR로 관리, 상태(proposed · accepted · ongoing · implemented · rejected) → 표 15의 상태 열(채택 · 제안 · 대체됨 · 임시) |
| D14 ✅ | GitLab 2017 DB 장애 회고 — https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/ | 원인을 "5 Whys"로 파고들기, 복구 개선 항목을 이슈로 → 3.6.9 |
| D13 ✅ | Cloudflare 2019-07-02 장애 — https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/ | "큰 장애는 대개 여러 원인이 겹친다", 무슨 일 → 원인 → 이후 조치 순서 → 3.6.9 |
| ✅ | GitHub 2018-10-21 사후 분석 — https://github.blog/news-insights/company-news/oct21-post-incident-analysis/ | 분 단위 시간표와 다음 단계. 해독은 시간표 대신 날짜 · PR 단위로 적었다(규모가 작아서) |
| D12 ✅ | Stripe, Online migrations at scale — https://stripe.com/blog/online-migrations | 이중 쓰기 4단계 → '더하기만 하는 마이그레이션'의 근거(3.2.2) |
| D15 ✅ | Notion, Sharding Postgres — https://www.notion.com/blog/sharding-postgres-at-notion | 번호 붙인 결정(Decision 1, 2 …), "검증은 다른 사람이 해야 같은 실수를 두 번 하지 않는다", Difficult lessons learned → 표 21(독립 리뷰), 3.6.9 |
| ✅ | 토스, 엔지니어링 노트 1 — https://toss.tech/article/engineering-note-1 | 문제 → 해결 방법 → 장점과 한계, 세 칸 구조의 한국어 기술 글 → 각 절을 결론 · 근거 · 잃은 것으로 |
| ✗ | 우아한형제들 기술 블로그 — https://techblog.woowahan.com/7835/ | 자동 요청이 차단되어 열지 못했다(보안 페이지) |
| ✗ | 당근 테크 블로그(Medium) | Cloudflare 확인 페이지에 막혀 본문을 열지 못했다. 검색 결과 요약만 봤으므로 인용하지 않았다 |

### 7.2 국내 학생 · 캡스톤 보고서 (3건 + 학교 샘플)

| # | 문서 | 빌린 것 |
|---|---|---|
| K1 ✅ | Tesify, 캡스톤디자인 결과보고서 작성법 2026 — https://tesify.cc/capstone-design-gyeolgwa-bogoseo-2026/ | 요구사항 → 대안 → 구현 → 시험의 추적성, 요구사항 번호(R-01)와 시험의 1:1 대응, 충족 · 미달의 솔직한 구분, AI는 평가 대상(설계 판단)을 대신하지 않는다 → 표 4, 3.7 |
| K2 ✅ | 김동혁, GBSW 통합관리시스템(경북소프트웨어마이스터고) — https://yaki.kr/portfolio/gbsw-platform | 한 줄 소개, 3계층 구조, 번호 매긴 '동작 흐름', '기술적 포인트'(다층 방어, DB 제약, 테스트 3층) → 3.5.1 |
| K3 ✅ | 신준서, 부산소마고 '마루' 회고록 — https://velog.io/@baeian/maru-memoir | 인터뷰(5명 중 4명)와 비용(연 350만 원)으로 문제를 입증 → 1.1에서 "해독은 아직 이 근거가 없다"를 밝힘 |
| ✅ | 학교 샘플 「프로젝트 보고서_책마루V1(최종본)」(다시 읽음) | 심사자가 익숙한 형식: 장마다 새 쪽, 그림 아래 캡션, 화면마다 개요 · 기능 · 효과, 결론 '첫째 · 둘째 · 셋째', 제언 '첫째 · 둘째 · 셋째' |

### 7.3 AI 보조 개발 연구 (6건)

| # | 문서 | 확인한 내용 | 보고서에서 |
|---|---|---|---|
| AI1 ✅ | Anthropic, Best practices for Claude Code — https://www.anthropic.com/engineering/claude-code-best-practices | "먼저 인터뷰하고 SPEC.md를 쓴다", "통과/실패로 답하는 검사를 준다", "명세 대비로 리뷰하고 사소한 지적은 거른다", "작업마다 worktree", "병합 · 배포는 사람이 승인" | 표 21 |
| AI2 ✅ | Google Cloud, 2025 DORA Report 발표 — https://cloud.google.com/blog/products/ai-machine-learning/announcing-the-2025-dora-report | 약 5,000명 조사, 90%가 AI 사용, 80% 이상이 생산성 향상을 느낌, 30%는 AI 코드를 거의 믿지 않음, "AI는 이미 있는 것을 증폭한다" | 3.7.3 |
| AI3 ✅ | Stack Overflow 2025 Developer Survey — AI — https://survey.stackoverflow.co/2025/ai | 84%가 사용 또는 계획, 전문 개발자 51%가 매일 사용, 정확도 불신 46% > 신뢰 33%, 가장 큰 불만 "거의 맞지만 완전히 맞지는 않음"(66%) | 3.7.3 |
| AI4 ✅ | GitHub, Copilot 생산성 연구(2022) — https://github.blog/news-insights/research/research-quantifying-github-copilots-impact-on-developer-productivity-and-happiness/ | 통제 실험에서 과제를 55% 빨리 끝냄(1시간 11분 대 2시간 41분) | 3.7.3 |
| AI5 ✅ | GitHub, Spec-driven development(Spec Kit) — https://github.blog/ai-and-ml/generative-ai/spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/ | Specify → Plan → Tasks → Implement, 단계마다 검증 뒤 다음 단계 | 표 21 |
| AI6 ✅ | METR, Early-2025 AI 연구 — https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/ | 숙련 개발자가 AI를 쓰면 19% 느렸고, 본인은 20% 빨라졌다고 믿음 | 3.7.3 |

### 7.4 수익 모델 · 비용 근거 (7건)

| # | 문서 | 확인한 내용 |
|---|---|---|
| B1 ✅ | 인사이트, 예스24 '애드온'(2026-01-28) — https://www.insight.co.kr/news/540368 | 독자 추천 링크로 주문이 생기면 주문 금액의 3%를 예치금으로 지급, 월 1회 정산 → r = 3% |
| B2 ✅ | Amazon Associates 수수료표 — https://affiliate-program.amazon.com/help/node/topic/GRXPHT8U84RAYDXZ | 미국 Physical Books 4.50%, 기타 4.00% |
| B3 ✅ | Book Riot, How Does Goodreads Make Money? — https://bookriot.com/how-does-goodreads-make-money/ | 후원 뉴스레터 · 신간 메일 · 작가 소개 광고 등(2017 미디어 키트 기준, 오래된 정보라고 기사도 밝힘) |
| P6 ✅ | Vercel Pricing — https://vercel.com/pricing | Hobby 무료, Pro 월 20달러(사용 크레딧 20달러 포함), 함수 호출 월 100만 회 포함 |
| P7 ✅ | Neon Pricing — https://neon.com/pricing | Free 0달러(프로젝트당 월 100 CU-시간), Launch CU-시간당 0.106달러 · GB-월 0.35달러, 일반 사용 월 15달러 |
| P8 ✅ | OpenAI GPT-4o mini — https://platform.openai.com/docs/models/gpt-4o-mini | 100만 토큰당 입력 0.15달러 · 출력 0.60달러 |
| P9 ✅ | OpenAI text-embedding-3-small — https://platform.openai.com/docs/models/text-embedding-3-small | 100만 토큰당 0.02달러 |

확인하지 못한 것: 알라딘 · 교보 제휴 수수료(알라딘 OpenAPI는 2026-10-30 종료 — `bookstore.py` 주석), 국내 도서 광고의 CPM 시장 단가, 밀리의 서재의 광고 운영, Vercel Hobby 요금제의 상업적 사용 조건(문서 페이지에서 해당 문구를 찾지 못함), 추천 · 보증 표시 관련 법규의 세부.

## 8. 그림을 고른 이유

v2의 그림은 16개다. 정보를 싣지 않는 그림은 뺐다.

| 그림 | 결정 | 한 줄 이유 |
|---|---|---|
| 1 수익 구조 | 추가 | 누가 어디에 돈을 내는지와 광고 금지 구역(리더 · AI 답변 · 채팅)을 한 장에 보여 준다 |
| 2 수익 · 비용 시나리오 | 추가 | 손익분기와 보수 시나리오의 적자를 보여 준다. 제목과 범례에 '가정'을 적었다 |
| 3 주별 커밋 | 추가 | 6주 공백과 11월 16일 주의 몰림을 보여 준다. 사건 5와 연결된다 |
| 4 서비스 흐름 | 유지 | 기능이 하나의 흐름(읽기 → 인정 → 진도 · 대결 · 커뮤니티)으로 이어짐을 보여 준다 |
| 5 시스템 컨텍스트 · 배포 | 추가 | C4 1단계와 배포 구조, CI를 한 장에 담았다. v1의 CI 파이프라인 그림을 흡수했다 |
| 6 · 7 ER | 유지 | DB 절의 핵심. 한 장이면 글자가 너무 작아 둘로 나눈 v1 구성을 유지 |
| 8 네 층 구조 | 유지(단순화) | 외부 시스템은 그림 5로 옮기고, 층과 규칙의 위치만 남겼다 |
| 9 읽기 인증 시퀀스 | 유지(다시 그림) | 글자를 키우고 참여자 이름을 줄여 A4에서 읽히게 했다 |
| 10 책에게 물어보기 | 갱신 | 하이브리드 검색(#67)과 문장 단위 검사(#68)를 단계로 넣었다. 검토 중인 단계는 점선 |
| 11 ~ 15 화면 | 유지 | 심사자가 익숙한 구현 결과 화면. 예시 계정으로 찍은 것 |
| 16 테스트 수 | 추가 | "테스트가 관문이었다"는 주장의 근거. 되돌리기로 생긴 굴곡도 보인다 |
| CI 파이프라인 단독 | 삭제 | 그림 5에 흡수 |
| RAG 전후 막대 | 삭제 | 숫자가 둘뿐이라 표 14가 더 정확하다 |
| 코드 줄 수 막대 · 경쟁사 비교 그림 · 위험 행렬 그림 | 삭제 | 각각 표 16 · 표 5 · 표 23이 같은 정보를 더 정확히 전한다 |
| 간트 차트 | 삭제 | 그림 3과 부록 A(표 24)가 같은 정보를 준다 |
| 스트리밍 시퀀스 | 삭제 | 그림 10의 ⑦ 단계로 충분하다 |

차트 3개(그림 2 · 3 · 16)는 `tools/make_charts.py`로 만든다. 색은 데이터 시각화 기본 팔레트의 1번(파랑) · 2번(주황)이고, 검증 스크립트로 색각 이상 구분(ΔE 26.6)을 확인했다. 주황은 흰 바탕 대비가 2.88:1이라 선 끝에 값 라벨을 직접 달았다.

## 9. v2에서 다시 잰 숫자

| 항목 | 값 | 방법 |
|---|---|---|
| 테스트 | #66 700 통과 · 1 건너뜀, #67 712 · 1, #68 719 · 1 (수집 701 · 713 · 720) | 각 브랜치를 풀어 `pytest -q` |
| RAG 평가 | #66 검색 10/17, #67 15/17, 둘 다 유출 0/14 | 각 브랜치에서 `AI_PROVIDER=fake python scripts/eval_rag.py` |
| AI 공동 작성 커밋 | 병합 제외 180개 중 162개(Opus 5.5 105 · Fable 5.2 36 · Fable 5.1 17 · Opus 5 4) | `main`, #66 · #67 · #68 브랜치의 `Co-Authored-By` |
| 주별 커밋 | 9/7 12 · 10/26 33 · 11/2 20 · 11/9 20 · 11/16 88 · 11/23 2 · 11/30 5(나머지 주 0) | 작성일 기준 |
| 앱 Python | 18,970줄 = 최상위 6,727 + 하위 패키지 12,243 | `wc -l`. 코디네이터가 준 12,243은 하위 패키지만 센 값 |
| 추적 파일 | 553개 | `git ls-tree -r origin/10x4hs/hardening` |
| 운영 점검 | 공개 경로 12개 200, 첫 요청 4.7초, 보안 헤더 6종, `/look` 게시물 0개 | `curl`(GET만) |
| Dependabot | 취약점 알림 꺼짐(404), 자동 보안 수정 꺼짐 | `gh api repos/10x4hs/haedok/vulnerability-alerts` |

## 10. v3에서 다시 잰 숫자(`main` = `a4de56b`, 2026-12-04 17시 이후)

| 항목 | 값 | 방법 |
|---|---|---|
| 병합 | #66 16:40:08 · #67 16:40:30 · #68 16:49:06 · #70 16:49:12 · #71 17:06:08(KST) | `git log origin/main --merges --format='%h %ci %s'` |
| 테스트 | 734개 수집, 733 통과 · 1 건너뜀(Pillow 없음). #68 병합 시점(`45bb909`)은 732개 수집 | `git archive` 후 `pytest -q`, `pytest --co` |
| RAG 평가 | 검색 15/17(88%), 유출 0/14 | `AI_PROVIDER=fake python scripts/eval_rag.py` |
| 커밋 | 288개(병합 제외 182개 중 Claude 공동 작성 164개: Opus 5.5 105 · Fable 5.2 38 · Fable 5.1 17 · Opus 5 4) | `git rev-list`, `Co-Authored-By` |
| 병합 PR | 60개 | `gh pr list --state merged` |
| 규모 | HTTP 169(JSON 38 · 관리자 24) + WebSocket 1, 테이블 50, 마이그레이션 20, 서비스 31 | 앱을 불러 셈 |
| 줄 수 | 앱 Python 19,495(최상위 6,774 + 하위 12,721), 테스트 13,964, HTML 4,912, JS 4,880(27개), CSS 3,818 · 추적 파일 560 | `wc -l`, `git ls-tree` |
| 운영 영상 | `/static/demo/haedok-demo.mp4` 200 · 3,587,071바이트 · `video/mp4`, 포스터 200, 라벨 "31초로 먼저 보기" | `curl` |
| 운영 APK | SHA-256이 `main`의 APK와 같음, 파일 안에 `haedok.vercel.app`만 있고 `saipr-reading` 없음, 서명 인증서 SHA-256 `7F:D4:…:06:48` = `assetlinks.json` | `curl` + Python `zipfile` + `openssl` |
| `/look` | 게시물 0개 | `curl` |

확인하지 못한 것: APK 1.0.1의 실기기 설치, 로그인 세션에서의 AI 답과 스트리밍, 실제 모델의 RAG 정확도, 사건 7에서 실제 배포가 끝난 시각(저장소에 없음).
