"""Week order, visitor notes, and the Power BI client."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fit_finder.tour.chrome import BANNER_BG, BANNER_FG, INK, PAGE_BG
from fit_finder.tour.gloss import beside
from fit_finder.tour.notes import (
    CLEANUP_MAX_DELETE,
    DAILY_NOTE_LIMIT,
    OWNER_SEED_IDS,
    Decision,
    MemoryStore,
    Note,
    NeonNotes,
    allow_write,
    cleanup_ids,
    owner_passcode_matches,
    resolve_session,
    run_cleanup,
    save_note,
    visible_notes,
)
from fit_finder.tour.powerbi import FREE_MESSAGE, PowerBiSettings, describe
from fit_finder.tour.weeks import TourState, banner_text, next_week, remember


def _now() -> datetime:
    return datetime(2026, 11, 30, tzinfo=timezone.utc)


def _luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    channels = [int(raw[index : index + 2], 16) / 255 for index in (0, 2, 4)]

    def curve(channel: float) -> float:
        if channel <= 0.04045:
            return channel / 12.92
        return ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = [curve(channel) for channel in channels]
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(left: str, right: str) -> float:
    lighter = max(_luminance(left), _luminance(right))
    darker = min(_luminance(left), _luminance(right))
    return (lighter + 0.05) / (darker + 0.05)


def test_caption_and_banner_colors_clear_aa():
    assert _contrast(INK, PAGE_BG) >= 4.5
    assert _contrast(BANNER_FG, BANNER_BG) >= 4.5


def test_gloss_does_not_replace_the_number():
    number, gloss = beside("0.6925", "Lower is better.")
    assert number == "0.6925"
    assert "0.6925" not in gloss


def test_next_week_drops_the_banner():
    state = remember(TourState(week=1), action="save", text="Saved note abcd.")
    assert banner_text(state) == "Saved note abcd."
    moved = next_week(state)
    assert moved.week == 2
    assert banner_text(moved) == ""


def test_owner_passcode_compares_a_hash_and_rejects_a_blank():
    assert owner_passcode_matches("correct horse", "correct horse")
    assert not owner_passcode_matches("nope", "correct horse")
    assert not owner_passcode_matches("correct horse", "")


def test_a_visitor_cannot_claim_an_owner_session_id():
    store = MemoryStore()
    refused = save_note(
        store,
        session_id="owner-visitor",
        week=1,
        body="visitor-row",
        owner=False,
        session_writes=0,
        now=_now(),
    )
    assert refused.ok is False
    assert store.notes == {}
    listed = visible_notes(store.all_notes(), "owner-real", owner=True)
    assert listed == []


def test_owner_session_does_not_reuse_a_visitor_note():
    visitor = Note("v1", "abc123", 1, "visitor", _now())
    seed = Note("seed-fit-rate", "owner-seed", 1, "seed", _now(), owner_seed=True)
    visible = visible_notes([visitor, seed], "owner-abc", owner=True)
    assert visitor not in visible
    assert seed in visible
    assert visible_notes([visitor, seed], "abc123", owner=False) == [visitor]


def test_daily_cap_pauses_saves_and_resolve_still_closes():
    store = MemoryStore()
    now = _now()
    day = now.date().isoformat()
    for _ in range(DAILY_NOTE_LIMIT):
        store.add_daily(day)
    paused = save_note(
        store,
        session_id="abc123",
        week=1,
        body="week 1",
        owner=False,
        session_writes=0,
        now=now,
    )
    assert paused.ok is False
    assert "paused" in paused.message
    store.insert(Note("n1", "abc123", 1, "week 1", now))
    closed = resolve_session(store, session_id="abc123", owner=False, session_writes=1, now=now)
    assert closed.ok is True
    assert "Closed 1" in closed.message
    assert store.notes["n1"].closed_at == now


def test_cleanup_skips_owner_seeds_and_aborts_past_the_bound():
    now = _now()
    old = now - timedelta(days=8)
    store = MemoryStore()
    store.insert(Note("seed-fit-rate", "owner-seed", 1, "seed", old, owner_seed=True))
    store.insert(Note("v-old", "visitor", 1, "old", old))
    store.insert(Note("v-new", "visitor", 2, "new", now))
    result = run_cleanup(store, now=now)
    assert result["ok"] is True
    assert result["deleted"] == ["v-old"]
    assert "seed-fit-rate" in store.notes
    assert "v-new" in store.notes
    many = [Note(f"n{index}", "visitor", 1, "x", old) for index in range(CLEANUP_MAX_DELETE + 1)]
    plan = cleanup_ids(many, now=now, max_delete=CLEANUP_MAX_DELETE)
    assert isinstance(plan, Decision)
    assert plan.ok is False
    assert "seed-fit-rate" in OWNER_SEED_IDS


def test_resolve_does_not_close_an_owner_seed():
    store = MemoryStore()
    now = _now()
    store.insert(Note("seed-close", "owner-seed", 4, "seed", now, owner_seed=True))
    store.insert(Note("mine", "abc123", 4, "mine", now))
    resolve_session(store, session_id="abc123", owner=False, session_writes=0, now=now)
    assert store.notes["seed-close"].closed_at is None
    assert store.notes["mine"].closed_at == now


def test_power_bi_without_secrets_does_not_call_the_network():
    called = {"n": 0}

    def transport(**_kwargs):
        called["n"] += 1
        raise AssertionError("network")

    result = describe(PowerBiSettings(), transport)
    assert called["n"] == 0
    assert result["configured"] is False
    assert result["message"] == FREE_MESSAGE
    assert "https://neelsrejan.github.io/fit-finder/extracts/" in result["message"]


def test_power_bi_reports_a_real_link_and_hides_the_secret():
    seen = []

    class Transport:
        def request(self, method, url, **kwargs):
            seen.append((method, url))
            if "oauth2" in url:
                assert kwargs["data"]["client_secret"] == "not-for-the-page"
                return _Response({"access_token": "token-value"})
            return _Response({"value": [{"id": "r1", "name": "Fit", "webUrl": "https://app.powerbi.com/groups/g/reports/r1"}]})

    result = describe(
        PowerBiSettings(tenant_id="tenant", client_id="client", client_secret="not-for-the-page", workspace_id="group"),
        Transport(),
    )
    assert result["ok"] is True
    assert result["reports"][0]["url"].startswith("https://app.powerbi.com/")
    assert "not-for-the-page" not in str(result)
    assert seen[0][0] == "POST"


class _Response:
    status_code = 200

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


def test_neon_insert_uses_the_note_table_and_not_reviews():
    conn = _Conn()

    def connect():
        return conn

    store = NeonNotes(connect)
    now = _now()
    store.insert(Note("n1", "abc", 1, "week", now))
    sql = " ".join(call[0] for call in conn.cur.calls)
    assert "tour_notes" in sql
    assert "INSERT INTO reviews" not in sql
    assert "DELETE FROM reviews" not in sql


class _Conn:
    def __init__(self):
        self.cur = _Cursor()

    def cursor(self):
        return self.cur

    def commit(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _Cursor:
    def __init__(self):
        self.calls = []
        self.rowcount = 1

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchall(self):
        return []

    def fetchone(self):
        return None


def test_save_is_refused_when_the_session_cap_is_spent():
    decision = allow_write(owner=False, session_writes=8, daily_writes=0, close=False)
    assert decision.ok is False
    closing = allow_write(owner=False, session_writes=8, daily_writes=10**6, close=True)
    assert closing.ok is True
