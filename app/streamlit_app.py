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
    fit_rate_figure,
    logloss_figure,
    probability_figure,
    recommendation_frame,
    request_frame,
    simulated_table,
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
from fit_finder.tour.chrome import PRIMARY_KEY, accent_css, progress_caption
from fit_finder.tour.gloss import beside
from fit_finder.tour.notes import (
    connect_neon,
    fresh_session_id,
    passcode_decision,
    resolve_session,
    save_note,
)
from fit_finder.tour.powerbi import HttpxTransport, describe, load_powerbi_settings
from fit_finder.tour.weeks import WEEKS, TourState, banner_text, go_week, next_week, remember, show_week, week_by_number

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
def _cached_walk(preset_id: str, size_key: str, backend: str, api_base: str) -> dict:
    case = get_case(preset_id)
    size = None if size_key == "" else float(size_key)
    return load_walkthrough(case, size_index=size, backend=backend, api_base=api_base)


def _walk(state: GuideState, backend: str) -> dict:
    api_base = configured_api_base()
    size_key = "" if state.size_index is None else str(state.size_index)
    return _cached_walk(state.preset_id, size_key, backend, api_base)


def _sidebar() -> None:
    with st.sidebar:
        st.header("Walkthrough")
        st.caption("Next and Back keep the order. The list jumps. Free explore is for your own size.")
        st.toggle("Free explore", key="explore")
        labels = _labels()
        picked = st.radio("Step", labels, key="step_radio", label_visibility="collapsed")
        number = labels.index(picked) + 1
        if number != int(st.session_state.step):
            st.session_state.pending_state = {
                "step": number,
                "preset_id": st.session_state.preset_id,
                "size_index": st.session_state.size_index,
                "explore": False,
            }
            st.rerun()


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
    c4.metric("Fixture price", f"${case.price:.0f}")
    st.caption(
        "Real, later in the tour: the public reviews, the held-out scores, and the size call. "
        "Simulated, and labeled when you get there: shopper sessions, the experiment, and the dollars. "
        "The H&M file is not in this demo."
    )


def _reviews(walk: dict) -> None:
    profile = walk["profile"]
    host = profile.get("reviews_host")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Reviews", f'{int(profile["rows"]):,}')
    c2.metric("Shoppers", f'{int(profile.get("users") or 0):,}')
    c3.metric("Items", f'{int(profile.get("items") or 0):,}')
    if host == "neon" and profile.get("hosted_rows") is not None:
        c4.metric("Neon rows", f'{int(profile["hosted_rows"]):,}')
    else:
        c4.metric("Where", str(host))
    st.plotly_chart(fit_mix_figure(profile), width="stretch", config={"displayModeBar": False})
    sources = profile.get("by_source") or {}
    if sources:
        bits = ", ".join(f"{name} {int(count):,}" for name, count in sources.items())
        st.caption(f"Sources: {bits}. Review text is not stored.")
    if walk.get("waking"):
        st.info("The free server did not answer. This is the committed public file, the same training table the API serves when it is awake.")
        if walk.get("api_error"):
            st.caption(redact(str(walk["api_error"])))


def _size(walk: dict) -> None:
    st.dataframe(request_frame(walk["request"]), width="stretch", hide_index=True)
    st.caption("That is the body of the size call. Price and color are not in it.")


