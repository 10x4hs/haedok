"""샘플 계정 — 처음 온 사람도 커뮤니티가 어떻게 생겼는지 볼 수 있게 해독이 직접 만든 독자들.

DB 열을 더하지 않고 이메일 도메인으로 가른다(@sample.haedok.app). 이 도메인은 메일을 받지 않아서
가입 인증을 통과할 수 없고, 가입 폼도 이 도메인을 막는다. 비밀번호가 없어 로그인도 안 된다.

화면에서는 이름 옆에 '샘플' 표시가 붙고, 친구 신청 · 메시지 단추는 보이지 않는다.
프로필 사진과 공개 게시물은 누구에게나 보인다(로그인하지 않은 둘러보기 /look 포함).
scripts/seed_showcase.py 가 이 계정들과 게시물을 심는다.
"""

from sqlalchemy import func

DOMAIN = "sample.haedok.app"


def email_for(slug: str) -> str:
    return f"{slug}@{DOMAIN}"


def is_sample_email(email: str | None) -> bool:
    return bool(email) and email.strip().lower().endswith("@" + DOMAIN)


def cond(email_col):
    """SQL 조건: 이 이메일 열이 샘플 계정인가."""
    return func.lower(email_col).like(f"%@{DOMAIN}")
