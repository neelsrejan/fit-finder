"""Visitor notes in Neon.

The plan names no work tracker. A note row is the visitor artifact.
Owner seed rows and the public review table are never deleted.
Resolve closes this session's notes and does not spend the daily budget.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

OWNER_SEED_SESSION = "owner-seed"
OWNER_SEED_IDS = frozenset(
    {
        "seed-fit-rate",
        "seed-size-call",
        "seed-similar",
        "seed-close",
    }
)
SESSION_NOTE_LIMIT = 8
DAILY_NOTE_LIMIT = 40
CLOSE_RESERVE = 8
CLEANUP_MAX_DELETE = 200
CLEANUP_AGE = timedelta(days=7)
CONNECT_TIMEOUT = 5
PASSCODE_ATTEMPT_LIMIT = 5

NOTE_SQL = """
CREATE TABLE IF NOT EXISTS tour_notes (
    note_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    week INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    owner_seed BOOLEAN NOT NULL DEFAULT FALSE
)
"""
LEDGER_SQL = """
CREATE TABLE IF NOT EXISTS tour_ledger (
    day TEXT PRIMARY KEY,
    writes INTEGER NOT NULL
)
"""


@dataclass(frozen=True)
class Note:
    note_id: str
    session_id: str
    week: int
    body: str
    created_at: datetime
    closed_at: datetime | None = None
    owner_seed: bool = False


@dataclass(frozen=True)
class Decision:
    ok: bool
    message: str


@dataclass(frozen=True)
class NoteLog:
    ok: bool
    message: str
    notes: tuple[dict, ...] = ()


def fresh_session_id() -> str:
    return secrets.token_hex(8)


def connect_neon(url: str) -> Any:
    """Open Neon. The timeout is on the connect, not on a later query."""
    import psycopg

    return psycopg.connect(url, connect_timeout=CONNECT_TIMEOUT)


def passcode_decision(entered: str, expected: str, attempts: int) -> tuple[bool, int, str]:
    """Stop checking after the cap. A wrong guess adds one attempt."""
    if attempts >= PASSCODE_ATTEMPT_LIMIT:
        return False, attempts, "Too many passcode attempts. This visit stays a visitor."
    if owner_passcode_matches(entered, expected):
        return True, attempts, ""
    return False, attempts + 1, "That passcode did not match. This visit stays a visitor."


def owner_passcode_matches(entered: str, expected: str) -> bool:
    if not str(expected or "").strip():
        return False
    left = hashlib.sha256((entered or "").encode("utf-8")).digest()
    right = hashlib.sha256(str(expected).encode("utf-8")).digest()
    return hmac.compare_digest(left, right)


def is_owner_record(note: Note) -> bool:
    return bool(note.owner_seed) or note.note_id in OWNER_SEED_IDS or note.session_id == OWNER_SEED_SESSION


def visible_notes(notes: list[Note], session_id: str, *, owner: bool) -> list[Note]:
    """An owner session does not see or reuse a visitor row."""
    if owner:
        return [note for note in notes if note.session_id.startswith("owner-") or is_owner_record(note)]
    return [note for note in notes if note.session_id == session_id and not is_owner_record(note)]


def can_touch(note: Note, session_id: str, *, owner: bool) -> bool:
    if is_owner_record(note):
        return False
    if owner:
        return note.session_id.startswith("owner-")
    return note.session_id == session_id and bool(session_id)


def allow_write(*, owner: bool, session_writes: int, daily_writes: int, close: bool) -> Decision:
    if owner:
        return Decision(True, "")
    if close:
        return Decision(True, "")
    if session_writes >= SESSION_NOTE_LIMIT:
        return Decision(False, "This visit has saved enough notes. Close them with Resolve, or start a new visit.")
    reserve = CLOSE_RESERVE if DAILY_NOTE_LIMIT > CLOSE_RESERVE else 0
    if daily_writes >= DAILY_NOTE_LIMIT - reserve:
        return Decision(
            False,
            "Saving notes is paused for today. Closing the notes from this visit still works.",
        )
    return Decision(True, "")


def cleanup_ids(notes: list[Note], *, now: datetime, max_delete: int = CLEANUP_MAX_DELETE) -> Decision | list[str]:
    """Visitor notes older than 7 days. Owner seeds are skipped. Too many aborts."""
    cutoff = now - CLEANUP_AGE
    matched: list[str] = []
    for note in notes:
        if is_owner_record(note):
            continue
        if note.session_id.startswith("owner-"):
            continue
        if note.created_at >= cutoff:
            continue
        matched.append(note.note_id)
    if len(matched) > max_delete:
        return Decision(False, "delete-bound")
    return matched


class MemoryStore:
    """Test double. The app does not use it when Neon is unset."""

    def __init__(self) -> None:
        self.notes: dict[str, Note] = {}
        self.ledger: dict[str, int] = {}

    def insert(self, note: Note) -> None:
        self.notes[note.note_id] = note

    def all_notes(self) -> list[Note]:
        return list(self.notes.values())

    def count_session(self, session_id: str) -> int:
        return sum(1 for note in self.notes.values() if note.session_id == session_id and not is_owner_record(note))

    def list_session(self, session_id: str) -> list[Note]:
        rows = [note for note in self.notes.values() if note.session_id == session_id and not is_owner_record(note)]
        return sorted(rows, key=lambda note: note.created_at)

    def open_for(self, session_id: str) -> list[Note]:
        return [note for note in self.notes.values() if note.session_id == session_id and note.closed_at is None]

    def close(self, note_id: str, session_id: str, when: datetime) -> bool:
        note = self.notes.get(note_id)
        if note is None or note.session_id != session_id or is_owner_record(note):
            return False
        self.notes[note_id] = Note(
            note.note_id,
            note.session_id,
            note.week,
            note.body,
            note.created_at,
            when,
            note.owner_seed,
        )
        return True

    def delete_ids(self, ids: list[str]) -> int:
        removed = 0
        for note_id in ids:
            note = self.notes.get(note_id)
            if note is None or _protected_note(note):
                continue
            del self.notes[note_id]
            removed += 1
        return removed

    def commit_save(self, note: Note, day: str) -> int:
        self.insert(note)
        if note.session_id.startswith("owner-") or note.owner_seed:
            return self.daily(day)
        return self.add_daily(day)

    def daily(self, day: str) -> int:
        return int(self.ledger.get(day, 0))

    def add_daily(self, day: str) -> int:
        self.ledger[day] = self.daily(day) + 1
        return self.ledger[day]


class NeonNotes:
    """Thin Neon writer. ``connect`` returns a context manager with a cursor."""

    def __init__(self, connect: Callable[[], Any]) -> None:
        self._connect = connect

    def ensure(self) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(NOTE_SQL)
            cur.execute(LEDGER_SQL)
            conn.commit()

    def insert(self, note: Note) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO tour_notes (note_id, session_id, week, body, created_at, closed_at, owner_seed)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (note_id) DO NOTHING
                """,
                (note.note_id, note.session_id, note.week, note.body, note.created_at, note.closed_at, note.owner_seed),
            )
            conn.commit()

    def count_session(self, session_id: str) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT COUNT(*) FROM tour_notes
                WHERE session_id = %s AND owner_seed = FALSE
                """,
                (session_id,),
            )
            row = cur.fetchone()
        return int(row[0]) if row else 0

    def list_session(self, session_id: str) -> list[Note]:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT note_id, session_id, week, body, created_at, closed_at, owner_seed
                FROM tour_notes
                WHERE session_id = %s AND owner_seed = FALSE
                ORDER BY created_at
                """,
                (session_id,),
            )
            rows = cur.fetchall()
        return [_row(row) for row in rows]

    def open_for(self, session_id: str) -> list[Note]:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT note_id, session_id, week, body, created_at, closed_at, owner_seed
                FROM tour_notes
                WHERE session_id = %s AND closed_at IS NULL
                """,
                (session_id,),
            )
            rows = cur.fetchall()
        return [_row(row) for row in rows]

    def close(self, note_id: str, session_id: str, when: datetime) -> bool:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE tour_notes
                SET closed_at = %s
                WHERE note_id = %s AND session_id = %s AND owner_seed = FALSE AND closed_at IS NULL
                """,
                (when, note_id, session_id),
            )
            changed = int(getattr(cur, "rowcount", 0) or 0)
            conn.commit()
        return changed == 1

    def stale_visitor(self, before: datetime) -> list[Note]:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT note_id, session_id, week, body, created_at, closed_at, owner_seed
                FROM tour_notes
                WHERE owner_seed = FALSE
                  AND session_id <> %s
                  AND session_id NOT LIKE 'owner-%%'
                  AND NOT (note_id = ANY(%s))
                  AND created_at < %s
                """,
                (OWNER_SEED_SESSION, list(OWNER_SEED_IDS), before),
            )
            rows = cur.fetchall()
        return [_row(row) for row in rows]

    def delete_ids(self, ids: list[str]) -> int:
        if not ids:
            return 0
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                DELETE FROM tour_notes
                WHERE note_id = ANY(%s)
                  AND owner_seed = FALSE
                  AND session_id <> %s
                  AND session_id NOT LIKE 'owner-%%'
                  AND NOT (note_id = ANY(%s))
                """,
                (list(ids), OWNER_SEED_SESSION, list(OWNER_SEED_IDS)),
            )
            changed = int(getattr(cur, "rowcount", 0) or 0)
            conn.commit()
        return changed

    def commit_save(self, note: Note, day: str) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO tour_notes (note_id, session_id, week, body, created_at, closed_at, owner_seed)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (note_id) DO NOTHING
                """,
                (note.note_id, note.session_id, note.week, note.body, note.created_at, note.closed_at, note.owner_seed),
            )
            if note.owner_seed or str(note.session_id).startswith("owner-"):
                cur.execute("SELECT writes FROM tour_ledger WHERE day = %s", (day,))
                row = cur.fetchone()
                conn.commit()
                return int(row[0]) if row else 0
            cur.execute(
                """
                INSERT INTO tour_ledger (day, writes) VALUES (%s, 1)
                ON CONFLICT (day) DO UPDATE SET writes = tour_ledger.writes + 1
                RETURNING writes
                """,
                (day,),
            )
            row = cur.fetchone()
            conn.commit()
        return int(row[0]) if row else 0

    def daily(self, day: str) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("SELECT writes FROM tour_ledger WHERE day = %s", (day,))
            row = cur.fetchone()
        if not row:
            return 0
        return int(row[0])

    def add_daily(self, day: str) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO tour_ledger (day, writes) VALUES (%s, 1)
                ON CONFLICT (day) DO UPDATE SET writes = tour_ledger.writes + 1
                RETURNING writes
                """,
                (day,),
            )
            row = cur.fetchone()
            conn.commit()
        return int(row[0]) if row else 0


