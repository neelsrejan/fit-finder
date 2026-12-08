"""Page chrome with no Streamlit import.

White on #0B3A5B is about 10:1. #1C2830 on #F7F5F2 is about 14:1.
Both clear WCAG AA for body and caption text.
"""

from __future__ import annotations

BANNER_BG = "#0B3A5B"
BANNER_FG = "#FFFFFF"
PAGE_BG = "#F7F5F2"
INK = "#1C2830"
ACCENT = "#0B3A5B"

PRIMARY_KEY = "week-next"


def progress_caption(week: int, title: str, total: int) -> str:
    return f"Week {int(week)} of {int(total)}. {title}."


def accent_css() -> str:
    return f"""
<style>
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapseButton"],
[data-testid="stExpandSidebarButton"],
button[title="Expand sidebar"],
button[title="Collapse sidebar"] {{
  display: none !important;
  visibility: hidden !important;
  width: 0 !important;
  min-width: 0 !important;
  height: 0 !important;
  pointer-events: none !important;
}}
[data-testid="stAppViewContainer"] {{
  margin-left: 0 !important;
}}
.block-container {{
  padding-top: 1.2rem !important;
  padding-bottom: 5rem !important;
  max-width: 980px;
}}
button[kind="primary"],
button[kind="primary"]:hover,
button[kind="primary"]:focus,
button[kind="primary"]:active,
button[kind="primary"]:disabled,
[data-testid="stFormSubmitButton"] button,
[data-testid="stFormSubmitButton"] button:hover,
[data-testid="stFormSubmitButton"] button:focus,
[data-testid="stFormSubmitButton"] button:disabled,
[data-testid="stDownloadButton"] button[kind="primary"],
[data-testid="stLinkButton"] a,
[data-testid="stLinkButton"] a:hover,
[data-testid="stLinkButton"] a:focus {{
  background: {ACCENT} !important;
  background-color: {ACCENT} !important;
  color: {BANNER_FG} !important;
  border-color: {ACCENT} !important;
  opacity: 1 !important;
}}
button[kind="primary"] p,
button[kind="primary"] span,
button[kind="primary"]:disabled p,
[data-testid="stFormSubmitButton"] button p,
[data-testid="stFormSubmitButton"] button span,
[data-testid="stLinkButton"] a p,
[data-testid="stLinkButton"] a span {{
  color: {BANNER_FG} !important;
}}
button[kind="secondary"],
div[class*="st-key-save-note"] button,
div[class*="st-key-resolve"] button,
div[class*="st-key-jump-"] button {{
  border: 2px solid {ACCENT} !important;
  color: {ACCENT} !important;
  background: #FFFFFF !important;
  font-weight: 650 !important;
}}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p,
[data-testid="stCaptionContainer"] span,
.stCaption, .stCaption p, .stCaption span {{
  color: {INK} !important;
  font-size: 1.05rem !important;
  line-height: 1.5 !important;
  opacity: 1 !important;
}}
.banner {{
  background: {BANNER_BG};
  color: {BANNER_FG};
  padding: 0.75rem 1rem;
  border-radius: 6px;
  font-size: 1.05rem;
  line-height: 1.45;
  margin-bottom: 0.8rem;
}}
</style>
"""
