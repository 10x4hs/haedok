# 해독 공개 베타 출시 준비 목록

기준일 2026-12-07 · 코드 기준 `origin/main` 7d28fd4 · 이 문서의 작업 브랜치 `10x4hs/launch-readiness`

해독을 실제 사용자에게 여는 데 필요한 일을 근거와 함께 모았어요. 법·약관은 법률 자문이 아니에요. 조문과 공식 문서를 읽고 정리한 것이라, "확인 필요"로 적은 항목은 출시 전에 직접 확인해야 해요.

## 출시 조건 (PM 결정, 2026-12-07)

| 결정 | 내용 | 이 결정이 바꾸는 것 |
|---|---|---|
| 출시 범위 | 학교·지인 공개 베타 (수십~수백 명) | 앱스토어 심사 없음. 처리방침·약관·신고 창구·운영 안전장치는 필요 |
| 나이 | 만 14세 이상만 가입 | 법정대리인 동의 절차(개인정보 보호법 제22조의2)를 피함. 대신 가입 때 확인이 필요 |
| 수익 기능 | 처음엔 끔 | 광고 표시 규정·사업자등록 검토를 미룸. Vercel Hobby(비상업 용도) 조건과 맞음 |
| 비용 | 무료 요금제 안에서 | Vercel Hobby · Neon Free · Sentry Developer 한도 안에서 설계 |

## 읽는 법

- **상태**: ✅ 있음 · 🟡 부분 · ❌ 없음 · 🔧 이 브랜치에서 고침
- **담당**: `코드` 저장소 변경 · `운영` 대시보드·계정·환경 변수 작업(PM) · `결정` PM이 정할 일 · `확인` 법률·약관 확인
- **근거**: 코드는 `경로:줄`, 법은 조문, 플랫폼은 공식 문서. 출처 목록은 맨 아래에 있어요.

## 출시를 막는 것 (먼저 끝내야 하는 12가지)

| # | 항목 | 왜 | 담당 | 상태 |
|---|---|---|---|---|
| 1 | 개인정보 처리방침 공개 | 공개 의무(개인정보 보호법 제30조). 가입 화면은 없는 문서에 동의했다고 적음(`app/templates/signup.html:19`) | 코드 + 결정 | 🔧 |
| 2 | 이용약관 | 임시조치 절차를 약관에 미리 적어야 함(정보통신망법 제44조의2 제5항). 게시물 삭제·계정 제재의 근거 | 코드 + 결정 | 🔧 |
| 3 | 만 14세 이상 확인 | 학교 대상이라 14세 미만 가입이 실제로 가능. 지금 가입 칸은 이름·이메일·비밀번호뿐(`app/auth.py:56-74`) | 코드 | 🔧 |
| 4 | 문의·권리행사·신고 창구와 보호책임자 연락처 | 열람·정정·삭제 요구는 10일 안에 처리(제35~37조). 보호책임자 공개(제31조). 지금은 연락할 곳이 없음 | 결정 + 코드 | 🔧 |
| 5 | 국외 이전 표 | Vercel(미국 iad1 기본), AI 공급자, 메일 발송사, Sentry, Neon(리전 확인 필요). 계약 이행에 필요한 위탁·보관이면 처리방침 공개로 충분(제28조의8 제1항 제3호) | 운영 + 코드 | 🔧 |
| 6 | 18세 미만과 AI 공급자 약관 (결정: 베타 동안 AI 끔) | OpenAI Business Terms 3.3(c)는 보호자 동의 없는 미성년자 이용을 허용하지 말라고 함. 운영 중인 AI 공급자가 저장소에 기록돼 있지 않음(`docs/report/TODO-before-submit.md:12`) | 결정 + 확인 | ❌ |
| 7 | 재설정 코드가 관리자에게 가는 경로 | 메일이 실패하면 비밀번호 재설정 코드가 ADMIN_EMAILS로 가서 아무 계정이나 넘겨받을 수 있었음 | 코드 | 🔧 |
| 8 | 한국에서 저작권이 남은 책 | 한국은 저작자 사후 70년(저작권법 제39조). 구텐베르크(미국 기준 공유) 목록에 Agatha Christie 13권 등 1963년 이후 사망 작가가 있음. 카탈로그 밖 구텐베르크 책도 아무거나 가져올 수 있음(`app/web.py:998-1013`) | 결정 + 코드 | ❌ |
| 9 | 저장 공간이 바닥나는 경로 | 사진·아바타·업로드 본문이 모두 Neon bytea. Neon Free는 1 GB이고 넘으면 쓰기가 실패. 업로드·책 가져오기에 횟수 제한이 없음(`app/web.py:925-953`, `app/api/books.py:93`) | 코드 | 🟡 |
| 10 | 백업·복구 | Neon Free는 복원 6시간, 정기 백업 없음. 저장소에 백업 절차 없음 | 코드 + 운영 | 🔧 |
| 11 | 오류·장애를 아는 수단 | Sentry 코드는 있지만 운영에 DSN이 없음(`app/main.py:44-73`). 업타임 감시 없음 | 운영 | 🟡 |
| 12 | 괴롭힘 대응 수단 | 10대 이용자. 정지·재가입 차단이 없고, 한 줄 반응·공유 문장·사용자는 신고할 수 없고, 대결방 강퇴가 없고, 신고가 와도 알림이 없음 | 코드 | 🔧 |

