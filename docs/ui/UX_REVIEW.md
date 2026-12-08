# UX review

Bar: a hiring manager can finish the three-week tour without learning the project vocabulary. One filled button moves the story. Save, Show me, and Resolve are outlined.

## Before

The page was eight steps with Next, Back, a step list, and a Free explore toggle. Suggested prompts sat beside Next, so more than one button looked like the way forward. Jargon such as log loss appeared as the chart title with no plain sentence beside the number. A banner from one step could still be the page banner after the reader moved on, because the source banner was the data banner and did not name the step that produced an action result.

## After

| Issue | Fix | File |
|---|---|---|
| Eight steps, and the reader had to invent which button moved the story | Three weeks. Progress bar. One filled Next button. Show me is outlined. Notes go through the Render API | `app/streamlit_app.py`, `src/fit_finder/tour/weeks.py`, `src/fit_finder/tour/chrome.py` |
| Caption text used Streamlit's faded default | Caption color is `#1C2830` on `#F7F5F2`, and the banner is white on `#0B3A5B` | `src/fit_finder/tour/chrome.py` |
| Log loss could be read as a label instead of a number | The number stays `0.6925`. The gloss is the next sentence | `src/fit_finder/tour/gloss.py` |
| A save or passcode message could still show on the next week | The banner stores its week. Another week reads it as empty | `src/fit_finder/tour/weeks.py` |
| Long weeks had no contents list | "On this page" lists the section headings | `app/streamlit_app.py` |
| Spinners said nothing specific | The spinner says which week is loading | `app/streamlit_app.py` |
| Owner passcode competed with the story | It sits in a sidebar expander | `app/streamlit_app.py` |

Theme tokens stay in `.streamlit/config.toml`. `chrome.py` has no Streamlit import.
