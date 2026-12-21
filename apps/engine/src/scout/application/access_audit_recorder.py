from datetime import datetime

from scout.domain.access_event import AccessAction, AccessEvent, AuditPage, AuditQuery
from scout.ports.access_audit import AccessAudit


class SilentAudit:
    def record(self, event: AccessEvent) -> None:
        return None

    def search(self, organization_id: int, query: AuditQuery) -> AuditPage:
        return AuditPage((), 0)


class AuditRecorder:
    def __init__(self, audit: AccessAudit | None) -> None:
        self.store: AccessAudit = audit or SilentAudit()

    def __call__(
        self,
        at: datetime,
        organization_id: int | None,
        action: AccessAction,
        actor: str = "",
        target: str = "",
        detail: str = "",
        ip: str = "",
    ) -> None:
        self.store.record(AccessEvent(at, organization_id, action, actor, target, detail, ip))