## 1. 법·개인정보

| 항목 | 근거 | 해독 현황 | 할 일 | 담당 | 상태 |
|---|---|---|---|---|---|
| 수집 근거 | 제15조 제1항 제4호(계약 이행), 2023 개정 | 가입·게시물·채팅·읽기 기록은 서비스 제공에 꼭 필요 | 필수 항목은 계약 이행 근거로 처리. 선택 항목(아바타)과 나중의 마케팅은 따로 동의. 약관 동의와 개인정보 동의를 한 체크로 묶지 않기 | 코드 | ❌ |
| 처리방침 필수 항목 | 제30조, 시행령 제31조, PIPC 작성지침(2026.4 개정에 생성형 AI 부록) | 없음 | 목적·항목·보유기간·파기·위탁·국외 이전·권리 행사·보호책임자·자동 수집 장치·안전성 조치. AI 부록: 질문 텍스트를 처리 항목에 넣고, 학습 활용 여부와 민감정보 입력 주의를 적기 | 코드 + 결정 | ❌ |
| 위탁 공개 | 제26조 | 받는 곳: AI 공급자(`app/services/ai.py:61-66`, 이용자 id·이메일은 안 보냄), 메일(GAS·Brevo·Resend·SMTP, `app/services/mail.py:121-136`), Sentry(PII 끔), Vercel, Neon | 처리방침에 업체·업무·국가를 표로 | 운영 + 코드 | ❌ |
| 만 14세 미만 | 제22조의2 | 확인 없음 | 가입 때 "만 14세 이상" 확인을 받고 약관에 명시. 14세 미만으로 밝혀지면 지체 없이 삭제하는 절차. 생년월일 자기 입력은 업계 관행일 뿐 법이 정한 방법은 아님(확인 필요) | 코드 | ❌ |
| 파기 | 제21조 | 만료된 가입 대기·재설정 행, `rate_limits`, `mail_logs`가 무기한 쌓임. 삭제한 게시물·댓글·채팅은 원문이 남는 소프트 삭제(`app/services/posts.py:505-508`, `app/services/chat.py:752-761`) | 보존 기간을 정하고 매일 지우는 작업을 둠 | 코드 | ❌ |
| 탈퇴 시 삭제 범위 | 제21조, 제36조 | 대부분 CASCADE로 지워짐. 남는 것: `mail_logs.to_email`, `rate_limits` 키 속 이메일, `password_resets` 행. 탈퇴자가 만든 대결방을 지우면 다른 멤버의 채팅까지 사라짐(`app/auth.py:281-289`) | 남는 행을 같이 지우고, 방은 다른 멤버에게 넘기기 | 코드 | 🟡 |
| 안전성 확보조치 | 제29조, 안전성 확보조치 기준 고시(제2023-6호) | 비밀번호 bcrypt(`app/auth.py:29-33`) ✅. HTTPS·HSTS ✅. 관리자 접근 기록 없음. 접속기록 보관 없음(Vercel Hobby 런타임 로그 1시간) | 관리자 권한 변경·조치 기록(3년), 개인정보 처리 시스템 접속기록 1년 이상 보관. 1만 명 미만은 내부 관리계획 생략 가능(고시 제4조) | 코드 + 운영 | 🟡 |
| 보호책임자 | 제31조 | 없음 | 팀원 1명을 지정하고 이름과 연락 이메일을 처리방침에 공개 | 결정 | ❌ |
| 유출 통지·신고 | 제34조, 시행령 제39·40조 | 절차 없음 | 72시간 안에 이용자 통지. 외부의 불법 접근(해킹)이면 1천 명 미만이어도 PIPC·KISA(118) 신고. 대응 순서와 통지문 틀을 문서로 | 코드(문서) | ❌ |
| 자동화된 결정 | 제37조의2 | 책 질문 답변은 정보 제공이라 해당 가능성 낮음(추론) | 자동 필터가 사람 확인 없이 영구 정지하지 않게 하기 | 코드 | ✅ |
| 프로필 사진 위치 정보 | 개인정보 최소 처리(제3조) | 게시물 사진은 서버가 EXIF·GPS 제거(`app/services/post_photos.py:66-128`). 아바타는 브라우저 재인코딩에만 기대고 서버는 시그니처만 확인 | 아바타도 서버에서 같은 함수로 걷어 내기 | 코드 | 🟡 |
| 1:1 채팅 열람 | 통신비밀보호법·정보통신망법 제49조(본문 미확인) | 관리자는 신고된 메시지만 봄(`app/admin.py` 채팅 신고 화면) | 운영자가 DM을 열람하지 않는 원칙을 처리방침에 적기 | 결정 | 🟡 |
| 부가통신사업 신고 | 전기통신사업법 제22조 | 비영리 개인 운영의 면제 여부 확인 못 함 | 과기정통부·KISA에 문의 | 확인 | ❌ |
| 사업자등록·통신판매업 | 부가가치세법, 전자상거래법 제12조 | 결제·판매 없음 | 무수익 베타에선 불필요할 가능성이 높음. 수익 기능을 켤 때 다시 확인 | 확인 | — |

