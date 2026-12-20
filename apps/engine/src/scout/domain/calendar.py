from dataclasses import dataclass
from datetime import datetime

from scout.domain.links import public_tender_url

LINE_LIMIT = 75
ALARM_BEFORE = "-P1D"


@dataclass(frozen=True)
class Deadline:
    code: str
    name: str
    agency: str
    closes_at: datetime


@dataclass(frozen=True)
class Milestone:
    code: str
    name: str
    agency: str
    key: str
    label: str
    at: datetime


def readable(text: str) -> str:
    """Tender names often come in capitals; show them as plain sentences."""
    return text.capitalize() if text.isupper() else text


def escape(text: str) -> str:
    flat = text.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,")
    return flat.replace("\r", "").replace("\n", "\\n")


def fold(line: str) -> list[str]:
    """Content lines longer than 75 octets continue on the next line after a space."""
    parts: list[str] = []
    current = ""
    for char in line:
        limit = LINE_LIMIT if not parts else LINE_LIMIT - 1
        if len((current + char).encode()) > limit:
            parts.append(current)
            current = char
        else:
            current += char
    parts.append(current)
    return [parts[0], *(f" {part}" for part in parts[1:])]


def moment(value: datetime) -> str:
    """Floating local time: the calendar shows it in the viewer's own time zone."""
    return value.strftime("%Y%m%dT%H%M%S")


def render_calendar(
    deadlines: list[Deadline], stamp: datetime, milestones: list[Milestone] | None = None
) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Scout//Tender deadlines//ES",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Scout",
    ]
    for deadline in deadlines:
        description = f"{readable(deadline.agency)}\n{public_tender_url(deadline.code)}"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{deadline.code}@scout",
            f"DTSTAMP:{moment(stamp)}",
            f"DTSTART:{moment(deadline.closes_at)}",
            "DURATION:PT30M",
            f"SUMMARY:{escape(f'Cierra: {readable(deadline.name)}')}",
            f"DESCRIPTION:{escape(description)}",
            f"URL:{public_tender_url(deadline.code)}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "DESCRIPTION:Cierra mañana",
            f"TRIGGER:{ALARM_BEFORE}",
            "END:VALARM",
            "END:VEVENT",
        ]
    for milestone in milestones or []:
        description = f"{readable(milestone.agency)}\n{public_tender_url(milestone.code)}"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{milestone.code}-{milestone.key}@scout",
            f"DTSTAMP:{moment(stamp)}",
            f"DTSTART:{moment(milestone.at)}",
            "DURATION:PT30M",
            f"SUMMARY:{escape(f'{milestone.label}: {readable(milestone.name)}')}",
            f"DESCRIPTION:{escape(description)}",
            f"URL:{public_tender_url(milestone.code)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(folded for line in lines for folded in fold(line)) + "\r\n"
