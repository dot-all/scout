from typing import Protocol

from scout.domain.access_event import AccessEvent, AuditPage, AuditQuery


class AccessAudit(Protocol):
    def record(self, event: AccessEvent) -> None: ...

    def search(self, organization_id: int, query: AuditQuery) -> AuditPage: ...
