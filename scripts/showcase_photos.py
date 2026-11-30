# ruff: noqa: E501 — 장면 HTML은 한 줄씩 두는 편이 읽기 쉽다
"""샘플 독자 게시물용 '내가 찍은 사진' — readme_photos.py 와 같은 방법(표지 그림 + HTML 장면 → JPEG)을
표지 · 장면마다 바꿔 끼울 수 있게 넓혔다. 사람 · 상표 없이 표지(app/static/covers/showcase)만 쓴다.

    uv run -q --no-project --with playwright python scripts/showcase_photos.py app/data/showcase/photos

- 무엇을 그릴지는 showcase_data.POSTS 가 정한다(게시물에 붙는 (표지, 장면) 짝만, 지금 43장).
- 파일 이름 <표지>-<장면>.jpg, 4:5 장면은 1080×1350 · 1:1 장면은 1080×1080.
- 한 장이 340 KB 를 넘으면 화질을 낮춰 다시 찍는다(앱 상한 400 KB — post_photos.check_upload).
- 폴더에 manifest.json(파일 · 표지 · 장면 · 크기 · 바이트)을 같이 쓴다.
- page(필사 노트) 장면은 게시물 문장(책의 quote)을 손글씨처럼 옮겨 적는다.

seed_showcase.py 가 이 폴더를 읽는다. 따로 받은 크로미움을 쓰려면 CHROME=/path/to/chrome.
"""

import asyncio
import base64
import hashlib
import html
import importlib.util
import json
import os
import random
import sys
from dataclasses import dataclass
from pathlib import Path

# 내용은 app/services/showcase_data.py(의존성 없는 데이터) — 앱 패키지를 들이지 않고 파일로 읽는다
_spec = importlib.util.spec_from_file_location(
    "showcase_data", Path(__file__).resolve().parent.parent / "app" / "services" / "showcase_data.py"
)
data = importlib.util.module_from_spec(_spec)
sys.modules["showcase_data"] = data
_spec.loader.exec_module(data)

COV = Path(__file__).resolve().parent.parent / "app" / "static" / "covers" / "showcase"
CHROME = os.environ.get("CHROME") or None
LIMIT = 340_000  # 앱 상한(400 KB)보다 넉넉히 작게
SIZES = {"4:5": (1080, 1350), "1:1": (1080, 1080)}

BASE = """<style>*{box-sizing:border-box;margin:0}body{width:%dpx;height:%dpx;overflow:hidden;position:relative;font-family:'Apple SD Gothic Neo','Noto Sans KR',sans-serif}
.bk{position:absolute;border-radius:3px 7px 7px 3px}.bk img{display:block;width:100%%;border-radius:inherit}
.bk::after{content:'';position:absolute;inset:0;border-radius:inherit;background:linear-gradient(90deg,rgba(0,0,0,.22),rgba(255,255,255,.12) 2.5%%,transparent 6%%,transparent 92%%,rgba(0,0,0,.08))}
.ab{position:absolute}</style>"""


@dataclass
class Ctx:
    cover: str  # 표지 data: 주소
    rot: float  # 장면마다 조금씩 다른 기울기
    rng: random.Random
    quote: str
    title: str
    author: str


def cov(name: str) -> str:
    return "data:image/jpeg;base64," + base64.b64encode((COV / name).read_bytes()).decode()


def book(c: Ctx, x: int, y: int, w: int, rot: float, shadow: str = "26px 44px 60px rgba(0,0,0,.5)") -> str:
    """표지 한 권 — 오른쪽 · 아래에 책장(종이) 두께를 살짝 보이게 그린다."""
    return (
        f'<div class=bk style="left:{x}px;top:{y}px;width:{w}px;transform:rotate({rot:.1f}deg);'
        f'box-shadow:5px 5px 0 -1px #f4efe4,7px 7px 0 -1px #d6cebd,{shadow}"><img src="{c.cover}"></div>'
    )


def light(at: str, color: str = "rgba(255,225,180,.28)", size: str = "100% 80%") -> str:
    return f'<div class=ab style="inset:0;background:radial-gradient({size} at {at},{color},transparent 62%)"></div>'