def _protected_note(note: Note) -> bool:
    return is_owner_record(note) or str(note.session_id).startswith("owner-")


def _row(row: Any) -> Note:
    return Note(
        note_id=str(row[0]),
        session_id=str(row[1]),
        week=int(row[2]),
        body=str(row[3]),
        created_at=row[4],
        closed_at=row[5],
        owner_seed=bool(row[6]),
    )


def save_note(store: Any, *, session_id: str, week: int, body: str, owner: bool, session_writes: int, now: datetime) -> Decision:
    if not session_id:
        return Decision(False, "This visit has no session yet.")
    if not owner and (session_id.startswith("owner-") or session_id == OWNER_SEED_SESSION):
        return Decision(False, "That session id is reserved.")
    day = now.astimezone(timezone.utc).date().isoformat()
    daily = 0 if owner else int(store.daily(day))
    decision = allow_write(owner=owner, session_writes=session_writes, daily_writes=daily, close=False)
    if not decision.ok:
        return decision
    note_id = secrets.token_hex(8)
    saved = Note(
        note_id=note_id,
        session_id=session_id if not owner else (session_id if session_id.startswith("owner-") else f"owner-{session_id}"),
        week=week,
        body=body,
        created_at=now,
        owner_seed=False,
    )
    if hasattr(store, "commit_save"):
        store.commit_save(saved, day)
    else:
        store.insert(saved)
        if not owner:
            store.add_daily(day)
    return Decision(True, f"Saved note {note_id}.")