def _call(walk: dict) -> None:
    if walk.get("call_error") and walk.get("prediction") is None:
        st.error("The size call did not return. Nothing on this step was invented as a prediction.")
        st.caption(redact(str(walk["call_error"])))
        return
    prediction = walk["prediction"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Looks", prediction["fit_class"])
    c2.metric("Confidence", f'{prediction["confidence"]:.0%}')
    c3.metric("Size she is holding", f'{float(prediction["ordered_size"]):g}')
    c4.metric("Suggested size", f'{float(prediction["recommended_size"]):g}')
    st.plotly_chart(probability_figure(prediction), width="stretch", config={"displayModeBar": False})
    st.caption(prediction["size_note"])
    st.caption(
        f"Model `{prediction['model']}`. Calibrated: {prediction['calibrated']}. "
        f"{history_plain(str(prediction.get('history') or ''))}"
    )


def _similar(walk: dict) -> None:
    rows = walk["recommendations"]
    if not rows:
        st.info("No catalog rows for this category.")
        if walk.get("call_error"):
            st.caption(redact(str(walk["call_error"])))
        return
    st.plotly_chart(fit_rate_figure(rows), width="stretch", config={"displayModeBar": False})
    st.dataframe(recommendation_frame(rows), width="stretch", hide_index=True)
    if walk.get("recommend_note"):
        st.caption(walk["recommend_note"])


def _quality(walk: dict) -> None:
    metrics = walk["metrics"]
    chosen = metrics["chosen_model"]
    test = metrics["test"][chosen]
    c1, c2, c3 = st.columns(3)
    c1.metric("Chosen model", chosen)
    c2.metric("Test log loss", f'{test["log_loss"]:.4f}')
    c3.metric("Test accuracy", f'{test["accuracy"]:.4f}')
    st.plotly_chart(logloss_figure(metrics), width="stretch", config={"displayModeBar": False})
    st.dataframe(comparison_frame(metrics), width="stretch", hide_index=True)
    st.caption(
        f"Directional accuracy {metrics['directional_accuracy']:.4f} versus "
        f"{metrics['most_common_size_directional_accuracy']:.4f} for the most-common-fit-size rule. "
        "The nudge lost. The class model is still the one selected, because the selection rule is log loss."
    )
    if walk["backend"] == "synthetic":
        st.caption("The chart is the committed public-run metrics. It is not a score of the synthetic fixture. The size call on this backend is the synthetic majority class.")
    else:
        training = (walk.get("health") or {}).get("training_rows")
        st.caption(f"Held-out on the public reviews. Training rows on this view: {training}. Content-ranker hit rate @10 is {walk['recommender']['hit_rate']:.4f}.")


def _simulated(walk: dict) -> None:
    st.plotly_chart(experiment_figure(walk["experiment"]), width="stretch", config={"displayModeBar": False})
    st.caption(
        f"SIMULATED. Not store traffic. {int(walk['experiment']['n_shoppers']):,} shoppers, seed {walk['experiment']['seed']}. "
        f"Sample size per arm for a 2 point drop: {int(walk['experiment']['sample_size_per_arm_for_2pp']):,}."
    )
    st.dataframe(simulated_table(walk), width="stretch", hide_index=True)
    st.caption(walk["hm"].get("note") or walk["hm"].get("blocked"))
    st.caption(walk["limits"].get("power_bi_publish", ""))
    links = walk["links"]
    st.markdown(
        f"Power BI note: [{links['power_bi']}]({links['power_bi']}). "
        f"Extracts: [{links['extracts']}]({links['extracts']})."
    )


def _outcome(walk: dict) -> None:
    prediction = walk.get("prediction") or {}
    c1, c2, c3 = st.columns(3)
    if prediction:
        c1.metric("Show her", f'{float(prediction["recommended_size"]):g}')
        c2.metric("Ordered size looks", str(prediction["fit_class"]))
        c3.metric("Confidence", f'{prediction["confidence"]:.0%}')
    else:
        c1.metric("Show her", "—")
    for line in walk["outcome"]:
        st.write(line)
    links = walk["links"]
    st.caption("The fixture page the extension reads, the API, and the learning site stay available.")
    st.markdown(
        f"[Demo fixture]({links['demo_page']}) · "
        f"[API docs]({links['api_docs']}) · "
        f"[Health]({links['api_health']}) · "
        f"[Learning site]({links['learning_site']}) · "
        f"[Repository]({links['repo']})"
    )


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
            )
        _call(walk)
        st.markdown("**Similar items for that size**")
        _similar(walk)
        if walk["backend"] == "api" and st.button("Record this demo view"):
            try:
                recorded = post_demo_event(walk["api_base"], custom)
                st.session_state.event_note = f"Accepted event {recorded.get('event_id')}. This is a demo event, not store traffic."
            except Exception as exc:
                st.session_state.event_note = redact(f"{type(exc).__name__}: {exc}")
        if st.session_state.event_note:
            st.caption(st.session_state.event_note)
    elif view == "health":
        with st.spinner("Reading health…"):
            walk = load_walkthrough(custom, backend=backend, api_base=configured_api_base())
        health = walk["health"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Model loaded", str(health.get("model_loaded")))
        c2.metric("Reviews host", str(health.get("reviews_host")))
        c3.metric("Training rows", f'{int(health.get("training_rows") or 0):,}')
        st.caption(walk["banner"])
        st.caption("Health is summarized. The raw connection string is not on this page.")
    elif view == "limits":
        with st.spinner("Reading limits…"):
            walk = load_walkthrough(custom, backend=backend, api_base=configured_api_base())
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
        busy=bool(st.session_state.tour_busy),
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
    st.session_state.week_radio = f"Week {pending.week}. {week_by_number(pending.week).title}"


def _note_store():
    url = os.environ.get("FIT_FINDER_DATABASE_URL", "").strip()
    if not url:
        return None

    def connect():
        return connect_neon(url)

    from fit_finder.tour.notes import NeonNotes

    return NeonNotes(connect)


def _render_week(number: int, walk: dict, guide: GuideState) -> None:
    if number == 1:
        st.subheader("The question")
        _scenario(guide)
        st.subheader("The reviews")
        _reviews(walk)
    elif number == 2:
        st.subheader("The size she is considering")
        _size(walk)
        st.subheader("The size call")
        _call(walk)
        loss = walk["metrics"]["test"][walk["metrics"]["chosen_model"]]["log_loss"]
        number_text, gloss = beside(f"{loss:.4f}", "How far the probabilities were from the true word. Lower is better.")
        st.caption(f"Held-out log loss {number_text}. {gloss}")
    elif number == 3:
        st.subheader("Similar items")
        _similar(walk)
        st.subheader("Was the model any good")
        _quality(walk)
    else:
        st.subheader("What is simulated")
        _simulated(walk)
        power = describe(load_powerbi_settings(), HttpxTransport())
        st.write(power["message"])
        for link in power["links"]:
            st.markdown(f"- [{link['label']}]({link['url']})")
        st.subheader("The recommendation")
        _outcome(walk)


def _save(state: TourState, week_number: int) -> None:
    st.session_state.tour_busy = True
    try:
        store = _note_store()
        if store is None:
            text = "Neon is not configured on this app. The Render API still serves the public reviews."
        else:
            from datetime import datetime, timezone

            store.ensure()
            result = save_note(
                store,
                session_id=state.session_id,
                week=week_number,
                body=week_by_number(week_number).title,
                owner=state.owner,
                session_writes=int(st.session_state.tour_writes),
                now=datetime.now(timezone.utc),
            )
            text = result.message
            if result.ok:
                st.session_state.tour_writes = int(st.session_state.tour_writes) + 1
    except Exception:
        text = "Neon did not accept that note."
    finally:
        st.session_state.tour_busy = False
    _put(remember(state, action="save", text=text))


def _resolve(state: TourState) -> None:
    st.session_state.tour_busy = True
    try:
        store = _note_store()
        if store is None:
            text = "Neon is not configured on this app, so there are no notes to close."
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
        text = "Neon did not close the notes from this visit."
    finally:
        st.session_state.tour_busy = False
    _put(remember(state, action="resolve", text=text))


def _week_page(backend: str) -> None:
    state = _tour()
    week = week_by_number(state.week)
    st.progress(state.week / 4)
    st.caption(progress_caption(state.week, week.title))
    st.write(week.intro)
    st.markdown("**On this page**")
    for name in week.sections:
        st.markdown(f"- {name}")
    for term, meaning in week.gloss:
        st.caption(f"{term}. {meaning}")
    notice = banner_text(state)
    if notice:
        st.info(notice)
    guide = GuideState()
    if st.button(week.show_label, key="show-me", disabled=state.busy):
        st.session_state.tour_busy = True
        try:
            with st.spinner(f"Loading week {state.week}…"):
                _walk(guide, backend)
            nxt = show_week(state)
        except Exception:
            nxt = remember(state, action="show", text="That view did not load. Nothing was invented in its place.")
        finally:
            st.session_state.tour_busy = False
        _put(nxt)
    if state.shown:
        with st.spinner(f"Loading week {state.week}…"):
            walk = _walk(guide, backend)
        if walk.get("banner"):
            _banner(walk["banner"])
        _render_week(state.week, walk, guide)
        api = configured_api_base()
        st.caption("Live links")
        st.markdown(
            f"- [Render health]({api}/health)\n"
            f"- [API docs]({api}/docs)\n"
            f"- [Demo fixture](https://neelsrejan.github.io/fit-finder/demo/)"
        )
    if st.button("Save this week's note", key="save-note", disabled=state.busy):
        _save(state, state.week)
    if state.week < 4:
        if st.button("Next", key=PRIMARY_KEY, type="primary", disabled=state.busy):
            _put(next_week(state))
    else:
        if st.button("Resolve", key="resolve", disabled=state.busy):
            _resolve(state)
    with st.sidebar:
        st.header("Weeks")
        labels = [f"Week {item.number}. {item.title}" for item in WEEKS]
        st.session_state.setdefault("week_radio", labels[state.week - 1])
        picked = st.radio("Week", labels, key="week_radio", label_visibility="collapsed")
        number = labels.index(picked) + 1
        if number != state.week:
            _put(go_week(state, number))
        with st.expander("Owner"):
            entered = st.text_input("Passcode", type="password", key="owner-pass")
            if st.button("Mark this visit as the owner", key="owner-mark"):
                expected = os.environ.get("FIT_FINDER_OWNER_PASSCODE", "")
                ok, attempts, message = passcode_decision(
                    entered,
                    expected,
                    int(st.session_state.tour_pass_attempts),
                )
                st.session_state.tour_pass_attempts = attempts
                if ok:
                    owner_state = TourState(
                        week=state.week,
                        shown=state.shown,
                        session_id=state.session_id if state.session_id.startswith("owner-") else f"owner-{state.session_id}",
                        owner=True,
                        banner="This visit can write owner notes. Visitor notes stay untouched.",
                        banner_week=state.week,
                        banner_action="owner",
                    )
                    _put(owner_state)
                else:
                    _put(remember(state, action="owner", text=message))


def main() -> None:
    apply_streamlit_secrets()
    st.set_page_config(page_title="fit-finder", layout="wide")
    st.markdown(accent_css(), unsafe_allow_html=True)
    st.markdown(_STYLE, unsafe_allow_html=True)
    _init()
    if not st.session_state.tour_session:
        st.session_state.tour_session = fresh_session_id()
    _load_tour()
    backend = selected_backend()
    st.title("fit-finder")
    st.caption("Four weeks. One size decision. Public reviews, then a recommendation.")
    _week_page(backend)


if __name__ == "__main__":
    main()
