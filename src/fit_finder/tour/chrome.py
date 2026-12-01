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


def progress_caption(week: int, title: str) -> str:
    return f"Week {int(week)} of 4. {title}."


def accent_css() -> str:
    return f"""
<style>
.block-container {{
  padding-top: 1.2rem !important;
  padding-bottom: 5rem !important;
  max-width: 980px;
}}
div[class*="st-key-{PRIMARY_KEY}"] button {{
  background: {ACCENT} !important;
  color: {BANNER_FG} !important;
  border: 2px solid {ACCENT} !important;
  font-weight: 650 !important;
}}
button[kind="secondary"],
div[class*="st-key-show-me"] button,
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