def resolve_session(store: Any, *, session_id: str, owner: bool, session_writes: int, now: datetime) -> Decision:
    """Close this session's open notes. The daily cap does not apply."""
    if not session_id:
        return Decision(False, "This visit has no session yet.")
    gate = allow_write(owner=owner, session_writes=session_writes, daily_writes=10**9, close=True)
    if not gate.ok:
        return gate
    target = session_id if not owner else (session_id if session_id.startswith("owner-") else f"owner-{session_id}")
    closed = 0
    for note in store.open_for(target):
        if not can_touch(note, target, owner=owner):
            continue
        if store.close(note.note_id, target, now):
            closed += 1
    return Decision(True, f"Closed {closed} notes from this visit.")


def list_visit(store: Any, session_id: str) -> list[Note]:
    """This visitor's notes, open and closed. Owner seeds and other visits stay out."""
    if not session_id or is_reserved_session(session_id):
        return []
    rows = store.list_session(session_id) if hasattr(store, "list_session") else []
    return [note for note in rows if note.session_id == session_id and not is_owner_record(note)]


def is_reserved_session(session_id: str) -> bool:
    text = str(session_id or "")
    return text.startswith("owner-") or text == OWNER_SEED_SESSION


class HttpNotes:
    """Notes through the Render API, which writes Neon. The page does not hold the database URL."""

    def __init__(self, base: str, timeout: float = 70.0) -> None:
        self.base = str(base or "").rstrip("/")
        self.timeout = float(timeout)

    def save(self, session_id: str, week: int, body: str) -> Decision:
        status, payload, problem = self._json("POST", "/tour/notes", {"session_id": session_id, "week": week, "body": body})
        return _decision_from(status, payload, problem)

    def resolve(self, session_id: str) -> Decision:
        status, payload, problem = self._json("POST", "/tour/notes/resolve", {"session_id": session_id})
        return _decision_from(status, payload, problem)

    def log(self, session_id: str) -> NoteLog:
        status, payload, problem = self._json("GET", "/tour/notes", None, params={"session_id": session_id})
        if problem:
            return NoteLog(False, problem, ())
        if status == 404:
            return NoteLog(False, "The notes service does not have this route yet.", ())
        rows = payload.get("notes") if isinstance(payload, dict) else None
        if status >= 400 or not isinstance(rows, list):
            detail = ""
            if isinstance(payload, dict):
                detail = str(payload.get("detail") or payload.get("message") or "")
            return NoteLog(False, detail or "The notes log did not load.", ())
        clean = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            clean.append(
                {
                    "week": int(row.get("week") or 0),
                    "body": str(row.get("body") or ""),
                    "closed": bool(row.get("closed")),
                }
            )
        return NoteLog(True, "", tuple(clean))

    def _json(
        self,
        method: str,
        path: str,
        payload: dict | None,
        params: dict | None = None,
    ) -> tuple[int, dict, str]:
        import httpx

        if not self.base:
            return 0, {}, "The notes service did not answer."
        response = None
        # A free Render instance can spend the first request waking up.
        for _attempt in range(2):
            try:
                response = httpx.request(
                    method,
                    f"{self.base}{path}",
                    json=payload,
                    params=params,
                    timeout=self.timeout,
                )
                break
            except Exception:
                response = None
        if response is None:
            return 0, {}, "The notes service did not answer."
        try:
            body = response.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return int(response.status_code), body, ""


def _decision_from(status: int, payload: dict, problem: str) -> Decision:
    if problem:
        return Decision(False, problem)
    if "ok" in payload:
        return Decision(bool(payload.get("ok")), str(payload.get("message") or ""))
    detail = str(payload.get("detail") or "")
    if status == 404:
        return Decision(False, "The notes service does not have this route yet.")
    if status >= 400:
        return Decision(False, detail or "The notes service did not accept this visit's note.")
    return Decision(False, "The notes service did not accept this visit's note.")


def run_cleanup(store: Any, *, now: datetime | None = None, max_delete: int = CLEANUP_MAX_DELETE) -> dict[str, Any]:
    moment = now or datetime.now(timezone.utc)
    if hasattr(store, "stale_visitor"):
        found = list(store.stale_visitor(moment - CLEANUP_AGE))
    else:
        found = list(store.all_notes())
    plan = cleanup_ids(found, now=moment, max_delete=max_delete)
    if isinstance(plan, Decision):
        return {"ok": False, "action": "aborted", "deleted": [], "count": 0, "error": plan.message}
    deleted = store.delete_ids(plan) if plan else 0
    return {"ok": True, "action": "deleted", "deleted": list(plan), "count": deleted}
