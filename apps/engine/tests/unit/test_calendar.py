from datetime import datetime

from scout.domain.calendar import Deadline, Milestone, escape, fold, render_calendar

STAMP = datetime(2026, 12, 18, 9, 0)


def deadline(name: str = "Servicio de buses") -> Deadline:
    return Deadline("1-2-LE26", name, "Municipalidad", datetime(2026, 12, 21, 15, 1))


def test_calendar_lists_each_deadline_as_an_event_with_a_day_before_alarm() -> None:
    text = render_calendar([deadline()], STAMP)

    assert text.startswith("BEGIN:VCALENDAR\r\n")
    assert text.endswith("END:VCALENDAR\r\n")
    assert "UID:1-2-LE26@scout\r\n" in text
    assert "DTSTART:20261221T150100\r\n" in text
    assert "SUMMARY:Cierra: Servicio de buses\r\n" in text
    assert "TRIGGER:-P1D\r\n" in text
    assert "idlicitacion=1-2-LE26" in text


def test_empty_calendar_is_still_valid() -> None:
    text = render_calendar([], STAMP)

    assert "BEGIN:VEVENT" not in text
    assert text.endswith("END:VCALENDAR\r\n")


def test_text_is_escaped() -> None:
    assert escape("a, b; c\nd") == "a\\, b\; c\\nd"


def test_long_lines_are_folded_under_75_octets() -> None:
    lines = fold("SUMMARY:" + "ñ" * 80)

    assert len(lines) > 1
    assert all(len(line.encode()) <= 75 for line in lines)
    assert all(line.startswith(" ") for line in lines[1:])
    assert "".join([lines[0], *(line[1:] for line in lines[1:])]) == "SUMMARY:" + "ñ" * 80


def test_names_in_capitals_are_shown_as_sentences() -> None:
    text = render_calendar([deadline("SERVICIO DE BUSES")], STAMP)

    assert "SUMMARY:Cierra: Servicio de buses\r\n" in text


def test_milestones_become_events_without_an_alarm() -> None:
    milestone = Milestone(
        "1-2-LE26", "Servicio de buses", "Municipalidad", "visit", "Visita a terreno",
        datetime(2026, 12, 23, 10, 0),
    )  # fmt: skip

    text = render_calendar([], STAMP, [milestone])

    assert "UID:1-2-LE26-visit@scout" in text
    assert "SUMMARY:Visita a terreno: Servicio de buses" in text
    assert "VALARM" not in text
