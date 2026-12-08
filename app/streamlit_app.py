"""Four-week fit-finder tour.

Visual system matches invalid-agent. One filled Next button moves the week.
Show me, save, and Resolve stay outlined. Analysis charts stay the ones the
eight-step tour already computed.
"""

from __future__ import annotations

import html
import os
from dataclasses import replace
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
import sys

if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st

from fit_finder.guide.charts import (
    comparison_frame,
    experiment_figure,
    fit_mix_figure,
    logloss_figure,
    made_up_file_figure,
    probability_figure,
    review_count_figure,
)
from fit_finder.guide.client import (
    configured_api_base,
    intro_banner,
    load_walkthrough,
    post_demo_event,
    redact,
    selected_backend,
)
from fit_finder.guide.scenario import CASES, get_case, history_plain
from fit_finder.guide.steps import STEPS, GuideState
from fit_finder.tour.agent import advise, week_facts
from fit_finder.tour.chrome import PRIMARY_KEY, accent_css, progress_caption
from fit_finder.tour.notes import (
    HttpNotes,
    connect_neon,
    fresh_session_id,
    resolve_session,
    save_note,
)
from fit_finder.tour.plain import (
    APPROACH_CAPTION,
    displayed_approaches,
    displayed_simulation,
    displayed_size,
    dollar_line,
    item_rows,
    model_note,
    request_rows,
    review_banner,
    simulated_rows,
    simulation_captions,
    size_advice_text,
    size_story,
    training_line,
    trust_sentence,
)
from fit_finder.tour.powerbi import HttpxTransport, describe, load_powerbi_settings
from fit_finder.tour.weeks import (
    WEEKS,
    TourState,
    banner_text,
    finish,
    go_week,
    last_week,
    next_week,
    remember,
    restart,
    show_week,
    week_by_number,
)

_API_WAIT_SECONDS = 15.0

_SECRET_NAMES = (
    "FIT_FINDER_PUBLIC_API_URL",
    "FIT_FINDER_GUIDE_BACKEND",
    "FIT_FINDER_DATABASE_URL",
    "FIT_FINDER_OWNER_PASSCODE",
    "POWER_BI_TENANT_ID",
    "POWER_BI_CLIENT_ID",
    "POWER_BI_CLIENT_SECRET",
    "POWER_BI_WORKSPACE_ID",
    "POWER_BI_PUBLISH_URL",
    "GROQ_API_KEY",
    "GROQ_MODEL",
    "LLM_BACKEND",
)

_STYLE = """
<style>
.block-container { padding-top: 1.2rem; }
.banner {
  background: #0B3A5B; color: #F7F5F2; padding: 0.7rem 1rem;
  border-radius: 6px; font-size: 0.95rem; margin-bottom: 0.8rem;
}
.stepper { display: flex; gap: 0.35rem; align-items: center; margin: 0.15rem 0 0.35rem; flex-wrap: wrap; }
.pip {
  width: 1.7rem; height: 1.7rem; border-radius: 999px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 0.8rem; background: #E7EEF2; color: #1C2830;
}
.pip.on { background: #0B3A5B; color: #F7F5F2; }
.pip.done { background: #9BB4C4; color: #F7F5F2; }
.kicker { color: #0B3A5B; font-weight: 650; margin: 0.15rem 0 0.7rem; }
</style>
"""


def apply_streamlit_secrets() -> None:
    """Copy Streamlit secrets into the environment. Existing env wins.

    Values stay in the secrets editor. This function does not print them.
    """
    try:
        secrets = st.secrets
    except Exception:
        return
    for name in _SECRET_NAMES:
        try:
            value = secrets[name]
        except Exception:
            continue
        if value and not os.environ.get(name):
            os.environ[name] = str(value)


def _labels() -> list[str]:
    return [f"Step {step.number}. {step.title}" for step in STEPS]


