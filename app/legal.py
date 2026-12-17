"""개인정보 처리방침(/privacy) · 이용약관(/terms)에 들어가는 값.

받는 곳(처리 위탁·국외 이전) 표는 설정에서 실제로 켜진 서비스만 적는다. 메일 수단이나 AI를 켜고 끄면
화면이 같이 바뀐다. 문서의 문장을 바꾸면 VERSION(시행일)을 올리고 CHANGES에 한 줄 남긴다.
근거: 개인정보 보호법 제26조(위탁 공개) · 제28조의8(국외 이전) · 제30조(처리방침), 시행령 제31조.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.config import Settings, get_settings

VERSION = "2026-12-07"  # 처리방침·약관 시행일 — 가입 동의 기록(user.settings["consent"])에도 남는다
CHANGES = [("2026-12-07", "공개 베타를 열며 처음 만들었어요.")]


@dataclass(frozen=True)
class Recipient:
    """처리를 맡기는 곳 한 줄 — 제28조의8 제2항이 공개하라는 항목 그대로."""

    name: str
    country: str
    items: str
    purpose: str
    keep: str
    link: str
    how: str = "서비스를 이용할 때마다 네트워크로 보내요"


GOOGLE = "https://policies.google.com/privacy"


def _mail(s: Settings) -> list[Recipient]:
    """설정된 메일 발송 수단(app/services/mail.py 의 전송 순서)마다 한 줄."""
    items, purpose = "이메일 주소, 인증 코드", "가입·비밀번호 재설정 인증 메일 발송"
    keep = "발송이 끝나면 바로 지워요(발송 기록은 각 사 정책에 따라요)"
    out: list[Recipient] = []
    if s.gas_mail_url or (s.smtp_user and "gmail" in (s.smtp_host or "")):
        out.append(Recipient("Google LLC (Gmail)", "미국", items, purpose, keep, GOOGLE))
    if s.brevo_api_key:
        out.append(Recipient("Sendinblue SAS (Brevo)", "프랑스", items, purpose, keep,
                             "https://www.brevo.com/legal/privacypolicy/"))
    if s.resend_api_key:
        out.append(Recipient("Resend", "미국", items, purpose, keep, "https://resend.com/legal/privacy-policy"))
    return out


def ai_host(s: Settings) -> str:
    return urlsplit(s.ai_base_url).hostname or s.ai_base_url


def recipients(s: Settings | None = None) -> list[Recipient]:
    s = s or get_settings()
    db_region = s.privacy_db_region or "확인 중 — 정해지면 이 표에 적어요"
    out = [
        Recipient(
            "Vercel Inc.", "미국", "서비스 이용 중 주고받는 모든 정보(계정, 글, 사진, 접속 IP 주소)",
            "웹 서버 운영(호스팅)", "요청을 처리하면 바로 지워요. 서버 기록은 1시간 보관",
            "https://vercel.com/legal/privacy-policy",
        ),
        Recipient(
            "Neon, Inc.", db_region, "해독에 저장되는 모든 정보(아래 ‘처리하는 항목’)",
            "데이터베이스 보관", "탈퇴하거나 보유 기간이 끝날 때까지", "https://neon.com/privacy-policy",
        ),
        *_mail(s),
    ]
    if s.sentry_dsn:
        out.append(Recipient(
            "Functional Software, Inc. (Sentry)", "미국",
            "오류가 난 화면 주소와 오류 내용(이메일·인증 코드·비밀번호는 지우고 보내요)",
            "서비스 오류 확인", "30일", "https://sentry.io/privacy/", how="오류가 날 때 네트워크로 보내요",
        ))
    if s.ai_enabled:
        openai = "openai.com" in ai_host(s)
        out.append(Recipient(
            "OpenAI, L.L.C." if openai else f"AI 서비스 제공자({ai_host(s)})",
            "미국" if openai else "제공자의 서버 위치",
            "AI에게 한 질문, 읽은 쪽까지의 책 본문 조각, 서점 도우미 대화, 독서 요약에 쓰는 내 글",
            "AI 기능(책에게 물어보기, 서점 도우미, 독서 요약)", "제공자 정책에 따라 최대 30일",
            "https://openai.com/policies/privacy-policy/" if openai else f"https://{ai_host(s)}",
            how="AI 기능을 쓸 때마다 네트워크로 보내요",
        ))
    return out


def context() -> dict:
    """처리방침·약관 화면에 넘기는 값."""
    s = get_settings()
    return {
        "version": VERSION,
        "changes": CHANGES,
        "officer": s.privacy_officer,
        "contact": s.contact_email,
        "recipients": recipients(s),
        "ai_on": s.ai_enabled,
        "ai_host": ai_host(s),
    }
