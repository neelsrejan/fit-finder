# ADR 0001: Visitor notes are Neon rows

## Status

Accepted. The plan names Render, Neon, and Power BI. It does not name a work tracker.

## Decision

The tour does not create tickets. A visitor save inserts one row in `tour_notes`. The session id is a random token. An empty id is replaced, so two visitors do not share one id. Saves stop at 8 per session and keep the last 8 of the daily 40 for close-out. Resolve closes this session's rows and does not read the daily count. An owner passcode is compared as a SHA-256 digest. A match sets the session id to `owner-...` and does not list visitor rows. Cleanup deletes visitor rows older than 7 days, skips `owner-seed` and the four seed ids, and aborts above 200 deletes. It does not touch `reviews`. A Sunday Action runs that command. The page does not.

Power BI is called only when the four service-principal secrets are set. Otherwise week 3 links the extracts and the build guide and says a free license cannot publish.
