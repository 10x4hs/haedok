"""index.html 의 window.render(t) 를 30fps 로 찍는다.

    python render.py <out dir>             # 전부(000000.jpg …)
    python render.py <out dir> 1.2 5 9.8   # 그 시각(초)들만 — 미리 보기
"""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent


async def main(out: Path, times: list[float]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={"width": 1080, "height": 1920})
        await page.goto(HERE.joinpath("index.html").as_uri())
        await page.evaluate("window.ready")
        duration, fps = await page.evaluate("[window.DURATION, window.FPS]")
        if times:
            for t in times:
                await page.evaluate("t => window.render(t)", t)
                await page.screenshot(path=str(out / f"t{t:05.2f}.jpg"), type="jpeg", quality=88)
        else:
            total = round(duration * fps)
            for i in range(total):
                await page.evaluate("t => window.render(t)", i / fps)
                await page.screenshot(path=str(out / f"{i:06d}.jpg"), type="jpeg", quality=95)
                if i % 150 == 0:
                    print(i, "/", total, flush=True)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), [float(x) for x in sys.argv[2:]]))