## 2. 보안

| 항목 | 근거 | 해독 현황 | 할 일 | 담당 | 상태 |
|---|---|---|---|---|---|
| 재설정 코드 관리자 대리 수신 | OWASP Top 10:2025 A07 인증 실패 | `app/services/mail.py` 재설정 경로가 관리자에게 코드를 보냄 | 재설정 코드는 대리 수신에서 뺌(가입 코드는 유지). 테스트 `tests/test_mail_relay.py` | 코드 | 🔧 |
| 계정 단위 시도 제한 | ASVS 5.0 인증 | 로그인은 이메일+IP 10회/10분(`app/core/ratelimit.py:88-100`). IP를 바꾸면 한 계정에 계속 시도 가능 | 이메일 하나에 IP와 무관한 상한을 더함 | 코드 | 🟡 |
| CSP | Top 10 A02 보안 설정 | script-src가 jsdelivr·unpkg 전체 허용, SRI 없음. `frame-src`가 없어 YouTube nocookie 임베드가 막힘(`app/core/csp.py:39-55`) | 영상 임베드 허용, CDN 스크립트에 SRI | 코드 | 🟡 |
| 업로드·가져오기 제한 | Top 10 A06 불안전 설계 | 게시물 사진은 하루 30장. 파일 업로드·책 가져오기는 무제한. `MAX_UPLOAD_MB` 기본 20, README는 운영에서 4 요구 | 사용자별 하루 상한 | 코드 + 운영 | 🟡 |
| 관리자 | ASVS 접근 통제 | ADMIN_EMAILS 허용 목록, 아니면 404(`app/admin.py:43-58`). 조치 기록 없음 | 관리자 조치 기록 | 코드 | 🟡 |
| 의존성 | Top 10 A03 공급망 | Dependabot 주간 업데이트 ✅, CI에 pip-audit 없음, 보안 알림 꺼짐(보고서 기록) | CI에 pip-audit, GitHub 보안 알림 켜기 | 코드 + 운영 | 🟡 |
| 화면 요청의 JSON 오류 | Top 10 A10 예외 처리 | 403(CSRF 만료)·400·422는 화면 요청에도 `{"detail":…}`을 그대로 보여 줌(`app/main.py:206-209`) | 화면 요청이면 안내 화면 | 코드(UI) | ❌ |
| 이미 갖춘 것 | — | bcrypt 12, 세션 버전·유휴 30분, 모든 상태 변경에 CSRF, nonce CSP, 권한 검사(게시물·사진·DM·올린 책), XSS 이스케이프, 기본 SECRET_KEY 거부 | — | — | ✅ |

