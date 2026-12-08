"""Week order, visitor notes, and the Power BI client."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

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
from fit_finder.tour.weeks import TourState, banner_text, go_week, next_week, remember, show_week


ROOT = Path(__file__).resolve().parents[1]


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


def test_visitor_copy_has_no_raw_fields_and_the_banner_matches_the_connection():
    from fit_finder.tour.plain import request_rows, review_banner, simulated_rows, size_story

    rows = request_rows(
        {
            "category": "dress",
            "size_index": 8,
            "source": "demo-store",
            "item_id": "demo-dress-1",
            "height_in": 65,
            "weight_lbs": 140,
        }
    )
    blob = str(rows)
    assert "_" not in blob
    assert "demo-store" not in blob
    assert "Size considered" in blob
    banner = review_banner(rows=275334, notes_connected=False, synthetic=False)
    assert banner == ""
    assert "275,334 public reviews" not in banner
    assert "live server" not in banner
    assert "saved copy" not in banner
    saved = review_banner(rows=275334, notes_connected=False, synthetic=False, saved=True)
    assert saved == ""
    assert "saved copy" not in saved
    practice = review_banner(rows=12, notes_connected=False, synthetic=True)
    assert "practice set" in practice.lower()
    assert "Saving" not in practice
    story = size_story(
        {
            "ordered_size": 8,
            "recommended_size": 6,
            "fit_class": "fit",
            "confidence": 0.78,
            "history": "category_fallback",
        },
        [],
    )
    assert "not in the public catalog" in story
    assert "Change size 8 to 6." not in story
    assert "Keep size 8." in story
    assert "not a count of reviews of this dress" in story
    from fit_finder.tour.plain import model_note, size_advice_text, displayed_size, trust_sentence

    held_out = {
        "directional_accuracy": 0.1212128966223132,
        "most_common_size_directional_accuracy": 0.24736438075742068,
    }
    shopper = {
        "ordered_size": 8,
        "recommended_size": 6,
        "fit_class": "fit",
        "confidence": 0.78,
        "probabilities": {"small": 0.1, "fit": 0.78, "large": 0.12},
        "history": "category_fallback",
    }
    trust = trust_sentence(shopper, held_out)
    assert "Change size 8 to 6" not in trust
    assert "Keep size 8." in trust
    assert "12.1%" in trust
    assert "24.7%" in trust
    assert "78%" in trust
    supported = size_advice_text(
        displayed_size(
            shopper,
            {"directional_accuracy": 0.4, "most_common_size_directional_accuracy": 0.2},
        )
    )
    assert "Change size 8 to 6." in supported
    note = model_note(0.6925222249456201)
    assert "0.69" not in note
    assert "logistic" not in note.lower()
    assert "calibrat" not in note.lower()
    assert "log loss" not in note.lower()
    from fit_finder.tour.plain import training_line

    assert training_line(275334) == "Checked on 275,334 public reviews."
    item_story = size_story(
        {
            "ordered_size": 8,
            "recommended_size": 8,
            "fit_class": "fit",
            "confidence": 0.7,
            "history": "item",
        },
        [{"n_reviews": 6}, {"n_reviews": 12}],
    )
    assert "18" not in item_story
    table = str(
        simulated_rows(
            {
                "experiment": {
                    "return_rate_no_recs": 0.3,
                    "return_rate_recs": 0.2,
                    "illustrative_dollars": 4640,
                },
                "hm": {"content": {"hit_rate": 0.5}, "collaborative_filtering": {"hit_rate": 0.1}},
            }
        )
    )
    assert "fact_model_score" not in table
    assert "Shopper facts" not in table
    assert "Model scores" not in table
    assert "_" not in table
    assert "$4,640" in table
    page = (ROOT / "analytics" / "powerbi" / "public.html").read_text()
    assert "analytics/" not in page
    from fit_finder.tour.plain import POWER_BI_PARAGRAPH, dollar_line

    assert "Power BI" not in POWER_BI_PARAGRAPH
    assert "repository" not in POWER_BI_PARAGRAPH.lower()
    assert "hiring" not in POWER_BI_PARAGRAPH.lower()
    assert dollar_line(4640) == "The made-up shoppers illustrate $4,640. That is not money from a store."


def test_caption_and_banner_colors_clear_aa():
    assert _contrast(INK, PAGE_BG) >= 4.5
    assert _contrast(BANNER_FG, BANNER_BG) >= 4.5


def test_gloss_does_not_replace_the_number():
    number, gloss = beside("0.6925", "Lower is better.")
    assert number == "0.6925"
    assert "0.6925" not in gloss


def test_back_keeps_show_me_and_next_starts_fresh():
    shown = show_week(TourState(week=3))
    back = go_week(shown, 2, keep_shown=True)
    assert back.week == 2
    assert back.shown is True
    arrived = next_week(show_week(TourState(week=2)))
    assert arrived.week == 3
    assert arrived.shown is False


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
    def __init__(self, body, status: int = 200):
        self._body = body
        self.status_code = status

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
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1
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


def test_delete_ids_leaves_a_seed_and_an_owner_row_in_the_list():
    """A caller can pass protected ids. Those rows must remain."""
    now = _now()
    store = MemoryStore()
    store.insert(Note("seed-fit-rate", "visitor-looking", 1, "seed", now, owner_seed=False))
    store.insert(Note("keep-owner", "owner-real", 1, "owner", now, owner_seed=False))
    store.insert(Note("v1", "visitor", 1, "go", now, owner_seed=False))
    removed = store.delete_ids(["seed-fit-rate", "keep-owner", "v1"])
    assert removed == 1
    assert "seed-fit-rate" in store.notes
    assert "keep-owner" in store.notes
    assert "v1" not in store.notes

    conn = _Conn()

    def connect():
        return conn

    neon = NeonNotes(connect)
    neon.delete_ids(["seed-fit-rate", "v1"])
    neon.stale_visitor(now)
    sql = " ".join(call[0] for call in conn.cur.calls)
    assert "owner-" in sql
    assert "seed-fit-rate" in sql or "ANY" in sql
    assert "DELETE FROM reviews" not in sql


def _power_settings(secret: str) -> PowerBiSettings:
    return PowerBiSettings(
        tenant_id="tenant",
        client_id="client",
        client_secret=secret,
        workspace_id="group",
    )


def test_power_bi_401_hides_the_secret():
    secret = "not-for-the-page"

    class Denied:
        def request(self, method, url, **kwargs):
            return _Response({"error": "invalid_client", "client_secret": secret}, status=401)

    denied = describe(_power_settings(secret), Denied())
    assert denied["ok"] is False
    assert "401" in denied["message"]
    assert secret not in str(denied)


def test_power_bi_timeout_hides_the_secret_and_the_host():
    secret = "not-for-the-page"

    class Slow:
        def request(self, method, url, **kwargs):
            raise TimeoutError("timed out talking to login.microsoftonline.com")

    timed = describe(_power_settings(secret), Slow())
    assert timed["ok"] is False
    assert "did not answer" in timed["message"]
    assert secret not in str(timed)
    assert "microsoftonline" not in str(timed)


def test_partial_power_bi_secrets_name_the_gap():
    partial = describe(PowerBiSettings(tenant_id="tenant"))
    assert "POWER_BI_CLIENT_ID" in partial["message"]
    assert "POWER_BI_CLIENT_SECRET" in partial["message"]
    assert "POWER_BI_WORKSPACE_ID" in partial["message"]


def test_power_bi_links_stay_on_https():
    linked = describe(PowerBiSettings(publish_url="http://example.test/report"))
    assert all(item["url"].startswith("https://") for item in linked["links"])
    assert "http://example.test" not in str(linked)


def test_passcode_attempts_stop_and_resolve_is_not_a_save():
    from fit_finder.tour.notes import passcode_decision

    ok, attempts, _message = passcode_decision("nope", "secret-value", 0)
    assert ok is False
    assert attempts == 1
    blocked, stayed, message = passcode_decision("secret-value", "secret-value", 5)
    assert blocked is False
    assert stayed == 5
    assert "Too many" in message
    resolve = (ROOT / "app" / "streamlit_app.py").read_text().split("def _resolve", 1)[1].split("def _week_page", 1)[0]
    assert "tour_writes) + 1" not in resolve
    page = (ROOT / "app" / "streamlit_app.py").read_text()
    assert "HttpxTransport" in page


def test_daily_increment_is_one_transaction_and_connect_has_a_timeout():
    conn = _Conn()

    def connect():
        return conn

    store = NeonNotes(connect)
    now = _now()
    save_note(store, session_id="abc", week=1, body="week", owner=False, session_writes=0, now=now)
    assert conn.commits == 1
    sql = " ".join(call[0] for call in conn.cur.calls)
    assert "tour_notes" in sql
    assert "tour_ledger" in sql

    import sys
    import types

    seen = {}
    module = types.ModuleType("psycopg")

    def connect_psycopg(url, connect_timeout=None):
        seen["timeout"] = connect_timeout
        return object()

    module.connect = connect_psycopg
    sys.modules["psycopg"] = module
    from fit_finder.tour.notes import connect_neon

    connect_neon("postgresql://db.example/fit")
    assert seen["timeout"] == 5


def test_save_is_refused_when_the_session_cap_is_spent():
    decision = allow_write(owner=False, session_writes=8, daily_writes=0, close=False)
    assert decision.ok is False
    closing = allow_write(owner=False, session_writes=8, daily_writes=10**6, close=True)
    assert closing.ok is True


def test_the_agent_keeps_the_key_out_and_rejects_invented_numbers(monkeypatch):
    import json

    import httpx

    from fit_finder.tour.agent import GROQ_CHAT_URL, advise, hosted_model_on, numbers_match, week_facts

    facts = {
        "week": 2,
        "known": True,
        "ordered_size": 8,
        "neighbor_size": 6,
        "suggested_size": 6,
        "fit_percent": 78,
        "search_right_percent": 40.0,
        "usual_right_percent": 20.0,
        "change_supported": True,
        "show_change": True,
        "confidence": 0.78,
        "reviews": 275334,
    }
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    quiet = advise(facts)
    assert quiet.fallback is True
    assert "not connected" in quiet.note
    assert "saved wording" not in quiet.note
    assert "Change size 8 to 6." in quiet.text
    assert "sk-test-key" not in quiet.text

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    assert hosted_model_on() is True

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.groq.com"
        assert "api.openai.com" not in str(request.url)
        assert request.headers["authorization"] == "Bearer sk-test-key"
        body = request.read()
        assert b"sk-test-key" not in body.split(b'"messages"')[-1]
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Change size 8 to 6. Confidence 78%."}}]},
        )

    live = advise(facts, transport=httpx.MockTransport(handler))
    assert live.fallback is False
    assert "sk-test-key" not in live.text
    assert GROQ_CHAT_URL.startswith("https://api.groq.com/")

    def invented(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Change size 8 to 2."}}]},
        )

    rejected = advise(facts, transport=httpx.MockTransport(invented))
    assert rejected.fallback is True
    assert "Change size 8 to 6." in rejected.text
    assert "2." not in rejected.text
    assert numbers_match("Change size 8 to 6.", facts)
    assert not numbers_match("Change size 8 to 2.", facts)
    assert not numbers_match("The miss is 9.9.", facts)

    def blank(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]})

    empty = advise(facts, transport=httpx.MockTransport(blank))
    assert empty.fallback is True
    assert "did not return" in empty.note
    assert "not connected" not in empty.note
    assert empty.text == quiet.text

    week1 = week_facts(
        1,
        {
            "profile": {
                "rows": 120,
                "users": 30,
                "items": 24,
                "fit": {"fit": 80, "small": 25, "large": 15},
            },
            "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
            "prediction": {"ordered_size": 8, "recommended_size": 6, "confidence": 0.78},
            "metrics": {"chosen_model": "logistic", "test": {"logistic": {"log_loss": 0.69}}},
            "experiment": {"illustrative_dollars": 4640},
        },
    )
    assert week1["reviews"] == 120
    assert week1["charts"][0]["counts"] == [80, 25, 15]
    assert "suggested_size" not in week1
    assert "illustration_dollars" not in week1
    encoded = json.dumps(week1)
    assert "4640" not in encoded
    assert "0.69" not in encoded
    assert not numbers_match("There is a 66% chance of a good fit.", week1)
    calls = {"n": 0}

    def counting(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "no"}}]})

    from fit_finder.tour.agent import LONG_QUESTION_NOTE

    long = advise(week1, "x" * 501, transport=httpx.MockTransport(counting))
    assert calls["n"] == 0
    assert long.fallback is True
    assert long.note == LONG_QUESTION_NOTE
    assert "4,640" not in long.text
    assert "66" not in long.text


def test_a_chart_question_uses_the_bars_and_rejects_an_invented_chance(monkeypatch):
    import json

    import httpx

    from fit_finder.tour.agent import advise, week_facts

    walk = {
        "profile": {
            "rows": 120,
            "users": 30,
            "items": 24,
            "fit": {"fit": 80, "small": 25, "large": 15},
        },
        "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
        "prediction": {"ordered_size": 8, "recommended_size": 6, "confidence": 0.66},
        "experiment": {"illustrative_dollars": 4640},
    }
    facts = week_facts(1, walk, revealed=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    quiet = advise(facts, "What does the fit chart show?", revealed=False)
    assert quiet.fallback is True
    assert "fit 80" in quiet.text
    assert "small 25" in quiet.text
    assert "large 15" in quiet.text
    assert "66" not in quiet.text
    assert "saved wording" not in quiet.note
    hidden = advise(facts, "What size should she change to?", revealed=False)
    assert "behind Show me" in hidden.text
    assert "to 6" not in hidden.text
    assert "4,640" not in hidden.text

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    seen = {}

    def chart_answer(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.read().decode())
        user = payload["messages"][1]["content"]
        seen["user"] = user
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "The fit bar is 80 reviews. Small is 25 and large is 15. The review total is 120."
                        }
                    }
                ]
            },
        )

    live = advise(facts, "What does the fit chart show?", transport=httpx.MockTransport(chart_answer), revealed=False)
    assert live.fallback is False
    assert "80" in live.text
    assert "66" not in live.text
    assert "80" in seen["user"]
    assert "Reviews by the word the shopper used" in seen["user"]
    assert "4640" not in seen["user"]
    assert "recommended_size" not in seen["user"]

    def invented_chance(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                "The dataset shows that about 2/3 are a fit, "
                                "so there's probably a 66% chance of a good fit from the model."
                            )
                        }
                    }
                ]
            },
        )

    rejected = advise(
        facts,
        "What does the fit chart show?",
        transport=httpx.MockTransport(invented_chance),
        revealed=False,
    )
    assert rejected.fallback is True
    assert "66" not in rejected.text
    assert "2/3" not in rejected.text
    assert "fit 80" in rejected.text
    assert "not connected" not in rejected.note

    def size_as_percent(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "The page shows size 8, so there is an 8% chance of a good fit."}}
                ]
            },
        )

    disguised = advise(
        facts,
        "Will it fit?",
        transport=httpx.MockTransport(size_as_percent),
        revealed=False,
    )
    assert "8%" not in disguised.text
    assert "chance" not in disguised.text.lower()
    assert "fit 80" in disguised.text

    monkeypatch.setenv("LLM_BACKEND", "deterministic")
    calls = {"n": 0}

    def counting(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "no"}}]})

    forced = advise(facts, "What does the fit chart show?", transport=httpx.MockTransport(counting), revealed=False)
    assert calls["n"] == 0
    assert forced.fallback is True
    assert "fit 80" in forced.text


def _groq_reply(content: str):
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.MockTransport(handler)


def test_worded_shares_and_invented_dollars_are_not_shown_as_live_answers(monkeypatch):
    from fit_finder.tour.agent import advise, week_facts

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    facts = week_facts(
        1,
        {
            "profile": {
                "rows": 120,
                "users": 30,
                "items": 24,
                "fit": {"fit": 80, "small": 25, "large": 15},
            },
            "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
            "prediction": {"recommended_size": 6},
            "experiment": {"illustrative_dollars": 4640},
        },
        revealed=False,
    )
    share = advise(
        facts,
        "What does the fit chart show?",
        transport=_groq_reply("About two out of three reviews are a fit."),
        revealed=False,
    )
    assert share.fallback is True
    assert "two out of three" not in share.text
    assert "fit 80" in share.text

    illustrated = advise(
        facts,
        "How much would I save?",
        transport=_groq_reply("The illustration is four thousand six hundred forty dollars."),
        revealed=False,
    )
    assert illustrated.fallback is True
    assert "four thousand" not in illustrated.text

    saved = advise(
        facts,
        "How much would I save?",
        transport=_groq_reply("You would save $128."),
        revealed=False,
    )
    assert saved.fallback is True
    assert "save" not in saved.text.lower()

    price = advise(
        facts,
        "What is the price on the page?",
        transport=_groq_reply("The dress on the page costs $128."),
        revealed=False,
    )
    assert price.fallback is False
    assert "128" in price.text


def test_a_failed_groq_call_names_the_status_and_a_retired_model_is_replaced(monkeypatch):
    import httpx

    from fit_finder.tour.agent import DEFAULT_GROQ_MODEL, advise

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    facts = {"week": 1, "reviews": 120, "charts": [{"title": "Reviews by the word the shopper used", "categories": ["fit", "small", "large"], "counts": [80, 25, 15]}]}

    def missing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model_not_found"}})

    failed = advise(facts, "What does the fit chart show?", transport=httpx.MockTransport(missing))
    assert failed.fallback is True
    assert "HTTPStatusError 404" in failed.note
    assert "sk-test-key" not in failed.note
    assert "did not return" in failed.note

    monkeypatch.setenv("GROQ_MODEL", "llama-3.1-8b-instant")
    seen = {}

    def capture(request: httpx.Request) -> httpx.Response:
        import json

        seen["model"] = json.loads(request.read().decode())["model"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "The fit bar is 80 reviews."}}]})

    live = advise(facts, "What does the fit chart show?", transport=httpx.MockTransport(capture))
    assert seen["model"] == DEFAULT_GROQ_MODEL == "qwen/qwen3.8-27b"
    assert live.fallback is False
    assert "80" in live.text


def test_rounded_bar_shares_are_allowed_and_a_cut_sentence_is_dropped(monkeypatch):
    from fit_finder.tour.agent import advise, numbers_match, week_facts

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    facts = week_facts(
        1,
        {
            "profile": {
                "rows": 275334,
                "users": 153529,
                "items": 7228,
                "fit": {"fit": 198815, "small": 38753, "large": 37766},
            },
            "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
            "prediction": {"recommended_size": 6, "confidence": 0.66},
            "metrics": {"chosen_model": "logistic", "test": {"logistic": {"log_loss": 0.69}}},
            "experiment": {"illustrative_dollars": 4640},
        },
        revealed=False,
    )
    shares = {row["word"]: row["percent"] for row in facts["charts"][0]["shares"]}
    assert shares == {"fit": 72, "small": 14, "large": 14}
    assert "4640" not in __import__("json").dumps(facts)
    assert "recommended_size" not in facts
    reading = "Fit is 72% of the 275,334 reviews. Small and large are about 14% each."
    assert numbers_match(reading, facts)
    assert not numbers_match("There is a 66% chance of a good fit.", facts)

    answer = advise(
        facts,
        "What does the review chart show, and is it a good sign?",
        transport=_groq_reply(
            "Fit is 72% of the 275,334 reviews, so most reviews used that word. "
            "Small and large are about 14% each. "
            "The chart cannot show whether this dress will fit her."
        ),
        revealed=False,
    )
    assert answer.fallback is False
    assert "72%" in answer.text
    assert answer.note == ""

    counted = advise(
        facts,
        "about how many of the reviews mention fit?",
        transport=_groq_reply("About 198,815 of the 275,334 reviews, 72%, used the word fit."),
        revealed=False,
    )
    assert counted.fallback is False
    assert "198,815" in counted.text
    assert "72%" in counted.text
    assert counted.note == ""

    savings = advise(
        facts,
        "How much would I save?",
        transport=_groq_reply(
            "The chart does not show savings. The dress on the page costs $128."
        ),
        revealed=False,
    )
    assert savings.fallback is False
    assert "128" in savings.text
    assert "4,640" not in savings.text

    cut = advise(
        facts,
        "What does the review chart show, and is it a good sign?",
        transport=_groq_reply(
            'The chart shows 198,815 reviews for the word "fit," 38,753 for "small," and 37,766 for "large. '
            "About 66% would be a good sign."
        ),
        revealed=False,
    )
    assert cut.fallback is True
    assert '"large.' not in cut.text
    assert cut.text.count('"') % 2 == 0
    assert "66%" not in cut.text
    assert "not on this chart" in cut.note or "cut off" in cut.note


def test_later_weeks_use_their_charts_and_hide_the_recommendation():
    from fit_finder.tour.agent import advise, week_facts

    walk = {
        "profile": {"rows": 275334, "users": 153529, "items": 7228, "fit": {"fit": 1, "small": 1, "large": 1}},
        "prediction": {
            "ordered_size": 8,
            "recommended_size": 6,
            "probabilities": {"small": 0.2, "fit": 0.5, "large": 0.3},
        },
        "request": {"size_index": 8, "height_in": 65},
        "recommendations": [{"n_reviews": 40, "fit_rate": 0.62}],
        "metrics": {
            "test": {
                "majority": {"log_loss": 0.7, "accuracy": 0.6},
                "logistic": {"log_loss": 0.64, "accuracy": 0.7},
                "lightgbm": {"log_loss": 0.66, "accuracy": 0.68},
            }
        },
        "experiment": {
            "n_shoppers": 200,
            "return_rate_no_recs": 0.12,
            "return_rate_recs": 0.08,
            "illustrative_dollars": 4640,
        },
    }
    second = week_facts(2, walk, revealed=False)
    assert second["charts"][0]["title"] == "How many reviews each similar item has"
    assert second["charts"][0]["counts"] == [40]
    assert "suggested_size" not in second
    assert second["change_supported"] is False
    assert "4640" not in __import__("json").dumps(second)
    answer = advise(second, "What size should she change to?", revealed=False)
    assert "Change size" not in answer.text
    assert "Keep size" in answer.text
    third = week_facts(3, walk, revealed=True)
    assert third["dollars"] == 4640
    assert third["no_suggestion_percent"] == 12.0
    assert third["suggestion_percent"] == 8.0
    assert "suggested_size" not in third
    claim = advise(third, "Suggestion group is the best case from the ml model", revealed=True)
    assert "No." in claim.text
    assert "simulated arm" in claim.text
    assert "12.0%" in claim.text or "12%" in claim.text
    assert "4,640" in claim.text
    assert "4639" not in claim.text
    one = week_facts(1, walk, revealed=True)
    assert "suggested_size" not in one and "4640" not in __import__("json").dumps(one)


def test_share_percents_are_not_free_counts_and_decimals_stay_in_one_sentence(monkeypatch):
    import httpx

    from fit_finder.tour.agent import BUSY_NOTE, _prompt, advise, week_facts

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    walk = {
        "profile": {
            "rows": 275334,
            "users": 153529,
            "items": 7228,
            "fit": {"fit": 198815, "small": 38753, "large": 37766},
            "by_source": {"renttherunway": 192544, "modcloth": 82790},
        },
        "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
        "prediction": {"ordered_size": 8, "recommended_size": 6, "confidence": 0.78},
        "metrics": {"chosen_model": "logistic", "test": {"logistic": {"log_loss": 0.69}}},
        "experiment": {"illustrative_dollars": 4640},
    }
    facts = week_facts(1, walk, revealed=False)
    question = "What does the review chart show, and is it a good sign?"

    kept_percent = "Fit is 72.0% of the 275,334 reviews."
    percent = advise(facts, question, transport=_groq_reply(kept_percent), revealed=False)
    assert percent.fallback is False
    assert percent.text == kept_percent

    kept_ratio = "There are 5.1 fit reviews for each small review."
    ratio = advise(facts, question, transport=_groq_reply(kept_ratio), revealed=False)
    assert ratio.fallback is False
    assert ratio.text.startswith("There are 5.1")

    for illegal in (
        "Fit is 72 reviews.",
        "There are 100 fit reviews.",
        "Fit is 72 out of 100 reviews.",
        "Fit is about 72.5% of the reviews.",
    ):
        reply = advise(facts, question, transport=_groq_reply(illegal), revealed=False)
        assert reply.fallback is True
        assert "72 reviews" not in reply.text
        assert "100 fit" not in reply.text
        assert "72 out of 100" not in reply.text
        assert reply.text != "Fit is about 72."
        assert "198,815" in reply.text

    price = advise(
        facts,
        "What is the price on the page?",
        transport=_groq_reply("The dress on the page costs $128."),
        revealed=False,
    )
    assert price.fallback is False
    assert "128" in price.text

    for week in (1, 2, 3, 4):
        system, user = _prompt(week_facts(week, walk), question, revealed=week > 1)
        assert (len(system) + len(user)) / 4 < 1800

    calls = {"n": 0}

    def busy(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(413, json={"error": {"message": "Request too large"}})

    crowded = advise(facts, question, transport=httpx.MockTransport(busy), revealed=False)
    assert calls["n"] == 1
    assert crowded.fallback is True
    assert crowded.note == BUSY_NOTE
    assert "198,815" in crowded.text
    assert "HTTPStatusError" not in crowded.note


def test_a_reviews_versus_shoppers_claim_is_judged_and_two_thirds_stays_rejected(monkeypatch):
    import json

    import httpx

    from fit_finder.tour.agent import advise, week_facts

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    walk = {
        "profile": {
            "rows": 275334,
            "users": 153529,
            "items": 7228,
            "fit": {"fit": 198815, "small": 38753, "large": 37766},
            "by_source": {"renttherunway": 192544, "modcloth": 82790},
        },
        "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
        "prediction": {"ordered_size": 8, "recommended_size": 6},
        "experiment": {"illustrative_dollars": 4640},
    }
    facts = week_facts(1, walk, revealed=False)
    assert facts["reviews"] == 275334
    assert facts["shoppers"] == 153529
    assert facts["items"] == 7228
    assert facts["derived"]["reviews_per_shopper"] == 1.79
    assert facts["derived"]["reviews_minus_shoppers"] == 121805
    assert facts["sources"]["Rent the Runway"] == 192544
    assert facts["sources"]["ModCloth"] == 82790
    assert "suggested_size" not in facts
    assert "4640" not in json.dumps(facts)
    seen = {}

    def judge(request: httpx.Request) -> httpx.Response:
        seen["user"] = json.loads(request.read().decode())["messages"][1]["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                "Yes. There are 275,334 reviews and 153,529 shoppers, "
                                "so there are more reviews than customers. "
                                "That is 1.79 reviews per shopper."
                            )
                        }
                    }
                ]
            },
        )

    reply = advise(facts, "there are more reviews than customers", transport=httpx.MockTransport(judge), revealed=False)
    assert reply.fallback is False
    assert "more reviews than customers" in reply.text
    assert "275,334" in reply.text
    assert "153,529" in reply.text
    assert "1.79" in reply.text
    assert "153529" in seen["user"]
    assert "1.79" in seen["user"]
    assert "Rent the Runway" in seen["user"]
    assert "192544" in seen["user"]

    share = advise(
        facts,
        "What does the fit chart show?",
        transport=_groq_reply("About two out of three reviews are a fit."),
        revealed=False,
    )
    assert share.fallback is True
    assert "two out of three" not in share.text
    assert "198,815" in share.text


def test_notes_api_scopes_writes_to_one_visitor_and_caps_them():
    from fastapi.testclient import TestClient

    from fit_finder.api.app import _state, app
    from fit_finder.tour.notes import MemoryStore

    store = MemoryStore()
    _state["notes"] = store
    session = "ab" * 8
    other = "cd" * 8
    try:
        client = TestClient(app)
        refused = client.post("/tour/notes", json={"session_id": "owner-visitor", "week": 1, "body": "no"})
        assert refused.status_code == 400
        late = client.post("/tour/notes", json={"session_id": session, "week": 4, "body": "no"})
        assert late.status_code == 400
        saved = client.post("/tour/notes", json={"session_id": session, "week": 1, "body": "Week one"})
        assert saved.status_code == 200
        assert saved.json()["ok"] is True
        listed = client.get("/tour/notes", params={"session_id": session})
        assert listed.status_code == 200
        assert listed.json()["notes"][0]["body"] == "Week one"
        assert listed.json()["notes"][0]["closed"] is False
        assert client.get("/tour/notes", params={"session_id": other}).json()["notes"] == []
        for _ in range(7):
            again = client.post("/tour/notes", json={"session_id": session, "week": 2, "body": "again"})
            assert again.json()["ok"] is True
        blocked = client.post("/tour/notes", json={"session_id": session, "week": 2, "body": "too many"})
        assert blocked.json()["ok"] is False
        closed = client.post("/tour/notes/resolve", json={"session_id": session})
        assert closed.json()["ok"] is True
        assert "Closed 8" in closed.json()["message"]
        after = client.get("/tour/notes", params={"session_id": session}).json()["notes"]
        assert all(row["closed"] for row in after)
        second = client.post("/tour/notes/resolve", json={"session_id": session})
        assert "Closed 0" in second.json()["message"]
    finally:
        _state["notes"] = None


def test_unsupported_switch_is_dropped_when_the_sentence_also_says_does_not(monkeypatch):
    import httpx

    from fit_finder.tour.agent import advise

    facts = {
        "week": 2,
        "known": True,
        "ordered_size": 8,
        "neighbor_size": 6,
        "fit_percent": 78,
        "search_right_percent": 12.1,
        "usual_right_percent": 24.7,
        "change_supported": False,
        "show_change": False,
    }
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Change size 8 to 6 because the chart does not compare sizes.",
                        }
                    }
                ]
            },
        )

    reply = advise(facts, "What size should she change to?", transport=httpx.MockTransport(handler))
    assert reply.fallback is True
    assert "Change size 8 to 6" not in reply.text
    assert "Keep size 8" in reply.text
    assert "does not switch" in reply.text
    assert "The model is 78% sure" not in reply.text


def test_a_sure_percent_is_dropped_with_the_size_switch(monkeypatch):
    import httpx

    from fit_finder.tour.agent import advise

    facts = {
        "week": 2,
        "known": True,
        "ordered_size": 8,
        "neighbor_size": 6,
        "fit_percent": 78,
        "search_right_percent": 12.1,
        "usual_right_percent": 24.7,
        "change_supported": False,
        "show_change": False,
    }
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "The model is 78% sure. Change size 8 to 6."}}
                ]
            },
        )

    reply = advise(facts, "What size should she change to?", transport=httpx.MockTransport(handler))
    assert reply.fallback is True
    assert "The model is 78% sure" not in reply.text
    assert "Change size 8 to 6" not in reply.text
    assert "Keep size 8" in reply.text


def test_week_three_live_answers_keep_the_simulation_label(monkeypatch):
    import httpx

    from fit_finder.tour.agent import advise

    facts = {
        "week": 3,
        "shoppers": 8000,
        "no_suggestion_percent": 32.9,
        "suggestion_percent": 27.1,
        "dollars": 4640,
        "similar_list_percent": 57.5,
        "history_list_percent": 10.0,
        "known": True,
        "ordered_size": 8,
        "change_supported": False,
        "show_change": False,
    }
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    drafts = (
        "You would save $4,640 a year, because returns really fall from 32.9% to 27.1%.",
        "Returns fall from 32.9% to 27.1%.",
        "Real savings are $4,640.",
    )
    for draft in drafts:
        reply = advise(facts, "What do the bars show?", transport=httpx.MockTransport(lambda request, body=draft: httpx.Response(
            200, json={"choices": [{"message": {"content": body}}]}
        )))
        assert reply.fallback is True
        assert "would save" not in reply.text
        assert "Real savings" not in reply.text
        assert "Returns fall" not in reply.text
    labeled = (
        "The simulated return rate moves from 32.9% to 27.1%. "
        "The illustrative dollars are $4,640. That is not store revenue."
    )
    live = advise(
        facts,
        "What do the bars show?",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"choices": [{"message": {"content": labeled}}]})
        ),
    )
    assert live.fallback is False
    assert "simulated" in live.text
    assert "illustrative" in live.text
    assert "$4,640" in live.text
    assert "not store revenue" in live.text


def test_a_shopper_question_uses_the_count_and_a_model_question_names_the_scores():
    from fit_finder.tour.agent import advise, week_facts

    walk = {
        "profile": {"rows": 275334, "users": 153529, "items": 7228, "fit": {"fit": 198815, "small": 38753, "large": 37766}},
        "case": {"title": "Rivet dress", "category": "dress", "size_index": 8, "height_in": 65, "price": 128},
        "prediction": {
            "ordered_size": 8,
            "recommended_size": 6,
            "probabilities": {"fit": 0.78, "small": 0.1, "large": 0.12},
        },
        "recommendations": [{"n_reviews": 40, "fit_rate": 0.62}],
        "metrics": {
            "chosen_model": "logistic",
            "directional_accuracy": 0.1212,
            "most_common_size_directional_accuracy": 0.2474,
            "test": {
                "majority": {"log_loss": 0.79, "accuracy": 0.72},
                "logistic": {"log_loss": 0.69, "accuracy": 0.73},
                "lightgbm": {"log_loss": 0.70, "accuracy": 0.72},
            },
        },
    }
    week1 = week_facts(1, walk, revealed=True)
    shoppers = advise(week1, "how many shoppers")
    assert "153,529" in shoppers.text
    assert "Reviews by the word" not in shoppers.text
    week2 = week_facts(2, walk, revealed=True)
    models = advise(week2, "which model did you use?")
    assert "logistic regression" in models.text
    assert "majority-class" in models.text
    assert "LightGBM" in models.text
    assert "0.69" in models.text
    assert "0.79" in models.text
    assert "0.70" in models.text
    assert "nearby-size search" not in models.text


def test_notes_log_404_is_plain_and_a_timeout_is_retried_once(monkeypatch):
    import httpx

    from fit_finder.tour.notes import HttpNotes

    notes = HttpNotes("https://notes.example", timeout=0.2)

    def missing(method, url, json=None, params=None, timeout=None):
        del method, url, json, params, timeout
        return httpx.Response(404, json={"detail": "Not Found"})

    monkeypatch.setattr(httpx, "request", missing)
    found = notes.log("ab" * 8)
    assert found.ok is False
    assert found.message == "The notes service does not have this route yet."
    assert found.notes == ()
    assert "Not Found" not in found.message

    calls = {"n": 0}

    def retry(method, url, json=None, params=None, timeout=None):
        del method, url, json, params, timeout
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("asleep")
        return httpx.Response(200, json={"ok": True, "message": "Saved note."})

    monkeypatch.setattr(httpx, "request", retry)
    saved = notes.save("ab" * 8, 3, "keep")
    assert calls["n"] == 2
    assert saved.ok is True
    assert saved.message == "Saved note."


def _groq_text(body: str):
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"choices": [{"message": {"content": body}}]})

    return httpx.MockTransport(handler)


def test_the_model_context_uses_plain_labels_and_whole_sizes(monkeypatch):
    from fit_finder.tour.agent import _prompt, advise

    facts = {
        "week": 2,
        "known": True,
        "ordered_size": 8.0,
        "neighbor_size": 6.0,
        "fit_percent": 78,
        "search_right_percent": 12.1,
        "usual_right_percent": 24.7,
        "change_supported": False,
        "show_change": False,
    }
    system, user = _prompt(facts, "What size is she holding?", revealed=True)
    assert "change_supported" not in system
    assert "change_supported" not in user
    assert "ordered_size" not in user
    assert "8.0" not in user
    assert "6.0" not in user
    assert "held-out test supports a size change" in user
    assert '"size she is holding": 8' in user
    assert '"nearby size": 6' in user
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    reply = advise(
        facts,
        "What size is she holding?",
        transport=_groq_text("change_supported is false, so compare size 8.0 with size 6.0."),
    )
    assert "change_supported" not in reply.text
    assert "8.0" not in reply.text
    assert "6.0" not in reply.text
    assert "held-out test supports a size change" in reply.text
    assert "size 8" in reply.text
    assert "size 6" in reply.text
    kept = advise(
        facts,
        "Where does the search point?",
        transport=_groq_text("A nearby search points at size 6."),
    )
    assert kept.fallback is False
    assert kept.note == ""
    assert "size 6" in kept.text


def test_a_numbered_best_case_reply_does_not_claim_a_sentence_was_left_out(monkeypatch):
    from fit_finder.tour.agent import advise

    facts = {
        "week": 3,
        "shoppers": 8000,
        "no_suggestion_percent": 32.9,
        "suggestion_percent": 27.1,
        "dollars": 4640,
        "similar_list_percent": 57.5,
        "history_list_percent": 10.0,
    }
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    draft = (
        "1. No. The suggestion group is a simulated arm, not the fit model's test score. "
        "2. The simulated return rate is 32.9% versus 27.1%. "
        "3. The illustrative dollars are $4,640. That is not store revenue."
    )
    reply = advise(facts, "Suggestion group is the best case from the ml model", transport=_groq_text(draft))
    assert reply.fallback is False
    assert reply.note == ""
    assert "left out" not in reply.note
    assert "32.9%" in reply.text
    assert "$4,640" in reply.text
    invented = advise(
        facts,
        "Suggestion group is the best case from the ml model",
        transport=_groq_text("1. The simulated return rate is 99%."),
    )
    assert invented.fallback is True
    assert "left out" in invented.note
    assert "99%" not in invented.text


def test_size_guidance_is_only_on_size_questions(monkeypatch):
    from fit_finder.tour.agent import _prompt, advise

    facts = {
        "week": 3,
        "shoppers": 8000,
        "no_suggestion_percent": 32.9,
        "suggestion_percent": 27.1,
        "dollars": 4640,
        "similar_list_percent": 57.5,
        "history_list_percent": 10.0,
        "known": True,
        "ordered_size": 8.0,
        "neighbor_size": 6.0,
        "fit_percent": 78,
        "search_right_percent": 12.1,
        "usual_right_percent": 24.7,
        "change_supported": False,
        "show_change": False,
    }
    best = "Suggestion group is the best case from the ml model"
    system, user = _prompt(facts, best, revealed=True)
    assert "as a whole number" not in system
    assert "as a whole number" not in user
    assert "Do not add a size recommendation." in system
    assert "size she is holding" not in user
    assert "12.1" not in user
    assert "24.7" not in user
    assert "32.9" in user
    size_system, size_user = _prompt(facts, "What size should she keep?", revealed=True)
    assert "as a whole number" not in size_system
    assert "as a whole number" not in size_user
    assert "Keep size 8." in size_system
    assert "size she is holding" in size_user

    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    reply = advise(
        facts,
        best,
        transport=_groq_text(
            "No. The suggestion group is a simulated arm, not the fit model's test score. "
            "The simulated return rate is 32.9% versus 27.1%."
        ),
    )
    assert reply.fallback is False
    assert "Keep size" not in reply.text
    assert "12.1" not in reply.text
    assert "24.7" not in reply.text


def test_the_week_two_finding_states_the_size_line(monkeypatch):
    from fit_finder.tour.agent import advise

    facts = {
        "week": 2,
        "known": True,
        "ordered_size": 8.0,
        "neighbor_size": 6.0,
        "change_supported": False,
        "show_change": False,
        "fit_percent": 78,
        "search_right_percent": 12.1,
        "usual_right_percent": 24.7,
    }
    monkeypatch.setenv("GROQ_API_KEY", "sk-test-key")
    reply = advise(
        facts,
        "",
        transport=_groq_text("Simple score is the one this page uses."),
        revealed=True,
    )
    assert reply.fallback is False
    assert "Keep size 8" in reply.text
    assert "8.0" not in reply.text
