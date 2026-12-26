"""CSP가 화면이 실제로 쓰는 것만 허락하는지 — YouTube nocookie 영상 틀, CDN 스크립트(버전 고정 + SRI)."""

import re
from pathlib import Path

from app.core import csp

TEMPLATES = Path(__file__).parents[1] / "app" / "templates"
EXTERNAL_SCRIPT = re.compile(r"<script\b[^>]*\bsrc=\"(https?://[^\"]+)\"[^>]*>")


def directive(name: str) -> list[str]:
    policy = csp.policy("abc")
    m = re.search(rf"(?:^|; ){name} ([^;]*)", policy)
    assert m, (name, policy)
    return m.group(1).split()


def external_scripts() -> list[tuple[Path, str, str]]:
    found = []
    for path in sorted(TEMPLATES.rglob("*.html")):
        for m in EXTERNAL_SCRIPT.finditer(path.read_text()):
            found.append((path, m.group(1), m.group(0)))
    return found


def test_frame_src_allows_only_the_youtube_nocookie_player():
    assert directive("frame-src") == ["https://www.youtube-nocookie.com"]
    ui = (TEMPLATES / "_ui.html").read_text()
    origins = set(re.findall(r"(https://[^/`'\"]+)/embed/", ui))
    assert origins == {"https://www.youtube-nocookie.com"}  # 템플릿이 만드는 틀이 허락된 주소와 같다


def test_script_src_lists_exact_cdn_files_not_whole_hosts():
    sources = directive("script-src")
    assert sources[:2] == ["'self'", "'nonce-abc'"]
    assert set(sources[2:]) == set(csp.CDN_SCRIPTS)
    assert "https://cdn.jsdelivr.net" not in sources and "https://unpkg.com" not in sources


def test_every_cdn_script_is_pinned_and_has_sri():
    scripts = external_scripts()
    assert {url for _, url, _ in scripts} == set(csp.CDN_SCRIPTS)
    for path, url, tag in scripts:
        assert re.search(r"@\d+\.\d+\.\d+/", url), (path.name, url)  # 버전을 고정해야 해시가 맞는다
        integrity = re.search(r'\bintegrity="([^"]+)"', tag)
        assert integrity and integrity.group(1) == csp.CDN_SCRIPTS[url], (path.name, tag)
        assert integrity.group(1).startswith("sha384-")
        assert 'crossorigin="anonymous"' in tag, (path.name, tag)


async def test_store_page_header_lets_the_video_play(api):
    from app.web import STORE, VIDEOS
    from tests.conftest import signup
    from tests.test_api import upstream

    item = next(b for b in STORE if VIDEOS.get(f"store:{b['id']}"))
    async with api(upstream) as c:
        await signup(c)
        r = await c.get(f"/store/{item['id']}")
    assert "data-yt=" in r.text
    assert "frame-src https://www.youtube-nocookie.com" in r.headers["content-security-policy"]