## 3. 이용자 안전 (게시물·채팅)

| 항목 | 근거 | 해독 현황 | 할 일 | 담당 | 상태 |
|---|---|---|---|---|---|
| 권리침해 신고와 임시조치 | 정보통신망법 제44조의2 | 게시물·댓글·채팅·모집글은 신고 가능. 한 줄 반응·대결방 공유 문장·사용자는 신고 불가 | 신고 대상 확대. 신고가 오면 관리자에게 메일 | 코드(UI) | 🟡 |
| 저작권 침해 신고 | 저작권법 제102·103조 | 접수처 공지 없음 | 신고 접수처와 중단·재개 절차를 약관과 안내 페이지에 공지 | 코드 + 결정 | ❌ |
| 정지·재가입 차단 | 약관 제재 조항 | 관리자는 계정 삭제만 가능. 같은 이메일로 바로 재가입 | 정지 상태와 이메일 차단 목록 | 코드 | ❌ |
| 대결방 강퇴·나가기 | — | 모집 방만 나가기 가능(`app/board.py:230`) | 방장 강퇴, 멤버 나가기 | 코드(UI) | ❌ |
| 도배 제한 | — | 게시물·댓글·좋아요·채팅·친구 신청은 있음. 반응 작성은 없음(`app/services/social.py:67-92`) | 반응에도 상한 | 코드 | 🟡 |
| 이미 갖춘 것 | — | 양방향 차단, 친구끼리만 DM, 게시물 공개 범위 | — | — | ✅ |

## 4. 운영과 무료 요금제 한도

| 항목 | 근거 | 해독 현황 | 할 일 | 담당 | 상태 |
|---|---|---|---|---|---|
| Vercel Hobby 조건 | Vercel 약관 4절(비상업), 1절(계정 주체 만 16세 이상) | 수익 기능을 끈 베타는 조건 안. 런타임 로그 1시간 보관 | 계정 주인이 만 16세 이상인지 확인. 수익 기능을 켜면 Pro 검토 | 운영 | ✅ |
| Vercel 한도 | Hobby: 함수 호출 100만/월, 전송 100 GB, Active CPU 4시간 | `/static`까지 모든 요청이 함수를 거치고 Cache-Control 없음(`vercel.json`, `app/templates/base.html:44-60`) | 정적 파일에 캐시 헤더와 버전 | 코드 | ❌ |
| Neon Free 한도 | 1 GB, 100 CU-시간/월, 5분 무활동 정지, 복원 6시간 | 채팅 3초·대결 5초 폴링(`app/static/chat.js:25`)이 DB를 깨워 둠. 사진이 DB에 쌓임 | 폴링 간격 조정, 사진 상한, 사용량 확인 | 코드 + 운영 | 🟡 |
| 백업 | Neon 정기 백업 없음, SRE 런치 체크리스트 | 없음 | 매일 pg_dump를 **암호화해서** 저장(공개 저장소의 Actions 산출물은 노출될 수 있음). 복원 연습 1회 | 코드 + 운영 | ❌ |
| 운영 마이그레이션 | — | 수동(`README.md:338-348`) | 배포 전 확인 순서를 문서로 | 코드(문서) | 🟡 |
| 메일 한도·도달률 | Gmail 500통/일, Resend 무료 100통/일 | GAS 100명/일(`scripts/gas_mailer.gs:3`), 발신자가 개인 gmail, 자체 도메인·SPF/DKIM 없음 | 첫날 가입 몰림 대비(초대 순서), 실제 쓰는 발송 수단 확인 | 운영 | 🟡 |
| 오류 모니터링 | Sentry Developer: 오류 5천/월, 30일 보관 | 코드 있음, DSN 없음 | 운영에 SENTRY_DSN | 운영 | 🟡 |
| 업타임 감시 | SRE 런치 체크리스트 | 없음 | 외부 감시는 Neon을 깨우지 않게 정적 경로로 | 운영 | ❌ |
| AI 비용 상한 | — | 1인 하루 40회, 요청 40초(`app/core/config.py:150-151`) | 공급자 쪽 월 지출 한도 | 운영 | 🟡 |
| 마일리지 "(예시)" 리워드 | 수익 기능 끔 결정 | 예시 상품 3개가 켜져 있고 교환하면 이메일로 보낸다고 안내(`app/templates/admin/rewards.html:37`) | 리워드 교환을 끄거나 "준비 중"으로 | 결정 | ❌ |
| 운영 환경 변수 | README | 확인 필요: COOKIE_SECURE=true, MAX_UPLOAD_MB=4, SENTRY_DSN, ADMIN_EMAILS, 메일 수단, AI 공급자 | Vercel 대시보드에서 확인 | 운영 | ❓ |

