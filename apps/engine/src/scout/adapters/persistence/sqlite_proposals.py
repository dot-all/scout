import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from scout.domain.proposal import Proposal, ProposalState

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    tender_code TEXT PRIMARY KEY,
    proposed_by TEXT NOT NULL,
    proposed_at TEXT NOT NULL,
    note TEXT NOT NULL,
    state TEXT NOT NULL,
    decided_by TEXT,
    decided_at TEXT,
    decision_note TEXT NOT NULL DEFAULT ''
);
"""


def _decode(
    tender_code: str,
    proposed_by: str,
    proposed_at: str,
    note: str,
    state: str,
    decided_by: str | None,
    decided_at: str | None,
    decision_note: str,
) -> Proposal:
    return Proposal(
        tender_code=tender_code,
        proposed_by=proposed_by,
        proposed_at=datetime.fromisoformat(proposed_at),
        note=note,
        state=ProposalState(state),
        decided_by=decided_by,
        decided_at=datetime.fromisoformat(decided_at) if decided_at else None,
        decision_note=decision_note,
    )


class SqliteProposalRepository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)

    def get(self, tender_code: str) -> Proposal | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT tender_code, proposed_by, proposed_at, note, state,"
                " decided_by, decided_at, decision_note"
                " FROM proposals WHERE tender_code = ?",
                (tender_code,),
            ).fetchone()
        return None if row is None else _decode(*row)

    def save(self, proposal: Proposal) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO proposals"
                " (tender_code, proposed_by, proposed_at, note, state,"
                " decided_by, decided_at, decision_note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(tender_code) DO UPDATE SET"
                " proposed_by = excluded.proposed_by,"
                " proposed_at = excluded.proposed_at,"
                " note = excluded.note,"
                " state = excluded.state,"
                " decided_by = excluded.decided_by,"
                " decided_at = excluded.decided_at,"
                " decision_note = excluded.decision_note",
                (
                    proposal.tender_code,
                    proposal.proposed_by,
                    proposal.proposed_at.isoformat(),
                    proposal.note,
                    proposal.state.value,
                    proposal.decided_by,
                    proposal.decided_at.isoformat() if proposal.decided_at else None,
                    proposal.decision_note,
                ),
            )

    def list(self, state: ProposalState | None = None) -> Sequence[Proposal]:
        with self._lock:
            if state is None:
                rows = self._connection.execute(
                    "SELECT tender_code, proposed_by, proposed_at, note, state,"
                    " decided_by, decided_at, decision_note"
                    " FROM proposals ORDER BY proposed_at DESC"
                ).fetchall()
            else:
                rows = self._connection.execute(
                    "SELECT tender_code, proposed_by, proposed_at, note, state,"
                    " decided_by, decided_at, decision_note"
                    " FROM proposals WHERE state = ? ORDER BY proposed_at DESC",
                    (state.value,),
                ).fetchall()
        return [_decode(*row) for row in rows]
