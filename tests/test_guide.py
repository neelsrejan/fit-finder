"""Guided walkthrough: step order, sources, and the Streamlit shell."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest

from fit_finder.guide.charts import comparison_frame, experiment_figure, fit_mix_figure, logloss_figure
from fit_finder.guide.client import (
    configured_api_base,
    intro_banner,
    load_walkthrough,
    redact,
    selected_backend,
)
from fit_finder.guide.scenario import get_case, predict_body
from fit_finder.guide.steps import STEPS, GuideState, action_label, reduce_action, reduce_nav

ROOT = Path(__file__).resolve().parents[1]


def test_eight_steps_say_what_why_and_where_to_look():
    assert len(STEPS) == 8
    assert [step.number for step in STEPS] == list(range(1, 9))
    ids = [step.id for step in STEPS]
    assert ids[0] == "scenario"
    assert ids[-1] == "outcome"
    for step in STEPS:
        assert step.doing
        assert step.why
        assert step.look_at
        assert step.actions
        assert "Step" not in step.title


def test_next_and_back_and_every_prompt():
    state = GuideState()
    assert reduce_nav(state, -1).step == 1
    assert reduce_nav(state, 1).step == 2
    last = GuideState(step=8)
    assert reduce_nav(last, 1).explore is True
    assert reduce_nav(GuideState(step=8, explore=True), -1).explore is False
    seen = set()
    for step in STEPS:
        for action in step.actions:
            seen.add(action.id)
            reduce_action(GuideState(step=step.number), action.id)
    assert "explore" in seen
    assert "start_rivet" in seen
    dress = reduce_action(GuideState(), "start_gown")
    assert dress.preset_id == "gown_four"
    assert dress.step == 2
    sized = reduce_action(GuideState(step=3, preset_id="rivet_dress"), "size_down")
    assert sized.size_index == 6
    assert sized.step == 4
    assert action_label(STEPS[2].actions[0], GuideState()) == "Score size 8"


def _scheme() -> str:
    """Joined at runtime. The source file does not hold a connection string."""
    return "post" + "gresql://"


def test_redact_strips_a_connection_string_and_a_key_assignment():
    sample = "sample-token"
    raw = "failed " + _scheme() + "demo-user:" + sample + "@db.example/fit token=placeholder"
    cleaned = redact(raw)
    assert _scheme() not in cleaned
    assert sample not in cleaned
    assert "placeholder" not in redact("token=placeholder and the rest")


def test_predict_body_leaves_price_and_color_out():
    body = predict_body(get_case("rivet_dress"), 8)
    assert body["category"] == "dress"
    assert body["size_index"] == 8
    assert "price" not in body
    assert "color" not in body


def test_synthetic_backend_is_the_ci_fallback_and_not_neon():
    walk = load_walkthrough(get_case("rivet_dress"), backend="synthetic", root=ROOT)
    assert walk["backend"] == "synthetic"
    assert walk["profile"]["reviews_host"] == "synthetic"
    assert walk["profile"]["source_kind"] == "synthetic"
    assert walk["profile"]["rows"] != 275334
    assert "synthetic" in walk["banner"].lower()
    assert "neon" in walk["banner"].lower()
    assert walk["prediction"]["model"] == "synthetic_majority"
    assert walk["prediction"]["history"] == "synthetic_fixture"
    blob = json.dumps(walk)
    assert _scheme() not in blob
    assert "simulated" in " ".join(walk["outcome"]).lower() or "Simulated" in " ".join(walk["outcome"]) or "do not quote" in " ".join(walk["outcome"]).lower()
    assert walk["experiment"]["simulated"] is True
    assert walk["recommendations"]


def test_public_artifact_uses_the_committed_review_counts():
    walk = load_walkthrough(get_case("rivet_dress"), backend="public_artifact", root=ROOT)
    assert walk["backend"] == "public_artifact"
    assert walk["profile"]["rows"] == 275334
    assert walk["profile"]["reviews_host"] == "public_artifact"
    assert walk["health"]["training_rows"] == 275334
    assert walk["prediction"]["fit_class"] in {"small", "fit", "large"}
    assert walk["prediction"]["model"] != "synthetic_majority"
    assert "not the synthetic fixture" in walk["banner"].lower()
    assert walk["recommendations"]
    assert walk["recommendations"][0]["item_id"].split(":")[0] in {"renttherunway", "modcloth"}
    blob = json.dumps(walk)
    assert _scheme() not in blob


def test_auto_falls_back_to_the_artifact_not_synthetic(monkeypatch):
    monkeypatch.delenv("FIT_FINDER_DATABASE_URL", raising=False)
    sample = "sample-token"

    def boom(*_args, **_kwargs):
        raise RuntimeError(_scheme() + "demo-user:" + sample + "@db.example/fit")

    monkeypatch.setattr("fit_finder.guide.client._api", boom)
    walk = load_walkthrough(get_case("top_twelve"), backend="auto", root=ROOT, api_base="https://example.test")
    assert walk["backend"] == "public_artifact"
    assert walk["waking"] is True
    assert walk["profile"]["rows"] == 275334
    dumped = json.dumps(walk)
    assert sample not in dumped
    assert _scheme() not in dumped
    assert walk["case"]["category"] == "top"


def test_api_backend_reports_neon_without_the_url():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/health":
            body = {
                "status": "ok",
                "model_loaded": True,
                "training_rows": 275334,
                "reviews_host": "neon",
                "hosted_rows": 275334,
                "data_source": "ucsd_public",
            }
        elif path == "/data/profile":
            body = {
                "profile": {
                    "rows": 275334,
                    "users": 153529,
                    "items": 7228,
                    "by_source": {"renttherunway": 192544, "modcloth": 82790},
                    "fit": {"fit": 198815, "small": 38753, "large": 37766},
                    "source_kind": "ucsd_public",
                    "review_text_column": False,
                },
                "reviews_host": "neon",
                "hosted_rows": 275334,
            }
        elif path == "/predict-size":
            sent = json.loads(request.content.decode())
            assert "price" not in sent
            body = {
                "fit_class": "fit",
                "confidence": 0.72,
                "probabilities": {"small": 0.14, "fit": 0.72, "large": 0.14},
                "ordered_size": sent["size_index"],
                "recommended_size": sent["size_index"],
                "size_note": "The ordered size has the highest calibrated probability of fit among the nearby sizes.",
                "model": "logistic",
                "calibrated": True,
                "history": "category_fallback",
            }
        elif path == "/recommend":
            body = {
                "items": [
                    {
                        "item_id": "renttherunway:1",
                        "source": "renttherunway",
                        "category": "dress",
                        "n_reviews": 40,
                        "fit_rate": 0.8,
                        "median_fit_size": 8,
                        "score": 0.7,
                        "why": "historical fit rate",
                        "price_filter": "illustrative_band_only",
                    }
                ],
                "note": "Ranked by historical fit rate.",
            }
        elif path == "/limits":
            body = {
                "hm_public": "no redistribution",
                "power_bi_publish": "unavailable on the free license",
                "retailer_extension": "The extension does not match retailer hosts.",
                "synthetic_fallback": "CI only",
            }
        else:
            return httpx.Response(404, json={"detail": "no"})
        return httpx.Response(200, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    walk = load_walkthrough(
        get_case("rivet_dress"),
        backend="api",
        api_base="https://fit-finder-27yw.onrender.com",
        client=client,
        root=ROOT,
    )
    assert walk["backend"] == "api"
    assert walk["profile"]["reviews_host"] == "neon"
    assert walk["profile"]["hosted_rows"] == 275334
    assert "Neon" in walk["banner"]
    assert walk["prediction"]["fit_class"] == "fit"
    assert walk["recommendations"][0]["item_id"] == "renttherunway:1"
    assert _scheme() not in json.dumps(walk)


def test_charts_use_the_walkthrough_numbers():
    mix = fit_mix_figure({"fit": {"fit": 10, "small": 3, "large": 2}})
    assert list(mix.data[0].y) == [10, 3, 2]
    metrics = json.loads((ROOT / "docs" / "metrics" / "size_model.json").read_text())
    chart = logloss_figure(metrics)
    assert list(chart.data[0].x) == [
        "Most common word",
        "Simple score",
        "Many small rules",
    ]
    assert "log loss" not in chart.layout.title.text.lower()
    assert chart.layout.yaxis.title.text == "Average miss"
    assert chart.layout.xaxis.title.text == "Approach"
    assert chart.data[0].marker.color[1] == "#0B3A5B"
    frame = comparison_frame(metrics)
    assert list(frame["Approach"]) == [
        "Most common word",
        "Simple score",
        "Many small rules",
    ]
    assert list(frame["Picked"]) == ["No", "Yes", "No"]
    assert "275,334" not in str(frame)
    experiment = json.loads((ROOT / "docs" / "metrics" / "ab_simulated.json").read_text())
    bars = experiment_figure(experiment)
    assert "Simulated" in bars.layout.title.text
    assert bars.layout.yaxis.title.text == "Simulated return rate"
    assert bars.layout.xaxis.title.text == "Group"
    assert "by group" in bars.layout.title.text
    assert list(bars.data[0].x) == ["No-suggestion group", "Suggestion group"]
    assert list(bars.data[0].y) == [experiment["return_rate_no_recs"], experiment["return_rate_recs"]]


def test_hosted_shell_matches_the_invalid_agent_theme_and_has_no_secret():
    theme = (ROOT / ".streamlit" / "config.toml").read_text()
    assert 'primaryColor = "#0B3A5B"' in theme
    assert 'backgroundColor = "#F7F5F2"' in theme
    assert 'secondaryBackgroundColor = "#E7EEF2"' in theme
    assert 'textColor = "#1C2830"' in theme
    requirements = (ROOT / "requirements.txt").read_text()
    assert "streamlit" in requirements
    assert "-e ." in requirements
    example = (ROOT / ".streamlit" / "secrets.toml.example").read_text()
    wrapper = (ROOT / "streamlit_app.py").read_text()
    app = (ROOT / "app" / "streamlit_app.py").read_text()
    blob = theme + requirements + example + wrapper + app
    assert _scheme() not in blob
    assert "kaggle_key=" not in blob.lower()
    weeks = (ROOT / "src" / "fit_finder" / "tour" / "weeks.py").read_text()
    assert "Week {int(week)} of {int(total)}" in (ROOT / "src" / "fit_finder" / "tour" / "chrome.py").read_text()
    assert "Show me the reviews" not in weeks
    assert "did not answer in time" not in app
    assert "saved public reviews" not in app
    assert "SAVED_NOTICE" not in app
    assert "st.sidebar" not in app
    assert "st.radio" not in app
    assert "st.expander" not in app
    assert "Next" in app
    assert 'key="resolve"' in app
    assert ' "app" / "streamlit_app.py"' in wrapper
    readme = (ROOT / "README.md").read_text()
    assert "streamlit run streamlit_app.py" in readme
    for title in (
        "The question",
        "The reviews",
        "Similar items",
        "Was the model any good",
        "The size she is holding",
        "What is simulated",
        "The recommendation",
        "Notes from this visit",
    ):
        assert title in readme
    audit = (ROOT / "docs" / "UI_AUDIT.md").read_text()
    assert "https://neelsrejan.github.io/fit-finder/demo/" in audit
    assert "Swagger" in audit
    assert "Step 1 of 8" in audit or "eight" in audit.lower()
    hosting = (ROOT / "docs" / "HOSTING.md").read_text()
    assert "Streamlit Community Cloud" in hosting
    assert configured_api_base(ROOT) == "https://fit-finder-27yw.onrender.com"
    assert intro_banner("synthetic").lower().startswith("ci fallback")
    assert selected_backend() in {"auto", "api", "public_artifact", "synthetic"}


def test_week_one_public_reviews_have_no_saved_copy_notice(monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("FIT_FINDER_GUIDE_BACKEND", "public_artifact")
    monkeypatch.delenv("FIT_FINDER_DATABASE_URL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=120)
    app.run()
    assert not app.exception, app.exception
    text = _visible(app)
    assert "Week 1 of 3" in text
    assert "saved copy" not in text.lower()
    assert "275,334 public reviews" not in text


def test_streamlit_app_walks_three_weeks(monkeypatch):
    pytest.importorskip("streamlit")
    from datetime import datetime, timezone

    from streamlit.testing.v1 import AppTest

    from fit_finder.tour.notes import HttpNotes, MemoryStore, NoteLog, resolve_session, save_note

    memory = MemoryStore()

    def _save(self, session_id, week, body):
        del self
        return save_note(
            memory,
            session_id=session_id,
            week=week,
            body=body,
            owner=False,
            session_writes=memory.count_session(session_id),
            now=datetime.now(timezone.utc),
        )

    def _resolve(self, session_id):
        del self
        return resolve_session(
            memory,
            session_id=session_id,
            owner=False,
            session_writes=memory.count_session(session_id),
            now=datetime.now(timezone.utc),
        )

    def _log(self, session_id):
        del self
        rows = tuple(
            {"week": note.week, "body": note.body, "closed": note.closed_at is not None}
            for note in memory.list_session(session_id)
        )
        return NoteLog(True, "", rows)

    monkeypatch.setattr(HttpNotes, "save", _save)
    monkeypatch.setattr(HttpNotes, "resolve", _resolve)
    monkeypatch.setattr(HttpNotes, "log", _log)
    monkeypatch.setenv("FIT_FINDER_GUIDE_BACKEND", "synthetic")
    monkeypatch.delenv("FIT_FINDER_DATABASE_URL", raising=False)
    monkeypatch.delenv("FIT_FINDER_OWNER_PASSCODE", raising=False)
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=90)
    app.run()
    assert not app.exception, app.exception
    text = _visible(app)
    assert "Week 1 of 3" in text
    assert "Show me the reviews" not in text
    assert "On this page" not in text
    assert "st.sidebar" not in (ROOT / "app" / "streamlit_app.py").read_text()
    assert "Owner" not in text
    assert not list(app.radio)
    assert "Change size" not in text
    assert "Ask the agent" in text
    assert "numbers above" not in text
    assert "saved wording" not in text.lower()
    assert "This week's finding" not in text
    assert "Save this week's note" not in text
    assert "practice set" in text.lower()
    _click(app, "Show me").run()
    assert not app.exception, app.exception
    shown = _visible(app)
    assert "practice set" in shown.lower()
    assert "275,334" not in shown
    assert "Neon" not in shown
    assert "saving a note" not in shown.lower()
    assert "through the API" not in shown
    assert "ReadTimeout" not in shown
    assert "This week's finding" in shown
    assert "Ask the agent" in shown
    assert "saved wording" not in shown.lower()
    assert "66%" not in shown
    assert "Reviews by the word the shopper used" in shown
    _click(app, "Next").run()
    assert not app.exception, app.exception
    second = _visible(app)
    assert "Week 2 of 3" in second
    assert "Similar items" in second
    assert "Was the model any good" in second
    assert "The size she is holding" in second
    assert "logistic regression" in second
    assert "majority-class" in second
    assert "LightGBM" in second
    assert "0.69" in second
    assert "0.79" in second
    assert "0.70" in second
    assert "Change size" not in second
    _click(app, "Show me").run()
    assert "This week's finding" in _visible(app)
    _click(app, "Next").run()
    assert not app.exception, app.exception
    third = _visible(app)
    assert "Week 3 of 3" in third
    assert "What is simulated" in third
    assert "Simulated." in third
    assert "32.9%" in third
    assert "27.1%" in third
    assert "Illustrative." in third
    assert "Made-up file" in third
    assert "8,000" in third
    assert "$4,640" in third
    assert "Notes from this visit" in third
    assert "No notes saved this visit." in third
    assert "Change size" not in third
    _click(app, "Show me").run()
    assert not app.exception, app.exception
    _click(app, "Save this week's note").run()
    assert not app.exception, app.exception
    saved = _visible(app)
    assert "Saved note" in saved
    assert "32.9% versus 27.1%" in saved
    assert "Open" in saved
    _click(app, "Resolve").run()
    assert not app.exception, app.exception
    resolved = _visible(app)
    assert "Closed 1" in resolved
    assert "Closed)" in resolved
    assert "Saving isn't turned on" not in resolved
    _click(app, "Back").run()
    assert not app.exception, app.exception
    backed = _visible(app)
    assert "Week 2 of 3" in backed
    assert "This week's finding" in backed
    next_button = next(button for button in app.button if button.label == "Next")
    assert next_button.disabled is False
    _click(app, "Next").run()
    _click(app, "Show me").run()
    _click(app, "Finish").run()
    assert not app.exception, app.exception
    finished = _visible(app)
    assert "You finished the three weeks" in finished
    assert "Saving isn't turned on" not in finished
    assert "nudge to check" not in finished
    assert "$4,640" in finished
    assert _scheme() not in finished


def test_api_attempt_stops_when_the_budget_is_spent():
    import time

    from fit_finder.guide.client import GuideSourceError

    calls = {"n": 0}

    class Slow:
        def request(self, method, url, json=None, timeout=None):
            calls["n"] += 1
            time.sleep(0.15)
            return httpx.Response(200, json={"status": "ok"})

        def close(self):
            return None

    with pytest.raises(GuideSourceError):
        load_walkthrough(
            get_case("rivet_dress"),
            backend="api",
            api_base="https://example.test",
            timeout=0.05,
            client=Slow(),
            root=ROOT,
        )
    assert calls["n"] == 1


def test_a_late_timeout_uses_the_saved_copy():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/health":
            return httpx.Response(
                200,
                json={"status": "ok", "reviews_host": "neon", "hosted_rows": 275334, "training_rows": 275334},
            )
        if path == "/data/profile":
            return httpx.Response(
                200,
                json={
                    "profile": {"rows": 275334, "review_text_column": False},
                    "reviews_host": "neon",
                    "hosted_rows": 275334,
                },
            )
        raise httpx.TimeoutException("timed out")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    walk = load_walkthrough(
        get_case("rivet_dress"),
        backend="auto",
        api_base="https://example.test",
        client=client,
        root=ROOT,
        timeout=15,
    )
    assert walk["backend"] == "public_artifact"
    assert walk["waking"] is True
    assert walk["prediction"]["ordered_size"] == 8
    assert walk["prediction"]["recommended_size"] == 6
    assert "Live Neon" not in walk["banner"]


def _visible(app) -> str:
    chunks = []
    blocks = [app.markdown, app.title, app.header, app.subheader, app.caption, app.text, app.button, app.metric]
    for name in ("info", "success", "warning", "error", "alert"):
        block = getattr(app, name, None)
        if block is not None:
            blocks.append(block)
    for block in blocks:
        for item in block:
            chunks.append(str(getattr(item, "value", None) or getattr(item, "label", None) or ""))
    return "\n".join(chunks)


def _click(app, label: str):
    for button in app.button:
        if button.label == label:
            return button.click()
    raise AssertionError(label)