def _init() -> None:
    st.session_state.setdefault("step", 1)
    st.session_state.setdefault("preset_id", "rivet_dress")
    st.session_state.setdefault("size_index", None)
    st.session_state.setdefault("explore", False)
    st.session_state.setdefault("explore_view", "predict")
    st.session_state.setdefault("explore_category", "dress")
    st.session_state.setdefault("explore_size", 8.0)
    st.session_state.setdefault("explore_height", 65.0)
    st.session_state.setdefault("event_note", "")
    st.session_state.setdefault("tour_week", 1)
    st.session_state.setdefault("tour_shown", False)
    st.session_state.setdefault("tour_session", "")
    st.session_state.setdefault("tour_owner", False)
    st.session_state.setdefault("tour_banner", "")
    st.session_state.setdefault("tour_banner_week", 0)
    st.session_state.setdefault("tour_banner_action", "")
    st.session_state.setdefault("tour_busy", False)
    st.session_state.setdefault("tour_writes", 0)
    st.session_state.setdefault("tour_pass_attempts", 0)
    st.session_state.setdefault("tour_finished", False)
    st.session_state.setdefault("tour_pending_show", False)
    st.session_state.setdefault("tour_insights", {})
    st.session_state.setdefault("tour_talk", {})
    st.session_state.setdefault("tour_write_lock", "")
    st.session_state.setdefault("tour_plan_text", "")


def _apply_pending() -> None:
    """Navigation is applied before widgets exist, so Next and the step list agree."""
    pending = st.session_state.pop("pending_state", None)
    if not pending:
        return
    st.session_state.step = int(pending["step"])
    st.session_state.preset_id = pending["preset_id"]
    st.session_state.size_index = pending["size_index"]
    st.session_state.explore = bool(pending["explore"])
    st.session_state.step_radio = _labels()[st.session_state.step - 1]


def _state() -> GuideState:
    return GuideState(
        step=int(st.session_state.step),
        preset_id=str(st.session_state.preset_id),
        size_index=st.session_state.size_index,
        explore=bool(st.session_state.explore),
    )


def _commit(state: GuideState) -> None:
    st.session_state.pending_state = {
        "step": state.step,
        "preset_id": state.preset_id,
        "size_index": state.size_index,
        "explore": state.explore,
    }
    st.rerun()


def _stepper(current: int) -> str:
    pips = []
    for step in STEPS:
        kind = "on" if step.number == current else "done" if step.number < current else "todo"
        pips.append(f'<span class="pip {kind}">{step.number}</span>')
    title = html.escape(step_by_number(current).title)
    return (
        f'<div class="stepper">{"".join(pips)}</div>'
        f'<p class="kicker">Step {current} of {len(STEPS)} · {title}</p>'
    )


@st.cache_data(show_spinner=False)
def _cached_walk(preset_id: str, size_key: str, backend: str, api_base: str, timeout: float) -> dict:
    case = get_case(preset_id)
    size = None if size_key == "" else float(size_key)
    return load_walkthrough(
        case,
        size_index=size,
        backend=backend,
        api_base=api_base,
        timeout=timeout,
    )


def _walk(state: GuideState, backend: str) -> dict:
    api_base = configured_api_base()
    size_key = "" if state.size_index is None else str(state.size_index)
    return _cached_walk(state.preset_id, size_key, backend, api_base, _API_WAIT_SECONDS)


def _loading(backend: str) -> str:
    if backend == "synthetic":
        return "Loading the practice set."
    return (
        "Reading the public reviews. "
        f"If the free server is asleep, this stops within {int(_API_WAIT_SECONDS)} seconds and uses the saved copy."
    )


def _banner(text: str) -> None:
    st.markdown(f'<div class="banner">{html.escape(text)}</div>', unsafe_allow_html=True)


def _explain(step) -> None:
    st.markdown(f"**What fit-finder is doing.** {step.doing}")
    st.markdown(f"**Why.** {step.why}")
    st.markdown(f"**What to look at.** {step.look_at}")


