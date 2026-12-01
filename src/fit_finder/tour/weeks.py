"""Week order for the hiring-manager tour.

Four weeks. Each week keeps the analysis steps it groups. A banner belongs
to the week and the action that produced it. Moving to another week drops it.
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
        show_label="Show me the reviews",
        sections=("The question", "The reviews"),
        gloss=(
            ("Fit", "The word the reviewer used. It is not a return."),
            ("Public reviews", "The training table for the size call, read through the API."),
        ),
    ),
    Week(
        number=2,
        id="call",
        title="The size call",
        intro=(
            "This week sends the size she is already considering, "
            "then reads the three chances the model gives back."
        ),
        show_label="Show me the size call",
        sections=("The size she is considering", "The size call"),
        gloss=(
            ("Confidence", "The chance the model gives to the word it picked."),
            ("Nearby size", "A size next to the one she is holding. The call may suggest it for her height and weight."),
        ),
    ),
    Week(
        number=3,
        id="trust",
        title="What to trust",
        intro=(
            "This week lists other items in the same category, "
            "then shows whether the model beat a simple rule."
        ),
        show_label="Show me what to trust",
        sections=("Similar items", "Was the model any good"),
        gloss=(
            ("Fit rate", "The share of public reviews that said fit. It is not a return rate."),
            ("Average miss", "How far the chances were from the word the reviewer used. Lower is better."),
        ),
    ),
    Week(
        number=4,
        id="close",
        title="The recommendation",
        intro=(
            "This week separates the simulated shopper experiment from the public reviews, "
            "states the size to show her, and closes the notes from this visit."
        ),
        show_label="Show me the recommendation",
        sections=("What is simulated", "The recommendation"),
        gloss=(
            ("Simulated", "Made up shoppers, labeled as such. Not store traffic."),
            ("Resolve", "Marks this visit's notes closed. It does not delete the public reviews."),
        ),
    ),
)

_BY_NUMBER = {week.number: week for week in WEEKS}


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


def go_week(state: TourState, number: int) -> TourState:
    number = 1 if number < 1 else 4 if number > 4 else number
    if number == state.week:
        return replace(state, busy=False)
    return TourState(
        week=number,
        shown=False,
        session_id=state.session_id,
        owner=state.owner,
        busy=False,
    )


def next_week(state: TourState) -> TourState:
    if state.week >= 4:
        return replace(state, busy=False)
    return go_week(state, state.week + 1)


def finish(state: TourState) -> TourState:
    return replace(state, finished=True, busy=False, banner="", banner_week=0, banner_action="")


def restart(state: TourState) -> TourState:
    return TourState(session_id=state.session_id, owner=state.owner)
