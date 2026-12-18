from enum import StrEnum
from typing import Protocol


class TicketCheck(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    UNREACHABLE = "unreachable"


class TicketVerifier(Protocol):
    def verify(self, ticket: str) -> TicketCheck: ...
