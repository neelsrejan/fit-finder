# Week 1 agent logic trace

The guided page is `app/streamlit_app.py`. Week 1 shows the shopper card and the review chart on first load. The blue notice appears only for the practice set. Saved public reviews and the live server do not get that notice. Show me reveals the finding and the note. The agent box sits under the chart.

## Secrets and the model switch

`main` (`app/streamlit_app.py`) calls `apply_streamlit_secrets` before the page renders. That copies `GROQ_API_KEY`, `GROQ_MODEL`, and `LLM_BACKEND` from Streamlit secrets into the environment when the environment does not already have them. The function does not print the values.

`hosted_model_on` (`src/fit_finder/tour/agent.py`) is the switch. It is on when `GROQ_API_KEY` is non-empty and `LLM_BACKEND` is not `deterministic`, `off`, or `none`. An empty backend with a key uses Groq. The default model is `qwen/qwen3.8-27b`. `llama-3.1-8b-instant` was shut down on Groq's free tier on 2026-08-16, so a saved key pointed at that id now gets a 404. A retired id is replaced with the default. A failed call names the exception class or HTTP status in the note. CI leaves the key unset, so the page reads the chart instead of calling the network.

The live sentence "The hosted model is not connected, so this is the saved wording." was that no-key path. The key was not in the app secrets until it was saved. `advise` never called Groq, and the reply ignored the question and the fit bars.

## Context

`week_facts` builds the context from the walk. For week 1 it includes the review total, shopper count, item count, source split with the names on the page, the shopper card (title, category, size on the page, height, price), and one chart record. It also stores reviews per shopper, rounded to hundredths, and reviews minus shoppers. The chart title is "Reviews by the word the shopper used". The categories are fit, small, and large. The counts are the bar heights. The y-axis is the number of reviews. A claim such as "more reviews than customers" is answered from those metrics. The prompt tells the model to judge the claim first.

Week 1 does not include the size call, the test miss, or the illustration dollars, before or after Show me. Those stay on later weeks.

## Reply

`advise` sends that context and the visitor's question to Groq. The prompt tells the model the bars are counts, not a chance of a good fit.

`numbers_match` rejects any digit that is not in the context. Week 1 also stores each bar's share of the review total, rounded to the nearest percent, and the rounded ratio of one bar to another. Those figures are allowed, so the reply can say fit is 72% of the reviews. A worded share (`two out of three`, a half) is still dropped. A percent that is not one of those shares is dropped, including a share written as a chance the dress fits. `You would save $128.` and `four thousand dollars` are still dropped. A sentence that only says the chart does not show savings is kept. `The dress on the page costs $128.` stays. A sentence is kept or dropped whole. A decimal point between digits is not a sentence end. A share percent used as a count, such as "72 reviews" or "72 out of 100", is dropped. A sentence with an unclosed quote is dropped, so the reply does not keep a dangling quote. The note says a sentence was left out because of a number that is not on the chart, or because it was cut off. A Groq 413 or 429 is busy, with no second try. Week 3 drops a live sentence that quotes one of its figures without calling it simulated, illustrative, or a made-up file, and a sentence that treats that figure as real savings. The only percent expanded from a fraction is a confidence such as 0.78.

With no key, the reply quotes the same chart counts and the note says the hosted model is not connected. A question that asks for the size call before Show me is told that call stays behind Show me, and the reply still quotes the chart.

`_talk` passes `revealed=state.shown`. `_finding` runs only after Show me and calls `advise` with `revealed=True`.

Weeks 2 and 3 use the same order. Each week's chart and table are on the first load. The agent sits under them and receives only that week's bars. The size recommendation is added after Show me. Week 1 still omits the size call, the miss, and the illustration dollars.
