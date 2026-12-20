from datetime import datetime

from scout.adapters.persistence.sqlite_proposals import SqliteProposalRepository
from scout.domain.proposal import Proposal, ProposalState


def test_proposals_save_replace_and_filter_by_state() -> None:
    repo = SqliteProposalRepository()
    t1 = datetime(2026, 12, 20, 10, 0)
    t2 = datetime(2026, 12, 20, 11, 0)

    assert repo.get("T-1") is None
    p1 = Proposal("T-1", "luis", t1, "Buen margen", ProposalState.PENDING)
    p2 = Proposal("T-2", "luis", t2, "Urgente", ProposalState.PENDING)
    repo.save(p1)
    repo.save(p2)
    assert [p.tender_code for p in repo.list(ProposalState.PENDING)] == ["T-2", "T-1"]

    rejected = Proposal(
        "T-1", "luis", t1, "Buen margen", ProposalState.REJECTED, "marta", t2, "Plazo corto"
    )
    repo.save(rejected)
    assert repo.get("T-1") == rejected
    assert [p.tender_code for p in repo.list(ProposalState.PENDING)] == ["T-2"]
    assert [p.tender_code for p in repo.list(ProposalState.REJECTED)] == ["T-1"]
    assert len(repo.list()) == 2