## 5. 콘텐츠와 저작권

| 항목 | 근거 | 해독 현황 | 할 일 | 담당 | 상태 |
|---|---|---|---|---|---|
| 한국 보호기간 | 저작권법 제39조(사후 70년). 2013-07-01 이전에 50년 기준으로 끝난 저작물(1962년 이전 사망)은 공유로 남음(부칙, 확인 필요) | 위키문헌 919권, 구텐베르크 457권(`app/data/catalog.json`) | 1963년 이후 사망 저작자를 걸러 숨기고, 가져오기는 카탈로그 안으로 제한 | 결정 + 코드 | ❌ |
| 번역본 | 번역자의 별도 권리(2차적저작물) | 위키문헌 번역본 확인 안 함 | 번역자 사망 연도까지 확인 | 확인 | ❓ |
| 구텐베르크 조건 | Project Gutenberg license 1.D | 미국 밖 저작권은 이용자가 확인해야 함 | 위 필터로 해결 | 코드 | ❌ |
| 서점·표지 데이터 | 알라딘 Open API 2026-10-30 종료, robots.txt | 서점 251권은 알라딘 검색 화면 수집(`scripts/build_store.py:1-22`), 표지는 aladin·yes24 핫링크 | 공식 API(국립중앙도서관 ISBN 등)나 링크만 남기기 검토 | 결정 | ❌ |
| 출처 표기 | — | README에만 있음 | 리더·책 정보에 출처 표시 | 코드(UI) | ❌ |

## 6. UI/UX (고치기 전에 PM 확인)

| 항목 | 해독 현황 | 제안 | 상태 |
|---|---|---|---|
| iPhone 버튼 이름 | "iOS 다운로드"였지만 실제로는 홈 화면 추가 안내 | "iPhone에 추가" (2026-12-07 승인) | 🔧 |
| 가입 화면 | 약관·처리방침이 굵은 글씨뿐, 나이 확인 없음 | 링크가 걸린 동의 체크 2개(약관·처리방침 / 만 14세 이상) | 확인 대기 |
| 바닥글 | 둘러보기·사용법·Docs·Developer·GitHub만 있음(`app/templates/_public.html:30-36`) | 처리방침·약관·문의 링크 추가 | 확인 대기 |
| 오류 화면 | 403·400·422가 JSON 글자로 보임. 404 설명 글이 흐린 배경에서 잘 안 보임 | 안내 화면과 대비 보강 | 확인 대기 |
| 둘러보기 | "아직 보여 드릴 게시물이 없어요"만 보임 | 샘플 독자 넣기(관리자 버튼), 빈 화면에 다음 행동 안내 | 확인 대기 |
| 로그인 후 화면 | 이번 점검에서 보지 못함 | 베타 전에 실제 기기로 한 바퀴 | ❓ |

