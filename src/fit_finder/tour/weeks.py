"""Week order for the hiring-manager tour.

Three weeks. Week 1 is the shopper and the reviews. Week 2 is the three
scores and the size decision. Week 3 is the simulated figures and this
visit's notes. A banner belongs to the week and the action that produced
it. Moving to another week drops it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Week:
    number: int
    id: str
    title: str
    intro: str
    show_label: str
    sections: tuple[str, ...]
    gloss: tuple[tuple[str, str], ...]


WEEKS: tuple[Week, ...] = (
    Week(
        number=1,
        id="reviews",
        title="The shopper and the reviews",
        intro=(
            "A shopper is holding one dress. This week shows who she is, "
            "and the public reviews the size call was trained on."
        ),
        show_label="Show me",
        sections=("The question", "The reviews"),
        gloss=(
            ("Fit", "The word the reviewer used. It is not a return."),
            ("Public reviews", "The reviews the size suggestion was learned from."),
        ),
    ),
    Week(
        number=2,
        id="trust",
        title="What to trust",
        intro=(
            "This week names three ways to score the word a reviewer used, "
            "then says whether her size should change."
        ),
        show_label="Show me",
        sections=("Similar items", "Was the model any good", "The size she is holding"),
        gloss=(
            ("Average miss", "How far the chances were from the word the reviewer used. Lower is better."),
            ("Fit rate", "The share of public reviews that said fit. It is not a proxy return rate (bad-fit reviews: small or large)."),
        ),
    ),
    Week(
        number=3,
        id="close",
        title="The recommendation",
        intro=(
            "This week labels the simulated shoppers, the illustrative dollars, "
            "and the made-up purchase file, and it keeps this visit's notes."
        ),
        show_label="Show me",
        sections=("What is simulated", "The recommendation", "Notes from this visit"),
        gloss=(
            ("Simulated", "Made up shoppers, labeled as such. Not store traffic."),
            ("Resolve", "Marks this visit's notes closed. It does not delete the public reviews."),
        ),
    ),
)

_BY_NUMBER = {week.number: week for week in WEEKS}


def last_week() -> int:
    return WEEKS[-1].number


def week_by_number(number: int) -> Week:
    return _BY_NUMBER[int(number)]


@dataclass(frozen=True)
class TourState:
    week: int = 1
    shown: bool = False
    session_id: str = ""
    owner: bool = False
    banner: str = ""
    banner_week: int = 0
    banner_action: str = ""
    busy: bool = False
    finished: bool = False


def banner_text(state: TourState) -> str:
    """Empty when the banner was produced on another week."""
    if state.banner_week != state.week:
        return ""
    return state.banner


def remember(state: TourState, *, action: str, text: str) -> TourState:
    return replace(state, banner=text, banner_week=state.week, banner_action=action, busy=False)


def show_week(state: TourState) -> TourState:
    return replace(state, shown=True, busy=False)


def go_week(state: TourState, number: int, *, keep_shown: bool = False) -> TourState:
    last = last_week()
    number = 1 if number < 1 else last if number > last else number
    if number == state.week:
        return replace(state, busy=False)
    return TourState(
        week=number,
        shown=state.shown if keep_shown else False,
        session_id=state.session_id,
        owner=state.owner,
        busy=False,
    )


def next_week(state: TourState) -> TourState:
    if state.week >= last_week():
        return replace(state, busy=False)
    return go_week(state, state.week + 1)


def finish(state: TourState) -> TourState:
    return replace(state, finished=True, busy=False, banner="", banner_week=0, banner_action="")


def restart(state: TourState) -> TourState:
    return TourState(session_id=state.session_id, owner=state.owner)
