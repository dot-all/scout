from dataclasses import dataclass

LOSS_REASONS = ("document", "price", "deadline", "technical", "unknown")


@dataclass(frozen=True)
class ChecklistItem:
    label: str
    done: bool = False


@dataclass(frozen=True)
class Criterion:
    """One evaluation criterion the user copied from the tender terms."""

    name: str
    weight: int


@dataclass(frozen=True)
class Tracking:
    """The user's own notes and document checklist for one tender."""

    tender_code: str
    note: str = ""
    checklist: tuple[ChecklistItem, ...] = ()
    my_offer: float | None = None
    loss_reason: str = ""
    criteria: tuple[Criterion, ...] = ()

    @property
    def is_empty(self) -> bool:
        return (
            not self.note.strip()
            and not self.checklist
            and self.my_offer is None
            and not self.loss_reason
            and not self.criteria
        )

    @property
    def done_count(self) -> int:
        return sum(1 for item in self.checklist if item.done)
