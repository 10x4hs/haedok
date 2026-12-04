"""HWP 양식용 축약판(hwp/report-hwp.md)을 붙여넣기 단위 파일로 나눈다.

    uv run --no-project --with pillow --with python-docx --with playwright --with pypdf \
        python docs/report/tools/hwp_pack.py [--pdf 미리보기.pdf]

만드는 것(docs/report/hwp/)
- sections/NNN-*.txt  제목 · 본문 · 캡션 단위. 문단마다 한 줄, 빈 줄 없음, 탭 없음, 마크다운 기호 없음
- tables/NNN-tabK.tsv 표. 첫 행이 머리글, 칸은 탭으로 나눈다
- figures/NNN-figK.png 그림. 가로 1600px · 400KB 이하로 다시 저장
- ORDER.tsv          붙여 넣는 순서: seq · kind · file · note
- cover.txt          표지 칸
NNN 은 문서 안의 순서(ORDER.tsv 의 seq)라서, 세 폴더의 파일을 이름순으로 섞어도 순서가 맞는다.
"""

from __future__ import annotations

import io
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

REPORT = Path(__file__).resolve().parents[1]
HWP = REPORT / "hwp"
SRC = HWP / "report-hwp.md"
MAX_W, MAX_BYTES = 1600, 400 * 1024


def heading_kind(kind: str) -> str:
    return {"h1": "heading1", "h2": "heading2"}.get(kind, "heading3")


def save_figure(src: Path, dst: Path) -> tuple[int, int, int]:
    im = Image.open(src).convert("RGB")
    if im.width > MAX_W:
        im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
    for attempt in range(6):
        buf = io.BytesIO()
        out = im if attempt == 0 else im.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
        out.save(buf, "PNG", optimize=True)
        if buf.tell() <= MAX_BYTES:
            break
        if attempt >= 1:  # 색을 줄여도 크면 크기를 줄인다
            im = im.resize((round(im.width * 0.88), round(im.height * 0.88)), Image.LANCZOS)
    dst.write_bytes(buf.getvalue())
    return im.width, im.height, buf.tell()


def main() -> None:
    meta, blocks = build.parse(SRC)
    for sub in ("sections", "tables", "figures"):
        shutil.rmtree(HWP / sub, ignore_errors=True)
        (HWP / sub).mkdir(parents=True)
    order: list[tuple[int, str, str, str]] = []
    seq = 0
    text: list[str] = []

    def unit(kind: str, rel: str, note: str) -> None:
        order.append((seq, kind, rel, note))

    def next_name() -> str:
        nonlocal seq
        seq += 1
        return f"{seq:03d}"

    def flush() -> None:
        nonlocal text
        if not text:
            return
        n = next_name()
        rel = f"sections/{n}-text.txt"
        (HWP / rel).write_text("\n".join(text) + "\n", encoding="utf-8")
        unit("text", rel, text[0][:40])
        text = []

    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind in ("h1", "h2", "h3", "h4"):
            flush()
            n = next_name()
            title = build.to_plain(b.text)
            num = re.match(r"^([ⅠⅡⅢⅣ]\.|\d+(?:\.\d+)*)", title)
            slug = f"{b.kind}-" + (num.group(1).rstrip(".").replace(".", "-") if num else "ref")
            slug = slug.replace("Ⅰ", "1").replace("Ⅱ", "2").replace("Ⅲ", "3").replace("Ⅳ", "4")
            rel = f"sections/{n}-{slug}.txt"
            (HWP / rel).write_text(title + "\n", encoding="utf-8")
            unit(heading_kind(b.kind), rel, title)
        elif b.kind == "p":
            text.append(build.to_plain(b.text))
        elif b.kind == "quote":
            text += [build.to_plain(x) for x in b.text.split("\n")]
        elif b.kind in ("ul", "ol"):
            text += [
                ("• " if b.kind == "ul" else f"{k}. ") + build.to_plain(x) for k, x in enumerate(b.items, 1)
            ]
        elif b.kind == "img":
            flush()
            cap = (
                build.to_plain(blocks[i + 1].text)
                if blocks[i + 1].kind == "caption"
                else build.to_plain(b.text)
            )
            k = re.match(r"그림 (\d+)\.", cap).group(1)
            n = next_name()
            rel = f"figures/{n}-fig{k}.png"
            w, h, size = save_figure((SRC.parent / b.src).resolve(), HWP / rel)
            unit("figure", rel, f"{cap} ({w}×{h}px, {size // 1024}KB, 원본 {Path(b.src).name})")
            n = next_name()
            crel = f"sections/{n}-caption-fig{k}.txt"
            (HWP / crel).write_text(cap + "\n", encoding="utf-8")
            unit("caption", crel, cap)
            i += 1  # 캡션 블록은 이미 썼다
        elif b.kind == "caption":  # 표 캡션 — 다음 블록이 표
            flush()
            cap = build.to_plain(b.text)
            k = re.match(r"표 (\d+)\.", cap).group(1)
            n = next_name()
            crel = f"sections/{n}-caption-tab{k}.txt"
            (HWP / crel).write_text(cap + "\n", encoding="utf-8")
            unit("caption", crel, cap)
            t = blocks[i + 1]
            n = next_name()
            trel = f"tables/{n}-tab{k}.tsv"
            rows = ["\t".join(build.to_plain(c) for c in row) for row in t.rows]
            (HWP / trel).write_text("\n".join(rows) + "\n", encoding="utf-8")
            unit("table", trel, f"{cap} ({len(t.rows) - 1}행 × {len(t.rows[0])}열)")
            i += 1
        i += 1
    flush()

    lines = ["seq\tkind\tfile\tnote"] + [f"{s}\t{k}\t{f}\t{note}" for s, k, f, note in order]
    (HWP / "ORDER.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    cover = [
        meta.get("year", ""),
        meta.get("cohort", ""),
        "팀 프로젝트 보고서",
        f"프로젝트명 {meta.get('title', '')}",
        f"팀명 {meta.get('team', '')}",
        f"명단 {meta.get('members', '')}",
        "담당교사 확인",
        meta.get("school", ""),
    ]
    (HWP / "cover.txt").write_text("\n".join(cover) + "\n", encoding="utf-8")

    kinds: dict[str, int] = {}
    for _, k, _, _ in order:
        kinds[k] = kinds.get(k, 0) + 1
    print("units", len(order), kinds)

    if "--pdf" in sys.argv:  # 쪽 수를 가늠하는 미리보기(저장소에는 넣지 않는다)
        out = Path(sys.argv[sys.argv.index("--pdf") + 1])
        build.HERE = HWP
        build.render_pdf(build.build_html(meta, blocks, {}), out)
        pages = build.find_pages(out, blocks)
        build.render_pdf(build.build_html(meta, blocks, pages), out)
        from pypdf import PdfReader

        print("preview pdf", out, len(PdfReader(str(out)).pages), "쪽")


if __name__ == "__main__":
    main()
