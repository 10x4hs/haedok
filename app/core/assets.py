"""정적 파일(CSS·JS) 주소에 배포 버전을 붙이고, 버전이 맞는 요청만 오래 캐시한다.

Vercel에서는 /static까지 모든 요청이 함수(api/index.py)를 거친다(vercel.json rewrites). 캐시 헤더가
없으면 화면을 열 때마다 CSS·JS 수만큼 함수가 돈다(Hobby 한도: 함수 호출 100만/월).

- 템플릿은 static_url('app.css') → /static/app.css?v=<버전>을 쓴다.
- StaticCache 미들웨어는 v가 지금 버전과 같은 200 응답에만 오래 캐시하는 헤더를 단다:
    Cache-Control: public, max-age=31536000, immutable  (브라우저)
    CDN-Cache-Control: max-age=31536000                  (Vercel CDN — Cache-Control보다 우선)
  Vercel 함수 응답은 CDN 캐시 키가 배포마다 따로라, 새 배포에 옛 파일이 섞이지 않는다.
  https://vercel.com/docs/caching/cache-control-headers · https://vercel.com/docs/caching/cdn-cache
  · https://vercel.com/docs/caching/cdn-cache/purge#cache-keys
- 오래 캐시하지 않는 것: 버전 없는 요청, 버전이 다른 요청(옛 화면이 새 배포에 묻는 경우),
  sw.js · 웹 매니페스트 · haedok.apk, 200이 아닌 응답.
- /static 응답에서는 Set-Cookie를 뺀다. 세션 미들웨어는 로그인한 사람의 모든 응답에 쿠키를 다시 다는데,
  Set-Cookie가 붙은 응답은 Vercel CDN이 캐시하지 않고 정적 파일에는 세션이 필요 없다.

버전: Vercel이 넣어 주는 VERCEL_GIT_COMMIT_SHA 앞 8자. 없으면(로컬·도커) 파일 내용의 해시라
CSS를 고치면 주소가 바로 바뀐다(수정 시각만 쓰면 배포 묶음이 시각을 고정할 때 옛 파일이 남을 수 있다).
"""

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs

STATIC = Path(__file__).parents[1] / "static"
PREFIX = "/static/"
LONG_CACHE = "public, max-age=31536000, immutable"
CDN_LONG_CACHE = "max-age=31536000"
# 주소가 바뀌지 않거나(서비스 워커 · 매니페스트) 크기가 커서 배포와 따로 바뀌는 파일(설치 파일)
NEVER_LONG = {"sw.js", "manifest.webmanifest", "manifest.json", "haedok.apk"}


@lru_cache(maxsize=512)
def _digest(file: str, mtime_ns: int, size: int) -> str:
    """파일 내용의 해시 앞 8자. 수정 시각·크기가 같으면 다시 읽지 않는다."""
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()[:8]


def asset_version(path: str) -> str:
    """이 파일의 버전 표시. 알 수 없으면 빈 문자열."""
    sha = os.environ.get("VERCEL_GIT_COMMIT_SHA", "")
    if sha:
        return sha[:8]
    try:
        file = (STATIC / path).resolve()
        if not file.is_relative_to(STATIC.resolve()) or not file.is_file():  # 주소의 ../ 로 밖을 보지 않는다
            return ""
        st = file.stat()
        return _digest(str(file), st.st_mtime_ns, st.st_size)
    except (OSError, ValueError):
        return ""


def static_url(path: str) -> str:
    """'app.css' 또는 '/static/app.css' → '/static/app.css?v=<버전>' (템플릿 전역)."""
    rel = path.removeprefix(PREFIX).lstrip("/")
    v = asset_version(rel)
    return f"{PREFIX}{rel}?v={v}" if v else f"{PREFIX}{rel}"


def _long_cacheable(rel: str, query: bytes) -> bool:
    if rel.rsplit("/", 1)[-1] in NEVER_LONG:
        return False
    v = parse_qs(query.decode("latin-1")).get("v", [""])[0]
    return bool(v) and v == asset_version(rel)


class StaticCache:
    """/static 응답의 캐시 헤더를 정한다. 세션 미들웨어 바깥에 둬야 Set-Cookie를 뺄 수 있다."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        path = scope.get("path", "") if scope["type"] == "http" else ""
        if not path.startswith(PREFIX):
            await self.app(scope, receive, send)
            return
        long = _long_cacheable(path.removeprefix(PREFIX), scope.get("query_string", b""))

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"set-cookie"]
                if long and message["status"] == 200:
                    headers = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                    headers += [(b"cache-control", LONG_CACHE.encode())]
                    headers += [(b"cdn-cache-control", CDN_LONG_CACHE.encode())]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)