def _prompts(state: GuideState) -> None:
    step = step_by_number(state.step)
    st.caption("Suggested prompts")
    columns = st.columns(len(step.actions))
    for column, action in zip(columns, step.actions):
        with column:
            if st.button(action_label(action, state), key=f"act-{step.id}-{action.id}"):
                _commit(reduce_action(state, action.id))


def _nav(state: GuideState) -> None:
    back, forward = st.columns(2)
    with back:
        if st.button("Back", key="nav-back", disabled=state.step == 1 and not state.explore):
            _commit(reduce_nav(state, -1))
    with forward:
        label = "Free explore" if state.step >= len(STEPS) else "Next"
        if st.button(label, key="nav-next", type="primary"):
            _commit(reduce_nav(state, 1))


def _scenario(state: GuideState) -> None:
    case = get_case(state.preset_id)
    st.subheader(case.title)
    st.write(case.story)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Category", case.category)
    c2.metric("Size on the page", f"{case.size_index:g}")
    c3.metric("Height", f'{case.height_in:.0f} in')
    c4.metric("Price on the page", f"${case.price:.0f}")
    st.caption(
        "Later in the tour: the public reviews, scores on reviews the model hasn't seen, and the size call. "
        "Made-up shoppers are labeled when you get there. "
        "A retail purchase file is not in this demo."
    )


def _reviews(walk: dict) -> None:
    profile = walk["profile"]
    host = profile.get("reviews_host")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Reviews", f'{int(profile["rows"]):,}')
    c2.metric("Shoppers", f'{int(profile.get("users") or 0):,}')
    c3.metric("Items", f'{int(profile.get("items") or 0):,}')
    if host == "synthetic" or walk.get("backend") == "synthetic":
        c4.metric("Copy", "Practice set")
    elif walk.get("backend") == "api":
        c4.metric("Copy", "Live server")
    st.plotly_chart(fit_mix_figure(profile), width="stretch", config={"displayModeBar": False})
    sources = profile.get("by_source") or {}
    names = {"renttherunway": "Rent the Runway", "modcloth": "ModCloth"}
    if sources:
        bits = ", ".join(f"{names.get(str(name), str(name))} {int(count):,}" for name, count in sources.items())
        st.caption(f"Sources: {bits}. Review text is not stored.")


def _size(walk: dict) -> None:
    st.dataframe(request_rows(walk["request"]), width="stretch", hide_index=True)
    st.caption("These are the details sent with the size. Price and color are not sent.")


def _call(walk: dict) -> None:
    if walk.get("call_error") and walk.get("prediction") is None:
        st.error("The size call did not return. Nothing on this step was invented as a prediction.")
        return
    prediction = walk["prediction"]
    st.write(size_story(prediction, walk.get("recommendations") or []))
    st.plotly_chart(probability_figure(prediction), width="stretch", config={"displayModeBar": False})
    st.markdown("**Technical details**")
    loss = walk["metrics"]["test"][walk["metrics"]["chosen_model"]]["log_loss"]
    st.caption(model_note(float(loss)))


def _similar(walk: dict) -> None:
    rows = walk["recommendations"]
    if not rows:
        st.info("No catalog rows for this category.")
        return
    st.plotly_chart(review_count_figure(rows), width="stretch", config={"displayModeBar": False})
    st.caption("The bars count reviews for each similar item. They are not the share who said the item fit.")
    st.dataframe(item_rows(rows), width="stretch", hide_index=True)
    st.caption("In the table, the share who said fit is its own column. It is not the height of the bars.")


def _quality(walk: dict) -> None:
    metrics = walk["metrics"]
    chosen = metrics["chosen_model"]
    test = metrics["test"][chosen]
    c1, c2 = st.columns(2)
    c1.metric("Average miss", f'{test["log_loss"]:.2f}')
    c2.metric("Share of reviews called correctly", f'{test["accuracy"]:.0%}')
    st.plotly_chart(logloss_figure(metrics), width="stretch", config={"displayModeBar": False})
    st.caption(APPROACH_CAPTION)
    st.caption(trust_sentence(walk.get("prediction"), walk.get("metrics")))
    st.caption("Lower bars are closer to the reviews. The darkest bar is the model this demo uses.")
    st.markdown("**Technical details**")
    details = comparison_frame(metrics)
    st.dataframe(details, width="stretch", hide_index=True, height="content")
    if walk["backend"] == "synthetic":
        st.caption("The chart is the public-run check. The size call on this run is the practice fixture.")
    else:
        training = (walk.get("health") or {}).get("training_rows")
        st.caption(training_line(None if training is None else int(training)))