## 7. 출시 직후 · 나중

**출시 직후**: 메일 발송 수 감시, Sentry 알림, 신고 처리 기록, 관리자 접속기록 월 1회 점검, OWASP Top 10:2025 · ASVS 5.0 L1 · WCAG 2.2 AA 자체 점검, 콜드 스타트(첫 요청 4.7초) 줄이기.

**나중**: 수익 기능을 켤 때 Vercel Pro·사업자등록·광고성 정보 수신 동의(정보통신망법 제50조)·OSP 면책 요건(직접 금전 이익) 재검토. 이용자가 1만 명을 넘으면 내부 관리계획, 5만 명이면 접속기록 2년. 사진을 오브젝트 저장소로 옮기기.

## 출시 전에 운영에서 할 일 (PM)

코드는 준비됐지만, 아래는 대시보드에서 직접 해야 해요.

1. **Vercel 환경 변수(Production)**: `AI_PROVIDER`를 비워 AI 끄기 · `CRON_SECRET`(16자 이상 무작위) · `PRIVACY_DB_REGION`(Neon 콘솔에서 확인한 리전, 처리방침 표에 그대로 보임) · `COOKIE_SECURE=true` · `MAX_UPLOAD_MB=4` · `SENTRY_DSN`(선택) · `ADMIN_EMAILS` 확인. 바꾼 뒤 재배포.
2. **운영 DB 마이그레이션**: 새 마이그레이션 `846c7ad2ab03`(신고 `reports`, 대결방 내보내기 `room_bans`)을 배포 전에 적용.
3. **백업**: `docs/launch/backup.md` 순서대로 age 키를 만들고 GitHub Secret `BACKUP_DATABASE_URL`, Variable `BACKUP_AGE_RECIPIENT`·`BACKUP_PG_MAJOR`를 넣은 뒤 한 번 수동 실행과 복원 연습.
4. **GitHub**: 저장소 보안 알림(Dependabot alerts) 켜기.
5. **배포 뒤 확인**: Vercel Cron 첫 실행이 200인지, `/static/app.css?v=…`가 두 번째 요청에 `x-vercel-cache: HIT`인지, `/privacy` 표의 받는 곳이 실제 설정과 맞는지.
6. **샘플 독자 넣기**: 관리자 화면의 버튼(둘러보기가 비어 있어요).
7. **확인이 필요한 것**: 부가통신사업 신고 필요 여부(과기정통부·KISA 문의), Vercel 계정 주인이 만 16세 이상인지.

## 아직 정하지 않은 것

- 한국에서 저작권이 남았을 수 있는 책 숨기기와 카탈로그 밖 가져오기 막기
- 마일리지 "(예시)" 리워드 교환 끄기
- 계정 정지·재가입 차단
- 서점 데이터(알라딘 화면 수집 251권) 정리
- AI를 끈 동안 첫 화면·사용법의 AI 소개를 숨길지

## 이 브랜치에서 한 일

- 🔧 비밀번호 재설정 코드를 관리자에게 대신 보내지 않음 — `app/services/mail.py`, `tests/test_mail_relay.py`
- 🔧 "iOS 다운로드" → "iPhone에 추가" — `app/templates/landing.html`, `tests/test_intro.py`
- 🔧 개인정보 처리방침(`/privacy`)·이용약관(`/terms`), 가입 동의 체크 2개(동의 버전·시각 기록), 바닥글·설정 링크, 화면 요청 4xx 안내 화면 — `app/legal.py`, `tests/test_legal.py`
- 🔧 탈퇴 시 남던 기록 삭제와 대결방 넘기기 — `app/auth.py`, `tests/test_account_delete.py`
- 🔧 보관 기한 정리(매일 Vercel Cron) — `app/services/retention.py`, `app/cron.py`, `tests/test_retention.py`
- 🔧 아바타 위치 정보 제거 — `tests/test_avatar.py`
- 🔧 이메일당 로그인 상한, 업로드 하루 10번, 책 가져오기 하루 30권, 반응 10분 30개 — `tests/test_limits.py`
- 🔧 YouTube 임베드 허용, CDN 스크립트 두 개를 정확한 주소+SRI로 — `app/core/csp.py`
- 🔧 정적 파일 버전 주소와 CDN 캐시 — `app/core/assets.py`, `tests/test_static_cache.py`
- 🔧 CI에 pip-audit, 매일 암호화 백업 워크플로 — `.github/workflows/`, `docs/launch/backup.md`
- 🔧 감상·공유 문장·사용자 신고, 모든 신고의 관리자 메일 알림(10분에 한 통, 채팅 원문 없음), 대결방 내보내기·나가기 — `app/services/reports.py`, 마이그레이션 `846c7ad2ab03`

