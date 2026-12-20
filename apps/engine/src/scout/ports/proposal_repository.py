from collections.abc import Sequence
from typing import Protocol

from scout.domain.proposal import Proposal, ProposalState


class ProposalRepository(Protocol):
    def get(self, tender_code: str) -> Proposal | None: ...

    def save(self, proposal: Proposal) -> None: ...

    def list(self, state: ProposalState | None = None) -> Sequence[Proposal]: ...