def _simulated(walk: dict) -> None:
    captions = simulation_captions(walk["experiment"], walk["hm"])
    st.plotly_chart(experiment_figure(walk["experiment"]), width="stretch", config={"displayModeBar": False})
    st.caption(captions[0])
    st.write(captions[1])
    st.plotly_chart(made_up_file_figure(walk["hm"]), width="stretch", config={"displayModeBar": False})
    st.caption(captions[2])
    st.dataframe(simulated_rows(walk), width="stretch", hide_index=True, height="content")
    _power_bi_links()


def _power_bi_links() -> None:
    settings = load_powerbi_settings()
    found = describe(settings, HttpxTransport() if settings.service_principal else None)
    st.caption(found["message"])
    for link in found.get("links") or []:
        url = str(link.get("url") or "")
        label = str(link.get("label") or "Link")
        if url.startswith("https://"):
            st.markdown(f"[{label}]({url})")


def _outcome(walk: dict) -> None:
    st.write(size_advice_text(displayed_size(walk.get("prediction"), walk.get("metrics"))))


_RENDER = {
    "reviews": _reviews,
    "size": _size,
    "call": _call,
    "similar": _similar,
    "quality": _quality,
    "simulated": _simulated,
    "outcome": _outcome,
}


def _guided(state: GuideState, backend: str) -> None:
    step = step_by_number(state.step)
    if step.id == "scenario":
        _banner(intro_banner(backend if backend == "synthetic" else "auto"))
        st.markdown(_stepper(step.number), unsafe_allow_html=True)
        _explain(step)
        _scenario(state)
        _prompts(state)
        _nav(state)
        return
    spinner = "Waking the free server (~1 min) and reading the public reviews…"
    if backend == "synthetic":
        spinner = "Loading the synthetic CI fixture…"
    elif backend == "public_artifact":
        spinner = "Loading the committed public-review artifact…"
    with st.spinner(spinner):
        walk = _walk(state, backend)
    _banner(walk["banner"])
    st.markdown(_stepper(step.number), unsafe_allow_html=True)
    _explain(step)
    _RENDER[step.id](walk)
    _prompts(state)
    _nav(state)


def _apply_explore_case(case_id: str) -> None:
    case = get_case(case_id)
    st.session_state.explore_category = case.category
    st.session_state.explore_size = float(case.size_index)
    st.session_state.explore_height = float(case.height_in)
    st.session_state.preset_id = case.id
    st.session_state.size_index = float(case.size_index)