def mug(x: int, y: int, d: int, coffee: str = "#3a2416", rim: str = "#f6f1ea") -> str:
    """위에서 본 찻잔(받침 없이)."""
    return (
        f'<div class=ab style="left:{x}px;top:{y}px;width:{d}px;height:{d}px;border-radius:50%;'
        f"background:radial-gradient(circle,{coffee} 0 55%,#c49a6c 56% 58%,{rim} 59% 100%);box-shadow:16px 28px 40px rgba(0,0,0,.45)\"></div>"
    )


def pen(x: int, y: int, length: int, rot: float, body: str = "#1d1d1f", tip: str = "#c0a060") -> str:
    return (
        f'<div class=ab style="left:{x}px;top:{y}px;width:{length}px;height:24px;transform:rotate({rot}deg);border-radius:12px;'
        f'background:linear-gradient(90deg,{body},{body} 80%,{tip} 80% 86%,{body} 86%);box-shadow:10px 16px 22px rgba(0,0,0,.4)"></div>'
    )


def spines(rng: random.Random, rows: int, per_row: int, height: int, palette: list[str]) -> str:
    """책장 칸마다 꽂힌 책등 — 높이 · 두께 · 색을 씨앗으로 정한다."""
    out = []
    for _ in range(rows):
        books = []
        for _ in range(per_row):
            h = int(height * rng.uniform(0.62, 0.95))
            w = rng.choice((30, 36, 42, 50, 58))
            col = rng.choice(palette)
            books.append(
                f'<div style="width:{w}px;height:{h}px;border-radius:3px 3px 0 0;flex:none;'
                f'background:linear-gradient(90deg,rgba(255,255,255,.14),transparent 30%,rgba(0,0,0,.25)),{col}"></div>'
            )
        out.append(
            f'<div style="display:flex;align-items:flex-end;gap:5px;height:{height}px;overflow:hidden;border-bottom:24px solid #5c4030;box-shadow:0 26px 26px -18px rgba(0,0,0,.6)">'
            + "".join(books)
            + "</div>"
        )
    return "".join(out)


SPINE_COLORS = ["#6b1f2a", "#2f4a2b", "#c48a2c", "#4b2a4f", "#384250", "#0f5257", "#a1461f", "#e8e1d1", "#1d2a44", "#8a6d3b"]


# ── 장면들(4:5) ─────────────────────────────────────────────────────────────────────────────


