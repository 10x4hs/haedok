"""Content-Security-Policy — 요청마다 새 nonce를 만들어 인라인 <script>에만 실행을 허락한다.

미들웨어가 `request.state.csp_nonce`와 contextvar에 nonce를 넣고, Jinja 전역 `csp_nonce`가
그 값을 읽는다(템플릿: `<script nonce="{{ csp_nonce }}">`). style="" 속성은 많아서 style-src만
'unsafe-inline'을 남긴다 — 스타일 주입은 스크립트 실행보다 위험이 훨씬 작다.
"""

import secrets
from contextvars import ContextVar

csp_nonce_var: ContextVar[str | None] = ContextVar("csp_nonce", default=None)


def new_nonce() -> str:
    return secrets.token_urlsafe(18)  # 144비트, base64url — CSP nonce 문법에 맞는다


def current_nonce() -> str:
    """지금 요청의 nonce. 미들웨어 밖(서버 오류 화면 등)에서 불리면 새로 만들어 둔다."""
    value = csp_nonce_var.get()
    if not value:
        value = new_nonce()
        csp_nonce_var.set(value)
    return value


class NonceProxy:
    """Jinja 전역으로 넣는 지연 값 — 렌더링할 때마다 지금 요청의 nonce가 된다."""

    def __str__(self) -> str:
        return current_nonce()

    __html__ = __str__

    def __bool__(self) -> bool:
        return True


# 화면이 불러오는 CDN 스크립트(버전 고정) → SRI 해시. script-src에는 호스트 전체가 아니라 이 파일들만 연다
# (CDN 전체를 열면 주입된 <script src>로 그 CDN의 아무 패키지나 돌릴 수 있다).
# 템플릿의 integrity와 같아야 한다(tests/test_csp_embeds.py).
# 해시는 그 주소가 주는 바이트의 sha384이고, npm 레지스트리 tarball 안의 같은 파일과 맞춰 봤다:
#   curl -sS <주소> | openssl dgst -sha384 -binary | openssl base64 -A
CDN_SCRIPTS = {
    # 홈 회전 목록의 부드러운 스크롤(app/templates/home.html)
    "https://unpkg.com/lenis@1.1.13/dist/lenis.min.js": (
        "sha384-B2WBjDzEjJpYvhmi2UyEn7rektqkf5suS6sNoyyrf0EBAwBHdkiXxIlU0V5Ru2ed"
    ),
    # 리더의 책장 넘기기(app/templates/reader.html)
    "https://cdn.jsdelivr.net/npm/page-flip@2.0.7/dist/js/page-flip.browser.js": (
        "sha384-L4eWrYFdqQ+LoGA0MMuqLqzV13x7SKkQaqacy4MED8e815dS37tTKlO/6xBEUpZW"
    ),
}
# 책 소개 영상(app/templates/_ui.html) — 누르면 이 주소의 플레이어 틀을 만든다
FRAME_SOURCES = ("https://www.youtube-nocookie.com",)


def policy(nonce: str) -> str:
    return "; ".join(
        [
            "default-src 'self'",
            " ".join(["script-src 'self'", f"'nonce-{nonce}'", *CDN_SCRIPTS]),
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com",
            "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com",
            "img-src 'self' data: blob: https:",
            "media-src 'self' data: blob:",
            "connect-src 'self' ws: wss:",
            "worker-src 'self'",
            "frame-src " + " ".join(FRAME_SOURCES),
            "object-src 'none'",
            "frame-ancestors 'none'",
            "base-uri 'self'",
            "form-action 'self'",
        ]
    )


def header_name(report_only: bool) -> str:
    return "Content-Security-Policy-Report-Only" if report_only else "Content-Security-Policy"
