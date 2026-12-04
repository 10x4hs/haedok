"""광고 영상에 넣을 앱 화면을 찍는다(390×844 @3x) — 8147번에 떠 있는 예시 앱에서.

    python capture.py <out dir> <dark|light>

커뮤니티 · 탐색 격자 · 동그라미 넘겨 보기 · 하루 목표 · 홈, 그리고 「동백꽃」을 실제로 열어 리더 두 쪽.
"""

import asyncio
import sys

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8147"
EMAIL, PASSWORD = "harin@example.com", "password123"


async def main(out: str, scheme: str) -> None:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=3,
            color_scheme=scheme,
            has_touch=True,
            is_mobile=True,
        )
        page = await ctx.new_page()
        await page.goto(f"{BASE}/login")
        await page.fill('input[name="email"]', EMAIL)
        await page.keyboard.press("Enter")
        await page.wait_for_selector('input[name="password"]', state="visible")
        await page.fill('input[name="password"]', PASSWORD)
        await page.keyboard.press("Enter")
        await page.wait_for_url(f"{BASE}/")

        async def shot(name: str, wait: int = 900) -> None:
            await page.wait_for_timeout(wait)
            await page.screenshot(path=f"{out}/{name}.png")

        await page.goto(f"{BASE}/community")
        await shot("feed")
        await page.mouse.wheel(0, 560)
        await shot("feed2")
        await page.goto(f"{BASE}/community?tab=all")
        await shot("explore")
        await page.goto(f"{BASE}/community")
        await page.wait_for_timeout(600)
        await page.click("li[data-story]:nth-of-type(4) a")
        await shot("story", 1400)
        await page.goto(f"{BASE}/me")
        await page.evaluate("document.querySelector('#goal')?.scrollIntoView({block:'start'})")
        await shot("goal")
        await page.goto(f"{BASE}/")
        await shot("home", 1800)

        # 리더: 위키문헌에서 「동백꽃」을 실제로 불러와 연다(네트워크 필요)
        await page.goto(f"{BASE}/discover?g=all")
        links = await page.eval_on_selector_all(
            'a[href^="/open/"]', "els => els.map(e => [e.getAttribute('href'), e.textContent.trim()])"
        )
        href = next(h for h, text in links if "동백꽃" in text)
        await page.goto(BASE + href)
        await shot("reader", 4000)
        await page.keyboard.press("ArrowRight")
        await shot("reader2", 1500)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