def _explore(state: GuideState, backend: str) -> None:
    _banner(intro_banner(backend if backend == "synthetic" else "auto"))
    st.subheader("Free explore")
    st.caption("Same service as the tour. Type a size, or use a suggested prompt. One result at a time.")
    prompts = st.columns(3)
    suggested = (
        ("dress8", "Score a dress in size 8", "rivet_dress", "predict"),
        ("health", "What does the API health say?", None, "health"),
        ("limits", "Which numbers are blocked?", None, "limits"),
    )
    for column, (key, label, preset, view) in zip(prompts, suggested):
        with column:
            if st.button(label, key=f"explore-{key}"):
                if preset:
                    _apply_explore_case(preset)
                st.session_state.explore_view = view
                st.rerun()
    with st.form("explore-form"):
        st.text_input("Category", key="explore_category")
        st.number_input("Size", min_value=0.0, max_value=40.0, step=1.0, key="explore_size")
        st.number_input("Height (inches)", min_value=48.0, max_value=84.0, step=1.0, key="explore_height")
        submitted = st.form_submit_button("Score this size")
    if submitted:
        st.session_state.explore_view = "predict"
    view = st.session_state.explore_view
    category = str(st.session_state.explore_category).strip().lower() or "dress"
    case = get_case(state.preset_id)
    custom = replace(
        case,
        category=category,
        size_index=float(st.session_state.explore_size),
        height_in=float(st.session_state.explore_height),
        title=f"{category} size {float(st.session_state.explore_size):g}",
        id=f"explore-{category}",
        item_id=case.item_id,
    )
    if view == "predict":
        with st.spinner("Scoring…"):
            walk = load_walkthrough(
                custom,
                size_index=float(st.session_state.explore_size),
                backend=backend,
                api_base=configured_api_base(),
                timeout=_API_WAIT_SECONDS,
            )
        _call(walk)
        st.markdown("**Similar items for that size**")
        _similar(walk)
        if walk["backend"] == "api" and st.button("Record this demo view"):
            try:
                recorded = post_demo_event(walk["api_base"], custom, timeout=_API_WAIT_SECONDS)
                st.session_state.event_note = f"Accepted event {recorded.get('event_id')}. This is a demo event, not store traffic."
            except Exception as exc:
                st.session_state.event_note = redact(f"{type(exc).__name__}: {exc}")
        if st.session_state.event_note:
            st.caption(st.session_state.event_note)
    elif view == "health":
        with st.spinner("Reading health…"):
            walk = load_walkthrough(
                custom, backend=backend, api_base=configured_api_base(), timeout=_API_WAIT_SECONDS
            )
        health = walk["health"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Model loaded", str(health.get("model_loaded")))
        c2.metric("Reviews host", str(health.get("reviews_host")))
        c3.metric("Training rows", f'{int(health.get("training_rows") or 0):,}')
        st.caption(walk["banner"])
        st.caption("Health is summarized. The raw connection string is not on this page.")
    elif view == "limits":
        with st.spinner("Reading limits…"):
            walk = load_walkthrough(
                custom, backend=backend, api_base=configured_api_base(), timeout=_API_WAIT_SECONDS
            )
        for key in ("hm_public", "power_bi_publish", "retailer_extension", "synthetic_fallback"):
            st.markdown(f"**{key}.** {walk['limits'].get(key, '')}")
    back, _rest = st.columns(2)
    with back:
        if st.button("Back to the recommendation", key="explore-back"):
            _commit(reduce_nav(GuideState(state.step, state.preset_id, state.size_index, True), -1))


def _tour() -> TourState:
    return TourState(
        week=int(st.session_state.tour_week),
        shown=bool(st.session_state.tour_shown),
        session_id=str(st.session_state.tour_session),
        owner=bool(st.session_state.tour_owner),
        banner=str(st.session_state.tour_banner),
        banner_week=int(st.session_state.tour_banner_week),
        banner_action=str(st.session_state.tour_banner_action),
        busy=False,
        finished=bool(st.session_state.get("tour_finished", False)),
    )


def _put(state: TourState) -> None:
    st.session_state.pending_tour = state
    st.rerun()


def _load_tour() -> None:
    pending = st.session_state.pop("pending_tour", None)
    if pending is None:
        return
    st.session_state.tour_week = pending.week
    st.session_state.tour_shown = pending.shown
    st.session_state.tour_session = pending.session_id
    st.session_state.tour_owner = pending.owner
    st.session_state.tour_banner = pending.banner
    st.session_state.tour_banner_week = pending.banner_week
    st.session_state.tour_banner_action = pending.banner_action
    st.session_state.tour_busy = False
    st.session_state.tour_finished = pending.finished
    st.session_state.week_radio = f"Week {pending.week}. {week_by_number(pending.week).title}"


def _note_store():
    url = os.environ.get("FIT_FINDER_DATABASE_URL", "").strip()
    if not url:
        return None

    def connect():
        return connect_neon(url)

    from fit_finder.tour.notes import NeonNotes

    return NeonNotes(connect)


def _notes_api() -> HttpNotes:
    base = os.environ.get("FIT_FINDER_NOTES_API_URL", "").strip() or configured_api_base()
    return HttpNotes(base)


def _note_text(week_number: int, walk: dict) -> str:
    if week_number == 2:
        return size_advice_text(displayed_size(walk.get("prediction"), walk.get("metrics")))[:500]
    if week_number >= 3:
        shown = displayed_simulation(walk["experiment"], walk["hm"])
        return (
            f"Simulated return rate {shown['no_suggestion_percent']}% versus {shown['suggestion_percent']}%. "
            f"Illustrative ${shown['dollars']:,}."
        )[:500]
    return week_by_number(week_number).title


def _render_week(number: int, walk: dict, guide: GuideState) -> None:
    if number == 1:
        if walk.get("backend") == "synthetic":
            _banner(
                review_banner(
                    rows=int(walk["profile"]["rows"]),
                    notes_connected=False,
                    synthetic=True,
                )
            )
        st.subheader("The question")
        _scenario(guide)
        st.subheader("The reviews")
        _reviews(walk)
    elif number == 2:
        st.subheader("The size she is considering")
        _size(walk)
        st.subheader("The size call")
        _call(walk)
    elif number == 3:
        st.subheader("Similar items")
        _similar(walk)
        st.subheader("Was the model any good")
        _quality(walk)
    else:
        st.subheader("What is simulated")
        _simulated(walk)
        st.subheader("The recommendation")
        _outcome(walk)


def _save(state: TourState, week_number: int, walk: dict) -> None:
    if st.session_state.get("tour_write_lock"):
        return
    st.session_state.tour_write_lock = "save"
    st.session_state.tour_busy = True
    try:
        body = _note_text(week_number, walk)
        store = _note_store()
        if store is None:
            text = _notes_api().save(state.session_id, week_number, body).message
        else:
            from datetime import datetime, timezone

            store.ensure()
            writes = store.count_session(state.session_id)
            result = save_note(
                store,
                session_id=state.session_id,
                week=week_number,
                body=body,
                owner=state.owner,
                session_writes=writes,
                now=datetime.now(timezone.utc),
            )
            text = result.message
            if result.ok:
                st.session_state.tour_writes = int(st.session_state.tour_writes) + 1
    except Exception:
        text = "The note was not saved."
    finally:
        st.session_state.tour_busy = False
        st.session_state.tour_write_lock = ""
    _put(remember(state, action="save", text=text))


def _resolve(state: TourState) -> None:
    if st.session_state.get("tour_write_lock"):
        return
    st.session_state.tour_write_lock = "resolve"
    st.session_state.tour_busy = True
    try:
        store = _note_store()
        if store is None:
            text = _notes_api().resolve(state.session_id).message
        else:
            from datetime import datetime, timezone

            store.ensure()
            result = resolve_session(
                store,
                session_id=state.session_id,
                owner=state.owner,
                session_writes=int(st.session_state.tour_writes),
                now=datetime.now(timezone.utc),
            )
            text = result.message
    except Exception:
        text = "The notes from this visit were not closed."
    finally:
        st.session_state.tour_busy = False
        st.session_state.tour_write_lock = ""
    _put(remember(state, action="resolve", text=text))


def _scroll_top() -> None:
    if not st.session_state.pop("scroll_top", False):
        return
    st.html(
        "<script>var node=window.parent.document.querySelector('section.main');"
        "if(node){node.scrollTo(0,0);} window.parent.scrollTo(0,0);</script>",
        unsafe_allow_javascript=True,
    )


def _mark_scroll(state: TourState) -> None:
    st.session_state.scroll_top = True
    _put(state)


def _complete_show(state: TourState, backend: str) -> TourState:
    guide = GuideState()
    st.session_state.tour_pending_show = True
    try:
        with st.spinner(_loading(backend)):
            _walk(guide, backend)
        st.session_state.tour_pending_show = False
        st.session_state.tour_shown = True
        st.session_state.tour_busy = False
        return show_week(state)
    except Exception:
        st.session_state.tour_pending_show = False
        st.session_state.tour_busy = False
        return remember(state, action="show", text="That view did not load. Nothing was invented in its place.")


def _finish_screen(backend: str) -> None:
    st.progress(1.0)
    st.subheader("You finished the three weeks")
    guide = GuideState()
    with st.spinner(_loading(backend)):
        walk = _walk(guide, backend)
    st.write(size_advice_text(displayed_size(walk.get("prediction"), walk.get("metrics"))))
    st.write(dollar_line(walk["experiment"]["illustrative_dollars"]))
    if st.button("Start again", key="restart", type="primary"):
        st.session_state.tour_talk = {}
        st.session_state.tour_insights = {}
        st.session_state.tour_write_lock = ""
        _mark_scroll(restart(_tour()))


def _finding(week: int, walk: dict) -> None:
    cache = st.session_state.setdefault("tour_insights", {})
    if week not in cache:
        cache[week] = advise(week_facts(week, walk, revealed=True), revealed=True)
    reply = cache[week]
    st.markdown("**This week's finding**")
    st.write(reply.text)
    if reply.note:
        st.caption(reply.note)


def _talk(week: int, walk: dict, *, revealed: bool) -> None:
    st.subheader("Talk to the agent")
    st.caption("Ask about the shopper or the chart.")
    with st.form(f"talk-{week}", clear_on_submit=True):
        message = st.text_input("Your question", key=f"talk-text-{week}")
        submitted = st.form_submit_button("Ask the agent")
    if submitted and str(message or "").strip():
        st.session_state.tour_talk = {
            "week": week,
            "question": str(message).strip(),
            "reply": advise(
                week_facts(week, walk, revealed=revealed),
                str(message).strip(),
                revealed=revealed,
            ),
        }
        st.rerun()
    last = st.session_state.get("tour_talk") or {}
    if int(last.get("week") or 0) == week and last.get("reply") is not None:
        st.markdown("**You asked.** " + str(last.get("question") or ""))
        reply = last["reply"]
        st.write(reply.text)
        if reply.note:
            st.caption(reply.note)


def _week_page(backend: str) -> None:
    st.session_state.tour_busy = False
    st.session_state.tour_write_lock = ""
    state = _tour()
    if state.finished:
        _finish_screen(backend)
        return
    week = week_by_number(state.week)
    st.progress(state.week / len(WEEKS))
    st.caption(progress_caption(state.week, week.title, len(WEEKS)))
    st.write(week.intro)
    guide = GuideState()
    _week_flow(backend, state, guide)


def _approaches(walk: dict) -> None:
    metrics = walk["metrics"]
    for row in displayed_approaches(metrics):
        st.write(
            f"**{row['name']}** is {row['algorithm']}. "
            f"Average miss {row['average_miss']:.2f}. Called correctly {row['called_correctly']}%. "
            f"{row['why']}"
        )
    st.plotly_chart(logloss_figure(metrics), width="stretch", config={"displayModeBar": False})
    st.caption(
        "Held-out public reviews. Not simulated shoppers. "
        "Lower average miss is better. The darkest bar is the score this page uses."
    )
    st.dataframe(comparison_frame(metrics), width="stretch", hide_index=True, height="content")


def _size_holding(walk: dict) -> None:
    prediction = walk.get("prediction")
    if not prediction:
        st.write("The size call did not return.")
        return
    st.caption(
        "Chance the reviewer uses each word for the size she is holding. "
        "This is not a comparison of sizes, and it is not a return rate."
    )
    st.plotly_chart(probability_figure(prediction), width="stretch", config={"displayModeBar": False})
    st.write(size_advice_text(displayed_size(prediction, walk.get("metrics"))))


def _notes_log(session_id: str) -> None:
    st.markdown("**Notes from this visit**")
    st.caption(
        "Only this visit. Visitor notes older than seven days are deleted. "
        "Another visitor's notes are not listed."
    )
    store = _note_store()
    if store is None:
        found = _notes_api().log(session_id)
        if not found.ok:
            st.write(found.message or "The notes log did not load.")
            return
        rows = list(found.notes)
    else:
        try:
            store.ensure()
            rows = [
                {"week": note.week, "body": note.body, "closed": note.closed_at is not None}
                for note in store.list_session(session_id)
                if note.session_id == session_id
            ]
        except Exception:
            st.write("The notes log did not load.")
            return
    if not rows:
        st.write("No notes saved this visit.")
        return
    for row in rows:
        state_word = "Closed" if row["closed"] else "Open"
        st.write(f"Week {int(row['week'])}. {row['body']} ({state_word})")


def _visible_week(number: int, walk: dict, guide: GuideState, session_id: str) -> None:
    if number == 1:
        _render_week(1, walk, guide)
        return
    if number == 2:
        st.subheader("Similar items")
        rows = walk.get("recommendations") or []
        if rows:
            st.plotly_chart(review_count_figure(rows), width="stretch", config={"displayModeBar": False})
            st.caption("The bars count reviews for each similar item. They are not the share who said the item fit.")
            st.dataframe(item_rows(rows), width="stretch", hide_index=True)
        else:
            st.write("No similar items came back for this category.")
        st.subheader("Was the model any good")
        _approaches(walk)
        st.subheader("The size she is holding")
        _size_holding(walk)
        return
    st.subheader("What is simulated")
    _simulated(walk)
    st.subheader("The recommendation")
    st.write(size_advice_text(displayed_size(walk.get("prediction"), walk.get("metrics"))))
    _notes_log(session_id)


def _week_flow(backend: str, state: TourState, guide: GuideState) -> None:
    """Charts first. Show me reveals the finding. The size decision is already on the page."""
    with st.spinner(_loading(backend)):
        walk = _walk(guide, backend)
    _visible_week(state.week, walk, guide, state.session_id)
    _talk(state.week, walk, revealed=state.shown)
    locked = bool(st.session_state.get("tour_write_lock"))
    if state.shown:
        _finding(state.week, walk)
        if st.button("Save this week's note", key="save-note", disabled=locked):
            _save(state, state.week, walk)
        if banner_text(state) and state.banner_action == "save":
            st.write(state.banner)
    if state.week < last_week():
        show, forward = st.columns(2)
        with show:
            if st.button(
                "Show me",
                key="show-me",
                type="primary" if not state.shown else "secondary",
                disabled=state.shown,
            ):
                _put(show_week(state))
        with forward:
            if st.button(
                "Next",
                key=PRIMARY_KEY,
                type="primary" if state.shown else "secondary",
                disabled=not state.shown,
            ):
                if state.shown:
                    _mark_scroll(next_week(state))
        return
    if st.button("Show me", key="show-me", type="primary" if not state.shown else "secondary", disabled=state.shown):
        _put(show_week(state))
    if st.button("Resolve", key="resolve", disabled=locked):
        _resolve(state)
    if banner_text(state) and state.banner_action == "resolve":
        st.write(state.banner)
    back, done = st.columns(2)
    with back:
        if st.button("Back", key="tour-back"):
            _mark_scroll(go_week(state, state.week - 1))
    with done:
        if st.button("Finish", key="finish", type="primary", disabled=not state.shown):
            if state.shown:
                _mark_scroll(finish(state))


def main() -> None:
    apply_streamlit_secrets()
    st.set_page_config(page_title="fit-finder", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(accent_css(), unsafe_allow_html=True)
    st.markdown(_STYLE, unsafe_allow_html=True)
    _init()
    if not st.session_state.tour_session:
        st.session_state.tour_session = fresh_session_id()
    _load_tour()
    st.session_state.tour_busy = False
    _scroll_top()
    backend = selected_backend()
    st.title("fit-finder")
    st.caption("Three weeks. One size decision. Public reviews, then a recommendation.")
    _week_page(backend)


if __name__ == "__main__":
    main()
