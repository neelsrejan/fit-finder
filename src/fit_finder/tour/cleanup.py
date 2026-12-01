"""Delete visitor tour notes older than 7 days.

Owner seed rows are not in the query and are refused again at delete time.
The command aborts when more than the bound would be deleted. The public
review table is not touched.
"""

from __future__ import annotations

import json
import os
from typing import Any

from fit_finder.tour.notes import NeonNotes, run_cleanup


def _connect() -> Any:
    import psycopg

    url = os.environ.get("FIT_FINDER_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("missing")
    return psycopg.connect(url)


def main() -> int:
    if not os.environ.get("FIT_FINDER_DATABASE_URL", "").strip():
        print(json.dumps({"ok": True, "skipped": "FIT_FINDER_DATABASE_URL is not set"}))
        return 0
    try:
        store = NeonNotes(_connect)
        store.ensure()
        result = run_cleanup(store)
    except Exception:
        print(json.dumps({"ok": False, "message": "Neon did not finish cleanup."}))
        return 1
    print(json.dumps({"ok": result.get("ok"), "action": result.get("action"), "count": result.get("count", 0)}))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
