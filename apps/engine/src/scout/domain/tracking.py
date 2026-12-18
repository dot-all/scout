from dataclasses import dataclass


@dataclass(frozen=True)
class ChecklistItem:
    label: str
    done: bool = False


@dataclass(frozen=True)
class Tracking:
    """The user's own notes and document checklist for one tender."""

    tender_code: str
    note: str = ""
    checklist: tuple[ChecklistItem, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.note.strip() and not self.checklist

    @property
    def done_count(self) -> int:
        return sum(1 for item in self.checklist if item.done)
