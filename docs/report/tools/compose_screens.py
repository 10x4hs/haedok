"""보고서용 화면 묶음 그림을 만든다 — 휴대폰 화면 여러 장을 한 줄로 놓고 아래에 이름표를 단다.

    uv run --no-project --with pillow python docs/report/tools/compose_screens.py

입력은 저장소의 docs/images/ 스크린샷(예시 계정으로 찍은 것)이고, 결과는 docs/report/img/scr-*.jpg 이다.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "docs/images/app"
OUT = ROOT / "docs/report/img"
FONT = "/System/Library/Fonts/AppleSDGothicNeo.ttc"

GROUPS = {
    "scr-home": [
        (APP / "2-home.jpg", "홈"),
        (APP / "3-explore.jpg", "탐색"),
        (APP / "4-store.jpg", "서점 상세"),
    ],
    "scr-reader": [
        (APP / "5-reader.jpg", "리더 — 읽기 시간 고리"),
        (APP / "6-react.jpg", "문단 반응 시트"),
        (OUT / "src-ai-ask-frame.png", "책에게 물어보기"),
    ],
    "scr-race": [
        (APP / "12-races.jpg", "대결 목록"),
        (APP / "7-race.jpg", "대결방 레이스 트랙"),
        (APP / "13-together.jpg", "같이 읽을 사람 모집"),
    ],
    "scr-community": [
        (APP / "24-feed.jpg", "피드"),
        (APP / "26-post.jpg", "게시물"),
        (APP / "16-chat-room.jpg", "방 채팅 — 잠긴 메시지"),
    ],
    "scr-goals": [
        (APP / "8-me.jpg", "하루 목표 · 잔디"),
        (APP / "18-mileage.jpg", "마일리지"),
        (APP / "19-leaderboard.jpg", "마일리지 순위"),
    ],
}
WIDE: dict[str, list[tuple[Path, str]]] = {}

H = 1100  # 휴대폰 화면 한 장의 높이(px)
GAP = 36
LABEL = 64
BG = (255, 255, 255)


def fit(path: Path, height: int) -> Image.Image:
    im = Image.open(path).convert("RGB")
    w = round(im.width * height / im.height)
    return im.resize((w, height), Image.LANCZOS)


def frame(im: Image.Image) -> Image.Image:
    """얇은 테두리로 어두운 화면과 흰 바탕을 나눈다."""
    out = Image.new("RGB", (im.width + 4, im.height + 4), (200, 206, 214))
    out.paste(im, (2, 2))
    return out


def compose(name: str, items: list[tuple[Path, str]], height: int) -> None:
    font = ImageFont.truetype(FONT, 34)
    ims = [frame(fit(p, height)) for p, _ in items]
    width = sum(i.width for i in ims) + GAP * (len(ims) + 1)
    canvas = Image.new("RGB", (width, ims[0].height + LABEL + GAP * 2), BG)
    draw = ImageDraw.Draw(canvas)
    x = GAP
    for im, (_, label) in zip(ims, items, strict=True):
        canvas.paste(im, (x, GAP))
        tw = draw.textlength(label, font=font)
        draw.text((x + (im.width - tw) / 2, GAP + im.height + 14), label, fill=(40, 48, 60), font=font)
        x += im.width + GAP
    canvas.save(OUT / f"{name}.jpg", quality=84, optimize=True)
    print(name, canvas.size)


if __name__ == "__main__":
    for name, items in GROUPS.items():
        compose(name, items, H)
    for name, items in WIDE.items():
        compose(name, items, 640)
