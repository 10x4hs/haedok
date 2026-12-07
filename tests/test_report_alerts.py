"""신고 알림 메일 — 신고가 새로 들어오면 ADMIN_EMAILS 에게 종류와 관리자 화면 주소를 보낸다.

- 몰려도 종류마다 10분에 한 통(rate_limits 공유 창)
- 채팅 원문 · 신고 사유 같은 내용은 싣지 않는다
- 메일이 실패해도 신고 요청은 성공한다
"""

import pytest
from sqlalchemy import select

from app.core import ratelimit
from app.core.config import get_settings
from app.models import MailLog
from app.models_board import RecruitReport
from app.models_chat import ChatReport
from app.services import mail
from tests.test_board import board_on, make_post, post_id_of  # noqa: F401  (fixture)
from tests.test_board import csrf as form_csrf
from tests.test_chat import SECRET, post, trio  # noqa: F401  (fixture)

ADMIN = "boss@example.com"


@pytest.fixture
def sent(monkeypatch):
    """mail.deliver 를 가로채 (받는 사람, 제목, 본문, html)을 적는다. 실제 메일은 나가지 않는다."""
    calls: list[tuple[str, str, str, str]] = []

    async def fake(client, to, subject, text, html, *, secret=""):
        calls.append((to, subject, text, html))
        return [mail.Attempt("log", True)]

    monkeypatch.setattr(mail, "deliver", fake)
    monkeypatch.setattr(get_settings(), "admin_emails", f"{ADMIN}, second@example.com")
    return calls


@pytest.fixture
def window(monkeypatch):
    """rate_limits 의 시계를 붙잡는다: window(분)만큼 앞으로."""
    now = {"t": 1_800_000_000.0}
    monkeypatch.setattr(ratelimit, "_now", lambda: now["t"])

    def advance(minutes: float) -> None:
        now["t"] += minutes * 60

    return advance


async def test_chat_report_alert_has_kind_and_link_but_no_message_text(trio, sent, window, session_factory):  # noqa: F811
    h, m, room = trio["h"], trio["m"], trio["room"]
    mid = (await post(h, f"/api/v1/chat/room/{room}/messages", text=SECRET, mode="chat")).json()["id"]
    r = await post(m, f"/api/v1/chat/messages/{mid}/report", reason="사유에 적은 비밀 이야기")
    assert r.status_code == 201
    assert sorted(to for to, *_ in sent) == [ADMIN, "second@example.com"]  # 관리자 모두에게 한 통씩
    for _, subject, text, html in sent:
        assert "채팅" in subject and "/admin/chat-reports" in text and "/admin/chat-reports" in html
        for leaked in (SECRET, "범인", "사유에 적은"):
            assert leaked not in subject + text + html
    async with session_factory() as s:
        kinds = [row.kind for row in await s.scalars(select(MailLog))]
    assert kinds == ["report_alert", "report_alert"]


async def test_burst_sends_one_alert_per_kind_per_ten_minutes(trio, sent, window):  # noqa: F811
    h, m, s, room = trio["h"], trio["m"], trio["s"], trio["room"]
    url = f"/api/v1/chat/room/{room}/messages"
    ids = [(await post(h, url, text=f"말 {i}", mode="chat")).json()["id"] for i in range(3)]
    for mid in ids:
        await post(m, f"/api/v1/chat/messages/{mid}/report")
        await post(s, f"/api/v1/chat/messages/{mid}/report")
    assert len([1 for to, *_ in sent if to == ADMIN]) == 1  # 여섯 번 신고에 한 통

    again = (await post(m, url, text="또 다른 말", mode="chat")).json()["id"]
    window(10)  # 다음 10분 창
    await post(h, f"/api/v1/chat/messages/{again}/report")
    assert len([1 for to, *_ in sent if to == ADMIN]) == 2

    # 같은 메시지를 다시 신고하면(새 신고가 아니면) 알리지 않는다
    window(10)
    await post(h, f"/api/v1/chat/messages/{again}/report")
    assert len([1 for to, *_ in sent if to == ADMIN]) == 2


