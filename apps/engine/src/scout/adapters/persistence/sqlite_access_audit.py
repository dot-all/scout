import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from scout.adapters.persistence.sqlite_access_schema import open_access_database
from scout.domain.access_event import AccessAction, AccessEvent, AuditPage, AuditQuery

FIELD_MAX = 200


def _event(row: tuple[Any, ...]) -> AccessEvent:
    return AccessEvent(
        id=row[0],
        organization_id=row[1],
        at=datetime.fromisoformat(row[2]),
        action=AccessAction(row[3]),
        actor=row[4],
        target=row[5],
        detail=row[6],
        ip=row[7],
    )


class SqliteAccessAudit:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._connection = open_access_database(path)
        self._lock = threading.Lock()

    def record(self, event: AccessEvent) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO access_events (organization_id, at, action, actor, target, detail, ip)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    event.organization_id,
                    event.at.isoformat(),
                    event.action.value,
                    event.actor[:FIELD_MAX],
                    event.target[:FIELD_MAX],
                    event.detail[:FIELD_MAX],
                    event.ip[:64],
                ),
            )

    def search(self, organization_id: int, query: AuditQuery) -> AuditPage:
        where = ["organization_id = ?"]
        params: list[Any] = [organization_id]
        known = [action.value for action in AccessAction]
        where.append(f"action IN ({', '.join('?' for _ in known)})")
        params.extend(known)
        if query.action is not None:
            where.append("action = ?")
            params.append(query.action.value)
        if query.actor:
            where.append("actor = ? COLLATE NOCASE")
            params.append(query.actor)
        if query.target:
            where.append("target = ? COLLATE NOCASE")
            params.append(query.target)
        clause = " AND ".join(where)
        with self._lock:
            total = int(
                self._connection.execute(
                    f"SELECT COUNT(*) FROM access_events WHERE {clause}", params
                ).fetchone()[0]
            )
            rows = self._connection.execute(
                "SELECT id, organization_id, at, action, actor, target, detail, ip"
                f" FROM access_events WHERE {clause} ORDER BY at DESC, id DESC LIMIT ? OFFSET ?",
                [*params, query.limit, query.offset],
            ).fetchall()
        return AuditPage(tuple(_event(row) for row in rows), total)