검증: `ruff` 깨끗, `pytest` 803 통과 · 1 건너뜀(2026-12-07).

## 출처

법령과 지침
- 개인정보 보호법(현행 2026-09-11 시행 표시): https://www.law.go.kr/법령/개인정보보호법 · 조문 본문(2023판): https://elaw.klri.re.kr/kor_service/lawViewMultiContent.do?hseq=62389
- 시행령 제39·39의3·40조: https://law.go.kr/lsLinkCommonInfo.do?lspttninfSeq=67073 · 제30조: https://law.go.kr/LSW/lsLinkCommonInfo.do?lspttninfSeq=66999
- 개인정보 처리방침 작성지침(2025.4 게시): https://www.pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS217&mCode=D010030000&nttId=11134 · 2026.4 개정 보도: https://byline.network/2026/04/24-580/
- 2026-03 개정 요약: https://www.lawtimes.co.kr/news/articleViewAmp.html?idxno=226491
- 자동화된 결정 가이드 요약: https://www.kimchang.com/ko/insights/detail.kc?idx=29751
- 정보통신망법: https://elaw.klri.re.kr/kor_service/lawViewMultiContent.do?hseq=70197 · 본인확인제 위헌(2010헌마47): https://law.go.kr/LSW/detcInfoP.do?detcSeq=20549
- 전기통신사업법: https://elaw.klri.re.kr/kor_service/lawViewMultiContent.do?hseq=63371
- 저작권법 제102·103·39조: https://korea.legal/wiki/저작권법-제102조/ · https://korea.legal/wiki/저작권법-제103조/ · https://korea.legal/wiki/저작권법-제39조/

플랫폼
- Vercel Hobby·한도·약관: https://vercel.com/docs/plans/hobby · https://vercel.com/docs/limits · https://vercel.com/legal/terms
- Neon 요금제·리전: https://neon.com/docs/introduction/plans · https://neon.com/docs/introduction/regions
- Sentry 요금: https://sentry.io/pricing/
- OpenAI 약관·데이터·이용 정책: https://openai.com/policies/business-terms/ · https://developers.openai.com/api/docs/guides/your-data · https://openai.com/policies/usage-policies/
- Gmail 발송 한도: https://support.google.com/mail/answer/22839
- Project Gutenberg: https://www.gutenberg.org/policy/license.html
- 알라딘 Open API 종료 공지: https://blog.aladin.co.kr/openapi/17486624

실무 체크리스트
- Google SRE Launch Coordination Checklist: https://sre.google/sre-book/launch-checklist/
- OWASP Top 10:2025: https://top10.owasp.org/2025 · ASVS 5.0: https://asvs.owasp.org/
- WCAG 2.2: https://www.w3.org/TR/WCAG22/ · PWA 체크리스트: https://web.dev/articles/pwa-checklist

확인하지 못한 것: 개인정보 보호법 2024~2026 개정 조문 전문, 시행령 제16·17조의2·32조 원문, 안전성 확보조치 고시 현행 본문(미러로 읽음), PIPC 작성지침 2026.4판 원문, 부가통신사업 신고 면제 요건, 통신비밀보호법의 DM 열람 제한, 저작권법 2011 개정 부칙의 경과 규정 원문.
