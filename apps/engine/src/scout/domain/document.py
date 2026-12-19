from dataclasses import dataclass
from datetime import date, datetime

CATEGORIES = ("tax", "legal", "technical", "other")
CHANNELS = ("tender", "direct", "agile")
EXPIRING_SOON_DAYS = 30
ALLOWED_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx")
MAX_FILE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class Document:
    """A recurring document the owner keeps ready for bids."""

    id: str
    name: str
    category: str = "other"
    issued_on: date | None = None
    expires_on: date | None = None
    channels: tuple[str, ...] = ()
    filename: str = ""

    @property
    def has_file(self) -> bool:
        return bool(self.filename)


def expiry_state(document: Document, today: date) -> tuple[str, int | None]:
    """('none' | 'valid' | 'soon' | 'expired', days left); no expiry means always valid."""
    if document.expires_on is None:
        return "none", None
    days = (document.expires_on - today).days
    if days < 0:
        return "expired", days
    return ("soon" if days <= EXPIRING_SOON_DAYS else "valid"), days


@dataclass(frozen=True)
class Clash:
    """A document that expires before a followed tender closes."""

    document: Document
    tender_codes: tuple[str, ...]


def expiry_clashes(documents: list[Document], closings: dict[str, datetime]) -> list[Clash]:
    clashes = []
    for document in documents:
        if document.expires_on is None:
            continue
        late = tuple(
            sorted(code for code, closes in closings.items() if closes.date() > document.expires_on)
        )
        if late:
            clashes.append(Clash(document, late))
    return sorted(clashes, key=lambda clash: clash.document.expires_on or date.max)


def safe_extension(filename: str) -> str | None:
    lowered = filename.lower()
    return next((ext for ext in ALLOWED_EXTENSIONS if lowered.endswith(ext)), None)