def desk(c: Ctx) -> str:
    """나무 책상 위 책 · 커피 · 펜."""
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(92deg,rgba(0,0,0,.06) 0 3px,transparent 3px 22px),linear-gradient(160deg,#8a5a36,#6b4226 55%,#4a2c18)"></div>
   {book(c, 170, 260, 540, c.rot - 6)}
   {mug(690, 110, 320)}
   {pen(600, 1060, 380, -24)}
   {light("30% 10%", "rgba(255,220,170,.25)", "120% 90%")}<div class=ab style="inset:0;background:radial-gradient(90% 80% at 80% 100%,rgba(0,0,0,.35),transparent)"></div>"""


def page(c: Ctx) -> str:
    """필사 노트 — 게시물 문장을 손글씨처럼 옮겨 적고 형광펜, 옆에 책."""
    q = html.escape(c.quote)
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(90deg,rgba(0,0,0,.04) 0 2px,transparent 2px 18px),linear-gradient(170deg,#d9c6a8,#bba184)"></div>
   <div class=ab style="left:110px;top:120px;width:860px;height:1020px;transform:rotate(-2deg);border-radius:8px;box-shadow:0 40px 70px rgba(60,40,20,.45);
     background:linear-gradient(90deg,transparent 108px,rgba(220,90,90,.5) 108px 111px,transparent 111px),repeating-linear-gradient(180deg,transparent 0 62px,#c7d3e3 62px 64px),#fbf8f1;background-position:0 0,0 26px,0 0"></div>
   <div class=ab style="left:250px;top:192px;width:660px;transform:rotate(-2deg);font-family:'Nanum Pen Script','AppleMyungjo','Noto Serif KR',serif;color:#2c3a5a;font-size:58px;line-height:64px;word-break:keep-all">
     <span style="background:linear-gradient(transparent 52%,rgba(255,224,90,.8) 52% 90%,transparent 90%)">{q}</span>
     <div style="margin-top:64px;font-size:40px;color:#55607a">— {html.escape(c.author)}, 「{html.escape(c.title)}」</div></div>
   {book(c, 600, 850, 400, c.rot + 9)}
   <div class=ab style="left:90px;top:1150px;width:330px;height:30px;transform:rotate(-14deg);border-radius:15px;background:linear-gradient(90deg,#ffe15a,#ffe15a 76%,#f2f2f2 76%);box-shadow:8px 14px 18px rgba(0,0,0,.3)"></div>
   {light("20% 0%", "rgba(255,240,200,.3)")}"""


def cafe(c: Ctx) -> str:
    """창가 카페 — 흐린 바깥 불빛 · 책 · 라테."""
    bokeh = "".join(
        f'<div class=ab style="left:{c.rng.randint(0, 1000)}px;top:{c.rng.randint(0, 600)}px;width:{(d := c.rng.randint(50, 170))}px;height:{d}px;border-radius:50%;background:rgba(255,{c.rng.randint(170, 225)},160,.33);filter:blur(7px)"></div>'
        for _ in range(18)
    )
    return f"""<div class=ab style="inset:0;background:linear-gradient(180deg,#a7c4d8 0%,#e9d8bf 52%,#5a3d28 52.2%,#3e2a1c)"></div>
   <div class=ab style="left:0;right:0;top:0;height:700px;background:repeating-linear-gradient(90deg,transparent 0 340px,#2b2b2b 340px 360px)"></div>
   {bokeh}
   {book(c, 120, 760, 430, c.rot + 11, "24px 40px 60px rgba(0,0,0,.6)")}
   <div class=ab style="left:680px;top:830px;width:300px;height:300px;border-radius:50%;background:radial-gradient(circle,#efe2cf 0 30%,#b88a5c 31% 52%,#fafafa 53% 100%);box-shadow:16px 30px 44px rgba(0,0,0,.5)"></div>
   {light("50% 30%", "rgba(255,255,255,.18)", "70% 50%")}"""


def shelf(c: Ctx) -> str:
    """책장 앞 — 뒤의 책장은 흐리게, 표지가 보이게 세워 둔 책."""
    return f"""<div class=ab style="inset:0;background:#3b2a1f"></div>
   <div class=ab style="inset:30px;display:grid;gap:30px;filter:blur(3px)">{spines(c.rng, 4, 22, 262, SPINE_COLORS)}</div>
   <div class=ab style="left:0;right:0;bottom:0;height:260px;background:linear-gradient(180deg,#6a4a34,#4a3222);box-shadow:0 -10px 30px rgba(0,0,0,.5)"></div>
   {book(c, 300, 330, 480, c.rot * 0.4, "30px 40px 60px rgba(0,0,0,.65)")}
   <div class=ab style="left:760px;top:930px;width:120px;height:170px;border-radius:12px 12px 30px 30px;background:linear-gradient(90deg,#c9b8a0,#e9dcc7 40%,#b8a68c);box-shadow:12px 20px 26px rgba(0,0,0,.45)"></div>
   <div class=ab style="left:720px;top:780px;width:200px;height:190px;border-radius:50%;background:radial-gradient(circle at 40% 40%,#7fa86a,#3d6b3a 70%);filter:blur(1px)"></div>
   {light("50% 30%", "rgba(255,210,150,.22)", "90% 70%")}"""


def lamp(c: Ctx) -> str:
    """밤 책상 — 스탠드 불빛 아래 책 · 찻잔 · 연필."""
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(91deg,rgba(0,0,0,.08) 0 3px,transparent 3px 26px),linear-gradient(170deg,#3a2a1e,#22180f 60%,#120c07)"></div>
   <div class=ab style="left:-60px;top:-40px;width:420px;height:300px;clip-path:polygon(28% 0,72% 0,100% 100%,0 100%);background:linear-gradient(180deg,#2c2c2e,#1a1a1c);transform:rotate(-18deg)"></div>
   <div class=ab style="left:-10px;top:190px;width:380px;height:40px;border-radius:50%;background:radial-gradient(ellipse,#fff3d6,#ffcf80 60%,transparent 72%);transform:rotate(-18deg);filter:blur(2px)"></div>
   <div class=ab style="inset:0;background:radial-gradient(70% 55% at 42% 52%,rgba(255,196,120,.55),rgba(255,170,90,.18) 55%,transparent 75%);mix-blend-mode:screen"></div>
   {book(c, 300, 450, 480, c.rot - 4, "30px 46px 70px rgba(0,0,0,.75)")}
   {mug(760, 980, 240, "#7a3b1c", "#ece4d8")}
   {pen(110, 1110, 360, 16, "#d9a441", "#f4c7a1")}
   <div class=ab style="inset:0;background:radial-gradient(120% 90% at 45% 50%,transparent 45%,rgba(0,0,0,.55))"></div>"""


def train(c: Ctx) -> str:
    """기차 창가 — 흐르는 바깥 풍경 · 접이식 탁자 위 책."""
    hills = "".join(
        f'<div class=ab style="left:{c.rng.randint(-200, 700)}px;top:{c.rng.randint(300, 420)}px;width:{c.rng.randint(500, 900)}px;height:420px;border-radius:50%;background:{col}"></div>'
        for col in ("#86a86a", "#6f9659", "#9cb97b", "#5d8450")
    )
    return f"""<div class=ab style="inset:0;background:linear-gradient(180deg,#d9d3c6,#c8c0b0)"></div>
   <div class=ab style="left:90px;top:100px;width:900px;height:660px;border-radius:70px;overflow:hidden;border:28px solid #b5ad9d;box-shadow:inset 0 0 40px rgba(0,0,0,.35)">
     <div class=ab style="inset:0;background:linear-gradient(180deg,#a9cbe4,#e6eef2 55%,#cfdcc4);filter:blur(1px)"></div>
     <div class=ab style="inset:0;filter:blur(5px)">{hills}</div>
     <div class=ab style="inset:0;background:repeating-linear-gradient(180deg,transparent 0 14px,rgba(255,255,255,.12) 14px 16px);filter:blur(2px)"></div>
     <div class=ab style="inset:0;background:linear-gradient(115deg,rgba(255,255,255,.35),transparent 40%)"></div></div>
   <div class=ab style="left:0;right:0;top:800px;bottom:0;background:linear-gradient(180deg,#8a8173,#6f675b);box-shadow:0 -8px 24px rgba(0,0,0,.3)"></div>
   {book(c, 190, 830, 430, c.rot + 7)}
   <div class=ab style="left:720px;top:880px;width:230px;height:230px;border-radius:50%;background:radial-gradient(circle,#fff 0 8%,#e9e6e1 9% 62%,#c9a77d 63% 100%);box-shadow:14px 26px 36px rgba(0,0,0,.45)"></div>
   {light("70% 20%", "rgba(255,250,235,.25)")}"""


def rain(c: Ctx) -> str:
    """비 오는 창가 — 흐린 밤 불빛 · 빗방울 · 창턱 위 책과 초."""
    lights = "".join(
        f'<div class=ab style="left:{c.rng.randint(0, 1040)}px;top:{c.rng.randint(0, 700)}px;width:{(d := c.rng.randint(40, 130))}px;height:{d}px;border-radius:50%;background:{c.rng.choice(("rgba(255,190,110,.45)", "rgba(140,190,255,.4)", "rgba(255,120,120,.35)"))};filter:blur(10px)"></div>'
        for _ in range(24)
    )
    drops = "".join(
        f'<div class=ab style="left:{c.rng.randint(0, 1070)}px;top:{c.rng.randint(0, 760)}px;width:{(d := c.rng.randint(8, 26))}px;height:{int(d * 1.4)}px;border-radius:50% 50% 50% 50% / 40% 40% 60% 60%;background:radial-gradient(circle at 40% 35%,rgba(255,255,255,.7),rgba(190,210,235,.18) 45%,rgba(0,0,0,.3) 85%)"></div>'
        for _ in range(90)
    ) + "".join(
        f'<div class=ab style="left:{c.rng.randint(0, 1070)}px;top:{c.rng.randint(0, 700)}px;width:3px;height:{c.rng.randint(40, 140)}px;border-radius:2px;background:linear-gradient(180deg,transparent,rgba(220,232,250,.4))"></div>'
        for _ in range(26)
    )
    return f"""<div class=ab style="inset:0;background:linear-gradient(180deg,#1d2a3c,#2b3a4f 60%,#1a2230)"></div>
   {lights}{drops}
   <div class=ab style="left:0;right:0;top:0;height:780px;background:linear-gradient(90deg,#20262e 0 18px,transparent 18px calc(100% - 18px),#20262e calc(100% - 18px))"></div>
   <div class=ab style="left:0;right:0;top:780px;bottom:0;background:linear-gradient(180deg,#d8cdbb,#b9ab95);box-shadow:0 -10px 30px rgba(0,0,0,.5)"></div>
   {book(c, 300, 820, 440, c.rot - 8, "22px 36px 50px rgba(0,0,0,.5)")}
   <div class=ab style="left:810px;top:880px;width:150px;height:150px;border-radius:50%;background:radial-gradient(circle,#ffd36b 0 8%,#f3eee4 9% 70%,#c9bfae 71%);box-shadow:10px 20px 28px rgba(0,0,0,.4)"></div>
   <div class=ab style="left:720px;top:780px;width:330px;height:330px;border-radius:50%;background:radial-gradient(circle,rgba(255,200,110,.35),transparent 65%)"></div>"""


def library(c: Ctx) -> str:
    """도서관 긴 책상 — 흐린 책장 · 초록 스탠드 · 노트."""
    return f"""<div class=ab style="inset:0;background:#4a3a2c"></div>
   <div class=ab style="left:20px;right:20px;top:20px;display:grid;gap:22px;filter:blur(6px)">{spines(c.rng, 3, 24, 170, SPINE_COLORS)}</div>
   <div class=ab style="left:0;right:0;top:600px;bottom:0;background:repeating-linear-gradient(178deg,rgba(0,0,0,.05) 0 3px,transparent 3px 30px),linear-gradient(180deg,#c99d6b,#a87a4b);box-shadow:0 -14px 30px rgba(0,0,0,.45)"></div>
   <div class=ab style="left:760px;top:430px;width:300px;height:120px;border-radius:150px 150px 20px 20px;background:linear-gradient(180deg,#2f6b46,#1d4a2f);box-shadow:0 20px 40px rgba(0,0,0,.4)"></div>
   <div class=ab style="left:560px;top:470px;width:700px;height:520px;background:radial-gradient(ellipse at 50% 20%,rgba(255,236,170,.5),transparent 65%)"></div>
   {book(c, 150, 660, 420, c.rot - 5)}
   <div class=ab style="left:640px;top:760px;width:380px;height:500px;transform:rotate(6deg);border-radius:4px;background:repeating-linear-gradient(180deg,transparent 0 38px,#cfd8e4 38px 40px),#fbfaf6;box-shadow:16px 30px 40px rgba(0,0,0,.35)"></div>
   {pen(600, 1180, 330, -32, "#2e5d8c", "#e8d9b5")}
   {light("70% 40%", "rgba(255,230,170,.18)")}"""


# ── 장면들(1:1) ─────────────────────────────────────────────────────────────────────────────


def bed(c: Ctx) -> str:
    """침대 위 책 · 니트 담요."""
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(45deg,rgba(0,0,0,.025) 0 2px,transparent 2px 6px),linear-gradient(135deg,#eef0f3,#cfd5dc)"></div>
   <div class=ab style="left:620px;top:560px;width:620px;height:620px;transform:rotate(-14deg);border-radius:40px;background:repeating-linear-gradient(90deg,#d9c2a3 0 22px,#cfb594 22px 44px);box-shadow:-10px -10px 40px rgba(60,50,40,.25)"></div>
   {book(c, 260, 160, 460, c.rot - 6, "24px 36px 50px rgba(30,40,60,.35)")}
   {light("20% 10%", "rgba(255,250,240,.5)", "80% 60%")}"""


def park(c: Ctx) -> str:
    """공원 벤치 위 책."""
    return f"""<div class=ab style="inset:0;background:radial-gradient(circle at 20% 20%,#cfe6a8,transparent 30%),radial-gradient(circle at 80% 10%,#9cc47a,transparent 35%),linear-gradient(#7fae5a,#4f7d3a)"></div>
   <div class=ab style="left:0;right:0;top:520px;height:560px;background:repeating-linear-gradient(0deg,#8b6a4a 0 90px,#5a4230 90px 104px)"></div>
   {book(c, 330, 280, 420, c.rot + 4, "20px 40px 50px rgba(0,0,0,.45)")}
   {light("30% 0%", "rgba(255,250,210,.3)")}"""


def picnic(c: Ctx) -> str:
    """체크무늬 돗자리 · 사과 · 보온병."""
    apples = "".join(
        f'<div class=ab style="left:{x}px;top:{y}px;width:120px;height:112px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#ff8a7a,#c8242c 55%,#7d1218);box-shadow:10px 18px 22px rgba(0,0,0,.35)"></div>'
        for x, y in ((80, 760), (190, 820))
    )
    return f"""<div class=ab style="inset:0;background:radial-gradient(circle at 10% 90%,#a9cf7a,transparent 35%),linear-gradient(#78a957,#4d7e38)"></div>
   <div class=ab style="left:-120px;top:-80px;width:1260px;height:1200px;transform:rotate(-7deg);background:repeating-linear-gradient(0deg,rgba(196,46,58,.5) 0 70px,transparent 70px 140px),repeating-linear-gradient(90deg,rgba(196,46,58,.5) 0 70px,transparent 70px 140px),#fbf6ee;box-shadow:0 0 40px rgba(0,0,0,.3)"></div>
   {book(c, 330, 180, 420, c.rot + 5)}
   {apples}
   <div class=ab style="left:830px;top:620px;width:150px;height:360px;transform:rotate(14deg);border-radius:30px;background:linear-gradient(90deg,#2f5d74,#4e8aa8 40%,#244a5e);box-shadow:14px 24px 30px rgba(0,0,0,.4)"></div>
   {light("70% 10%", "rgba(255,250,220,.35)")}"""


def beach(c: Ctx) -> str:
    """모래사장 — 파도 · 선글라스 · 조개."""
    grains = "".join(
        f'<div class=ab style="left:{c.rng.randint(0, 1075)}px;top:{c.rng.randint(300, 1075)}px;width:4px;height:4px;border-radius:50%;background:rgba(120,90,50,.35)"></div>'
        for _ in range(140)
    )
    foam = "".join(  # 밀려온 물거품 — 흐린 흰 타원을 겹친다
        f'<div class=ab style="left:{x - 40}px;top:{c.rng.randint(255, 300)}px;width:{c.rng.randint(180, 320)}px;height:{c.rng.randint(26, 46)}px;border-radius:50%;background:rgba(255,255,255,.85);filter:blur(5px)"></div>'
        for x in range(0, 1120, 110)
    )
    return f"""<div class=ab style="inset:0;background:linear-gradient(180deg,#2f8fa3 0,#5fb5c0 22%,#e9f4f1 30%,#ead6ab 33%,#e2c995 70%,#d6b97f)"></div>
   <div class=ab style="left:0;right:0;top:300px;height:80px;background:linear-gradient(180deg,rgba(170,140,90,.35),transparent);filter:blur(6px)"></div>
   {foam}{grains}
   {book(c, 300, 330, 430, c.rot - 7, "34px 30px 40px rgba(120,80,30,.45)")}
   <div class=ab style="left:740px;top:760px;width:260px;height:90px;transform:rotate(-12deg)">
     <div class=ab style="left:0;top:0;width:110px;height:84px;border-radius:45%;background:radial-gradient(circle at 35% 30%,#6b6b6b,#111 60%)"></div>
     <div class=ab style="left:150px;top:0;width:110px;height:84px;border-radius:45%;background:radial-gradient(circle at 35% 30%,#6b6b6b,#111 60%)"></div>
     <div class=ab style="left:104px;top:22px;width:52px;height:10px;border-radius:5px;background:#111"></div></div>
   <div class=ab style="left:110px;top:840px;width:130px;height:110px;border-radius:65px 65px 16px 16px;transform:rotate(20deg);background:repeating-conic-gradient(from 270deg at 50% 100%,#f3c9b8 0 9deg,#e7a991 9deg 18deg);box-shadow:8px 14px 16px rgba(120,80,30,.35)"></div>
   {light("60% 0%", "rgba(255,255,230,.35)")}"""


def bedside(c: Ctx) -> str:
    """머리맡 협탁 — 책 · 꺼진 휴대폰 · 안경 · 물컵, 스탠드 불빛."""
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(90deg,rgba(0,0,0,.05) 0 3px,transparent 3px 24px),linear-gradient(160deg,#9b7350,#6e4c31)"></div>
   {book(c, 140, 170, 430, c.rot - 9)}
   <div class=ab style="left:660px;top:120px;width:220px;height:440px;transform:rotate(10deg);border-radius:34px;background:#1a1a1c;padding:10px;box-shadow:16px 30px 40px rgba(0,0,0,.5)"><div style="width:100%;height:100%;border-radius:26px;background:linear-gradient(150deg,#2b2d33,#131417 60%)"></div></div>
   <div class=ab style="left:600px;top:700px;width:380px;height:130px;transform:rotate(-8deg)">
     <div class=ab style="left:0;top:0;width:150px;height:120px;border-radius:50%;border:8px solid #2a2622;background:rgba(220,235,255,.12)"></div>
     <div class=ab style="left:210px;top:0;width:150px;height:120px;border-radius:50%;border:8px solid #2a2622;background:rgba(220,235,255,.12)"></div>
     <div class=ab style="left:146px;top:40px;width:68px;height:12px;border-radius:6px;border-top:8px solid #2a2622"></div></div>
   <div class=ab style="left:820px;top:860px;width:170px;height:170px;border-radius:50%;background:radial-gradient(circle,rgba(210,230,240,.5) 0 60%,rgba(255,255,255,.8) 62% 66%,rgba(200,220,230,.4) 68%);box-shadow:10px 18px 26px rgba(0,0,0,.35)"></div>
   <div class=ab style="inset:0;background:radial-gradient(70% 60% at 85% 0%,rgba(255,200,130,.45),transparent 65%),radial-gradient(120% 100% at 40% 60%,transparent 50%,rgba(0,0,0,.4))"></div>"""


def flatlay(c: Ctx) -> str:
    """리넨 위에서 내려다본 책 · 찻잔 · 마른 꽃."""
    def bloom(col: str) -> str:  # 안개꽃처럼 작은 송이 여러 개
        return "".join(
            f'<div style="position:absolute;left:{c.rng.randint(-34, 22)}px;top:{c.rng.randint(-40, 10)}px;width:{(d := c.rng.randint(14, 24))}px;height:{d}px;border-radius:50%;background:{col};box-shadow:2px 4px 4px rgba(80,60,40,.25)"></div>'
            for _ in range(7)
        )

    flowers = "".join(
        f'<div class=ab style="left:{70 + i * 30}px;top:{700 + (i % 3) * 26}px;width:3px;height:330px;transform:rotate({-34 + i * 8}deg);transform-origin:bottom;background:#8f8a5e">'
        f"{bloom(col)}</div>"
        for i, col in enumerate(("#d9a6a0", "#efe3c2", "#b98aa8", "#e6b8a8", "#c7b2d6", "#efe3c2", "#e8c3a0"))
    )
    flowers += '<div class=ab style="left:90px;top:960px;width:230px;height:26px;transform:rotate(-8deg);border-radius:6px;background:#c9b48f"></div>'
    return f"""<div class=ab style="inset:0;background:repeating-linear-gradient(0deg,rgba(0,0,0,.025) 0 2px,transparent 2px 5px),repeating-linear-gradient(90deg,rgba(0,0,0,.02) 0 2px,transparent 2px 5px),#ece5d9"></div>
   {flowers}
   {book(c, 330, 150, 430, c.rot + 3, "18px 30px 40px rgba(80,60,40,.35)")}
   <div class=ab style="left:790px;top:110px;width:250px;height:250px;border-radius:50%;background:radial-gradient(circle,#b8743b 0 46%,#f8f5ef 47% 62%,#e9e3d8 63% 100%);box-shadow:12px 22px 30px rgba(80,60,40,.3)"></div>
   <div class=ab style="left:690px;top:640px;width:28px;height:420px;transform:rotate(18deg);background:#8b2f3c;box-shadow:4px 8px 10px rgba(0,0,0,.2)"></div>
   {light("20% 0%", "rgba(255,252,240,.35)")}"""


DRAW = {
    "desk": desk,
    "page": page,
    "cafe": cafe,
    "shelf": shelf,
    "lamp": lamp,
    "train": train,
    "rain": rain,
    "library": library,
    "bed": bed,
    "park": park,
    "picnic": picnic,
    "beach": beach,
    "bedside": bedside,
    "flatlay": flatlay,
}


def scene_html(cover_slug: str, scene: str) -> tuple[int, int, str]:
    """(가로, 세로, HTML). 같은 (표지, 장면)이면 늘 같은 그림이 나온다."""
    b = data.SHOWCASE[cover_slug]
    if scene == "page" and not b.quote:
        raise ValueError(f"{cover_slug}: 문장이 없는 책은 필사(page) 장면을 쓸 수 없어요")
    seed = int(hashlib.sha256(f"{cover_slug}/{scene}".encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    ctx = Ctx(cov(f"{cover_slug}.jpg"), rng.uniform(-5, 5), rng, b.quote or "", b.title, b.author)
    w, h = SIZES[data.SCENES[scene]]
    return w, h, BASE % (w, h) + DRAW[scene](ctx)


async def shoot(browser, w: int, h: int, body: str) -> bytes:
    pg = await browser.new_page(viewport={"width": w, "height": h})
    try:
        await pg.set_content(body)
        await pg.wait_for_timeout(250)
        for quality in (80, 72, 64, 56):
            shot = await pg.screenshot(type="jpeg", quality=quality)
            if len(shot) <= LIMIT:
                break
        return shot
    finally:
        await pg.close()


async def main(out: Path) -> None:
    from playwright.async_api import async_playwright

    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=CHROME)
        try:
            for cover_slug, scene in data.photo_plan():
                w, h, body = scene_html(cover_slug, scene)
                shot = await shoot(browser, w, h, body)
                if len(shot) > LIMIT:
                    raise SystemExit(f"{cover_slug}-{scene}: {len(shot)} B — 화질을 낮춰도 {LIMIT} B 를 넘어요")
                name = data.photo_name(cover_slug, scene)
                (out / name).write_bytes(shot)
                manifest.append(
                    {"file": name, "cover": cover_slug, "scene": scene, "width": w, "height": h, "bytes": len(shot)}
                )
                print(f"{name:34} {w}×{h} {len(shot) // 1024} KB")
        finally:
            await browser.close()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    sizes = [m["bytes"] for m in manifest]
    print(f"{len(manifest)}장 · 가장 큰 사진 {max(sizes) // 1024} KB · 평균 {sum(sizes) // len(sizes) // 1024} KB → {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("쓰는 법: python scripts/showcase_photos.py <사진 폴더>")
    asyncio.run(main(Path(sys.argv[1])))
