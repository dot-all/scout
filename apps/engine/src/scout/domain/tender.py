from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Tender:
    code: str
    name: str
    status_code: int
    closes_at: datetime | None = None
