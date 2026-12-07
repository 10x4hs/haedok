"""정적 파일 캐시 — 템플릿의 CSS·JS 주소에 배포 버전을 붙이고, 버전이 맞는 요청만 오래 캐시한다.

Vercel에서는 /static도 함수를 거친다(vercel.json rewrites). 캐시 헤더가 없으면 매 요청이 함수 호출이다.
"""

import hashlib
import re
from pathlib import Path

import pytest

from app.core import assets
from tests.conftest import signup
from tests.test_api import upstream

TEMPLATES = Path(__file__).parents[1] / "app" / "templates"
LONG = "public, max-age=31536000, immutable"
STATIC_REF = re.compile(r"""(?:src|href)=["'](/static/[^"'?]+\.(?:css|js))["']""")
# 다른 작업이 동시에 고치는 파일(가입 화면 레이아웃 · 바닥글) — 버전 없이 남겨 둔다(캐시만 짧다)
LEFT_ALONE = {"_auth.html", "_public.html"}


def test_template_css_and_js_go_through_the_versioned_helper():
    plain = []
    for path in sorted(TEMPLATES.rglob("*.html")):
        if path.name in LEFT_ALONE:
            continue
        plain += [f"{path.relative_to(TEMPLATES)}: {m}" for m in STATIC_REF.findall(path.read_text())]
    assert plain == []


def test_version_is_the_commit_sha_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "0123456789abcdef")
    assert assets.static_url("app.css") == "/static/app.css?v=01234567"
    assert assets.static_url("/static/app.js") == "/static/app.js?v=01234567"


def test_version_falls_back_to_a_content_hash_locally(monkeypatch):
    monkeypatch.delenv("VERCEL_GIT_COMMIT_SHA", raising=False)
    digest = hashlib.sha256((assets.STATIC / "app.css").read_bytes()).hexdigest()[:8]
    assert assets.static_url("app.css") == f"/static/app.css?v={digest}"
    assert assets.static_url("does-not-exist.css") == "/static/does-not-exist.css"
    assert assets.asset_version("../core/assets.py") == ""  # static 밖은 보지 않는다


def test_local_version_changes_when_the_file_changes(monkeypatch, tmp_path):
    monkeypatch.delenv("VERCEL_GIT_COMMIT_SHA", raising=False)
    monkeypatch.setattr(assets, "STATIC", tmp_path)
    css = tmp_path / "x.css"
    css.write_text("a{}")
    before = assets.asset_version("x.css")
    css.write_text("a{color:red}")
    assert assets.asset_version("x.css") != before


@pytest.fixture
def sha(monkeypatch):
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "feedface00112233")
    return "feedface"


async def test_pages_link_versioned_assets(api, sha):
    async with api(upstream) as c:
        await signup(c)
        html = (await c.get("/library")).text
    assert f'href="/static/app.css?v={sha}"' in html and f'src="/static/fx.js?v={sha}"' in html
    assert 'href="/static/app.css"' not in html


async def test_versioned_static_is_cached_for_a_year_without_cookies(api, sha):
    async with api(upstream) as c:
        await signup(c)  # 로그인한 세션이어도 정적 응답에는 Set-Cookie가 붙지 않는다
        r = await c.get(f"/static/app.css?v={sha}")
    assert r.status_code == 200
    assert r.headers["cache-control"] == LONG
    assert r.headers["cdn-cache-control"] == "max-age=31536000"
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize("query", ["", "?v=old12345", "?v="])
async def test_unversioned_or_stale_requests_are_not_long_cached(api, sha, query):
    async with api(upstream) as c:
        r = await c.get(f"/static/app.css{query}")
    assert r.status_code == 200
    assert "immutable" not in r.headers.get("cache-control", "")
    assert "cdn-cache-control" not in r.headers


@pytest.mark.parametrize("path", ["/static/sw.js", "/static/haedok.apk", "/static/missing.css"])
async def test_service_worker_apk_and_misses_are_never_long_cached(api, sha, path):
    async with api(upstream) as c:
        r = await c.head(f"{path}?v={sha}")
    assert "immutable" not in r.headers.get("cache-control", "")
    assert "cdn-cache-control" not in r.headers


async def test_service_worker_and_manifest_keep_their_short_caching(api, sha):
    async with api(upstream) as c:
        sw = await c.get("/sw.js")
        manifest = await c.get("/manifest.webmanifest")
    assert sw.headers["cache-control"] == "no-cache"
    assert manifest.headers["cache-control"] == "public, max-age=3600"


async def test_error_page_renders_with_versioned_assets(api, sha):
    async with api(upstream) as c:
        r = await c.get("/no-such-page", headers={"accept": "text/html"})
    assert r.status_code == 404 and f"/static/app.css?v={sha}" in r.text


def test_service_worker_falls_back_to_unversioned_copy_offline():
    """프리캐시는 버전 없는 주소(/static/app.css)로 넣는다 — 끊겼을 때 ?v= 요청도 그 저장본을 쓴다."""
    sw = (assets.STATIC / "sw.js").read_text()
    assert "ignoreSearch: true" in sw
