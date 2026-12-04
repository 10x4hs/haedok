"""보고서 차트(PNG)를 만든다 — 인쇄용 정적 그림이라 밝은 배경 한 벌만 쓴다.

    uv run --no-project --with matplotlib python docs/report/tools/make_charts.py

데이터 출처(2026-12-04에 직접 셈)
- 주별 커밋: git log origin/main origin/10x4hs/hardening origin/10x4hs/rag-hybrid origin/10x4hs/ask-stream
  --no-merges (작성일 기준, 월요일 시작 주). 합계 180개.
- 테스트 수: 병합된 PR 본문의 "N passed"(같은 날이면 그날 마지막 값), 검토 중인 #66 · #67 · #68 은 따로 표시.
- 수익 · 비용 시나리오: 모두 가정이다. 값과 근거는 report.md 1.4.4 표에 있다.
색: 데이터 시각화 기본 팔레트 1번(파랑 #257de0) · 2번(주황 #f47230), 글자는 #191919 / #666666.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "img"
FONT = "/System/Library/Fonts/AppleSDGothicNeo.ttc"

BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
DPI = 220


def setup() -> None:
    font_manager.fontManager.addfont(FONT)
    name = font_manager.FontProperties(fname=FONT).get_name()
    plt.rcParams.update(
        {
            "font.family": name,
            "font.size": 9.5,
            "axes.edgecolor": AXIS,
            "axes.labelcolor": INK2,
            "xtick.color": INK2,
            "ytick.color": INK2,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "axes.axisbelow": True,
            "savefig.facecolor": "white",
        }
    )


def rounded_bar(ax, x: float, h: float, w: float, color: str) -> None:
    """위쪽만 둥근 막대(바닥은 기준선에 붙는다)."""
    if h <= 0:
        return
    r = min(w * 0.18, h * 0.5)
    ax.add_patch(
        FancyBboxPatch((x - w / 2, 0), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=color, ec="none")
    )
    ax.add_patch(
        plt.Rectangle((x - w / 2, 0), w, min(h, r * 1.5), fc=color, ec="none")
    )  # 바닥 모서리는 각지게


def commits_weekly() -> None:
    weeks = [dt.date(2026, 9, 7) + dt.timedelta(weeks=i) for i in range(13)]
    commits = {dt.date(2026, 9, 7): 12, dt.date(2026, 10, 26): 33, dt.date(2026, 11, 2): 20,
               dt.date(2026, 11, 9): 20, dt.date(2026, 11, 16): 88, dt.date(2026, 11, 23): 2,
               dt.date(2026, 11, 30): 5}  # fmt: skip
    notes = {dt.date(2026, 9, 7): "PRD · Phase 0–1", dt.date(2026, 10, 26): "MVP 완료 기준 통과",
             dt.date(2026, 11, 16): "v3 기능 · AI", dt.date(2026, 11, 30): "PR #66–#70 검토 중"}  # fmt: skip
    fig, ax = plt.subplots(figsize=(7.4, 3.0), dpi=DPI)
    xs = range(len(weeks))
    ys = [commits.get(w, 0) for w in weeks]
    ax.set_xlim(-0.6, len(weeks) - 0.4)
    ax.set_ylim(0, 105)
    for x, y in zip(xs, ys, strict=True):
        rounded_bar(ax, x, y, 0.5, BLUE)
        if y:
            ax.text(x, y + 2, f"{y}", ha="center", va="bottom", color=INK, fontsize=8.5)
    for w, note in notes.items():
        i = weeks.index(w)
        ha = "left" if i == 0 else ("right" if i == len(weeks) - 1 else "center")
        ax.text(i + (-0.3 if ha == "left" else 0.3 if ha == "right" else 0), ys[i] + 11, note, ha=ha,
                va="bottom", color=INK2, fontsize=8)  # fmt: skip
    ax.set_xticks(list(xs), [f"{w.month}/{w.day}" for w in weeks])
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.tick_params(length=0)
    ax.spines["bottom"].set_color(AXIS)
    ax.set_xlabel("주(월요일 시작, 2026년)", fontsize=8.5)
    ax.set_title("주별 커밋 수 (병합 커밋 제외, 합계 180개)", loc="left", color=INK, fontsize=10.5, pad=10)
    fig.tight_layout()
    fig.savefig(OUT / "chart-commits-weekly.png")
    plt.close(fig)


def tests_over_time() -> None:
    merged = [
        ("2026-09-11", 31), ("2026-10-29", 90), ("2026-10-31", 93), ("2026-11-06", 133),
        ("2026-11-13", 181), ("2026-11-16", 283), ("2026-11-17", 322), ("2026-11-18", 547),
        ("2026-11-19", 663), ("2026-11-23", 670), ("2026-11-27", 678), ("2026-11-30", 695),
    ]  # fmt: skip
    d = [dt.date.fromisoformat(a) for a, _ in merged]
    v = [b for _, b in merged]
    fig, ax = plt.subplots(figsize=(7.4, 3.0), dpi=DPI)
    ax.plot(d, v, color=BLUE, lw=2, solid_joinstyle="round", solid_capstyle="round", zorder=3)
    ax.scatter(d, v, s=26, color=BLUE, edgecolor="white", linewidth=1.5, zorder=4)
    # 검토 중 PR(#66 → #67 · #68 은 #66 위에 쌓임): 점선과 속 빈 점
    last = dt.date(2026, 12, 4)
    ax.plot([d[-1], last], [v[-1], 701], color=BLUE, lw=1.4, ls=(0, (3, 2)), zorder=2)
    for n, label, ly in [(701, "#66 · 701", 600), (713, "#67 · 713", 680), (720, "#68 · 720", 760)]:
        ax.scatter([last], [n], s=26, facecolor="white", edgecolor=BLUE, linewidth=1.5, zorder=4)
        ax.annotate(label, xy=(last, n), xytext=(last + dt.timedelta(days=3), ly), va="center", color=INK,
                    fontsize=8, arrowprops={"arrowstyle": "-", "color": AXIS, "lw": 0.8})  # fmt: skip
    ax.annotate("되돌리기(#45)로\n하루 동안 283 → 244", xy=(dt.date(2026, 11, 16), 283),
                xytext=(dt.date(2026, 10, 24), 400), color=INK2, fontsize=8,
                arrowprops={"arrowstyle": "-", "color": AXIS, "lw": 1})  # fmt: skip
    ax.annotate("MVP 기준 통과", xy=(dt.date(2026, 10, 29), 90), xytext=(dt.date(2026, 10, 8), 210),
                color=INK2, fontsize=8, arrowprops={"arrowstyle": "-", "color": AXIS, "lw": 1})  # fmt: skip
    ax.text(dt.date(2026, 12, 7), 830, "검토 중(속 빈 점)", ha="left", color=INK2, fontsize=8)
    ax.set_ylim(0, 880)
    ax.set_xlim(dt.date(2026, 9, 5), dt.date(2026, 12, 22))
    ax.set_yticks([0, 200, 400, 600, 800])
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%-m/%-d"))
    ax.tick_params(length=0)
    ax.spines["bottom"].set_color(AXIS)
    ax.set_title(
        "자동 테스트 수 (병합된 PR의 테스트 계획 기준)", loc="left", color=INK, fontsize=10.5, pad=10
    )
    fig.tight_layout()
    fig.savefig(OUT / "chart-tests.png")
    plt.close(fig)


# --- 수익 · 비용 시나리오(모두 가정) -------------------------------------------------------------
KRW = 1400  # 1달러 = 1,400원 (가정)
FIXED = (20 + 15) * KRW  # Vercel Pro 20달러 + Neon Launch 일반 사용 15달러 (요금 페이지 표기)
AI_PER_Q = (3500 * 0.15 + 400 * 0.60) / 1e6 * KRW  # gpt-4o-mini, 입력 3,500 · 출력 400 토큰(상한)
EMBED_PER_MAU = 60000 * 0.02 / 1e6 * KRW  # text-embedding-3-small, 책 한 권 첫 질문 6만 토큰
INFRA_PER_MAU = 20  # 사용량 비례 인프라 비용(가정)

SCENARIOS = {
    # 이름: (구매 전환율 p, 평균 결제액 B, 수수료율 r, 월 광고 노출 i, CPM, 월 질문 수 q)
    "보수": (0.01, 15000, 0.03, 10, 1000, 10),
    "기준": (0.02, 15000, 0.03, 20, 2000, 10),
    "낙관": (0.04, 15000, 0.03, 30, 3000, 10),
}


def per_mau(s: tuple) -> tuple[float, float]:
    p, b, r, i, cpm, q = s
    revenue = p * b * r + i * cpm / 1000
    cost = q * AI_PER_Q + EMBED_PER_MAU + INFRA_PER_MAU
    return revenue, cost


def scenario_chart() -> None:
    rev, var = per_mau(SCENARIOS["기준"])
    ns = [500, 1000, 2000, 5000, 10000, 20000, 50000]
    revenue = [n * rev for n in ns]
    cost = [FIXED + n * var for n in ns]
    fig, ax = plt.subplots(figsize=(7.4, 3.1), dpi=DPI)
    ax.plot(ns, [x / 10000 for x in revenue], color=BLUE, lw=2, marker="o", ms=4.5, mec="white", mew=1.2)
    ax.plot(ns, [x / 10000 for x in cost], color=ORANGE, lw=2, marker="o", ms=4.5, mec="white", mew=1.2)
    ax.set_xscale("log")
    ax.set_xticks(ns, [f"{n:,}" for n in ns])
    ax.minorticks_off()
    ax.tick_params(length=0)
    ax.spines["bottom"].set_color(AXIS)
    ax.set_ylabel("만 원 / 월")
    ax.set_xlabel("월 활성 사용자 N (로그 눈금)")
    be = FIXED / (rev - var)
    ax.axvline(be, color=AXIS, lw=1)
    ax.text(be * 1.06, max(revenue) / 10000 * 0.62, f"손익분기 N ≈ {be:,.0f}", color=INK2, fontsize=8)
    ax.text(ns[-1] * 1.05, revenue[-1] / 10000, f"수익 {revenue[-1] / 10000:,.0f}", va="center", color=INK,
            fontsize=8)  # fmt: skip
    ax.text(ns[-1] * 1.05, cost[-1] / 10000, f"비용 {cost[-1] / 10000:,.0f}", va="center", color=INK,
            fontsize=8)  # fmt: skip
    ax.set_xlim(400, 90000)
    ax.legend(["월 수익(가정)", "월 비용(가정)"], loc="upper left", frameon=False, fontsize=8.5)
    ax.set_title("기준 시나리오의 월 수익과 월 비용 — 모든 값은 가정", loc="left", color=INK, fontsize=10.5,
                 pad=10)  # fmt: skip
    fig.tight_layout()
    fig.savefig(OUT / "chart-scenario.png")
    plt.close(fig)
    for name, s in SCENARIOS.items():
        r, c = per_mau(s)
        b = FIXED / (r - c) if r > c else float("inf")
        print(f"{name}: 사용자당 수익 {r:.1f}원 · 변동비 {c:.1f}원 · 손익분기 N {b:,.0f}")
    print(f"고정비 {FIXED:,}원 · 질문당 AI {AI_PER_Q:.2f}원 · 임베딩 {EMBED_PER_MAU:.2f}원")


if __name__ == "__main__":
    setup()
    commits_weekly()
    tests_over_time()
    scenario_chart()