async def test_mail_failure_never_breaks_the_report(trio, monkeypatch, window, session_factory):  # noqa: F811
    async def broken(*args, **kwargs):
        raise RuntimeError("메일 서버가 죽었어요")

    monkeypatch.setattr(mail, "deliver", broken)
    monkeypatch.setattr(get_settings(), "admin_emails", ADMIN)
    mid = (await post(trio["h"], f"/api/v1/chat/room/{trio['room']}/messages", text="말", mode="chat")).json()["id"]
    r = await post(trio["m"], f"/api/v1/chat/messages/{mid}/report")
    assert r.status_code == 201
    async with session_factory() as s:
        assert len(list(await s.scalars(select(ChatReport)))) == 1


async def test_no_admins_no_mail(trio, monkeypatch, window):  # noqa: F811
    calls = []

    async def fake(*args, **kwargs):
        calls.append(args)
        return [mail.Attempt("log", True)]

    monkeypatch.setattr(mail, "deliver", fake)
    monkeypatch.setattr(get_settings(), "admin_emails", "")
    mid = (await post(trio["h"], f"/api/v1/chat/room/{trio['room']}/messages", text="말", mode="chat")).json()["id"]
    assert (await post(trio["m"], f"/api/v1/chat/messages/{mid}/report")).status_code == 201
    assert calls == []


async def test_recruit_report_alerts_with_board_link(api, sent, window, board_on, session_factory):  # noqa: F811
    from tests.conftest import signup
    from tests.test_api import upstream

    async with api(upstream) as host, api(upstream) as a:
        await signup(host, email="host@example.com", nickname="호스트")
        await signup(a, email="a@example.com")
        pid = await post_id_of(await make_post(host, pitch="모집 글 내용"))
        t = form_csrf((await a.get(f"/together/{pid}")).text)
        r = await a.post(f"/together/{pid}/report", data={"csrf": t, "reason": "spam"})
        assert "msg=" in r.headers["location"]
    to_admin = [x for x in sent if x[0] == ADMIN]
    assert len(to_admin) == 1 and "모집 글" in to_admin[0][1] and "/admin/together" in to_admin[0][2]
    assert "모집 글 내용" not in "".join(to_admin[0])
    async with session_factory() as s:
        assert len(list(await s.scalars(select(RecruitReport)))) == 1


async def test_new_kinds_alert_with_reports_link(api, sent, window, session_factory):
    from tests.conftest import signup
    from tests.test_api import upstream
    from tests.test_safety_reports import _uid, meta_csrf

    async with api(upstream) as a, api(upstream) as b:
        await signup(a, email="a@example.com", nickname="가람")
        await signup(b, email="b@example.com", nickname="나래")
        ib = await _uid(session_factory, "b@example.com")
        token = meta_csrf((await a.get(f"/u/{ib}")).text)
        await a.post(f"/u/{ib}/report", data={"csrf": token, "reason": "abuse"})
    to_admin = [x for x in sent if x[0] == ADMIN]
    assert len(to_admin) == 1 and "사용자" in to_admin[0][1] and "/admin/reports" in to_admin[0][2]
    assert "나래" not in "".join(to_admin[0])  # 누구를 신고했는지도 싣지 않는다


async def test_failed_alert_does_not_silence_the_window(trio, monkeypatch, window):  # noqa: F811
    """첫 알림이 모든 수단에서 실패하면, 같은 10분 안의 다음 신고가 다시 알림을 시도한다."""
    calls = []

    async def flaky(client, to, *args, **kwargs):
        calls.append(to)
        return [mail.Attempt("log", len(calls) > 1)]  # 첫 번째만 실패

    monkeypatch.setattr(mail, "deliver", flaky)
    monkeypatch.setattr(get_settings(), "admin_emails", ADMIN)
    h, m, room = trio["h"], trio["m"], trio["room"]
    url = f"/api/v1/chat/room/{room}/messages"
    ids = [(await post(h, url, text=f"말 {i}", mode="chat")).json()["id"] for i in range(3)]
    for mid in ids:
        await post(m, f"/api/v1/chat/messages/{mid}/report")
    assert calls == [ADMIN, ADMIN]  # 실패 한 번 → 다시 시도해 성공 → 그 뒤로는 조용히
