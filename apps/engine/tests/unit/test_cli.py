import io

import pytest

from scout.cli import build_parser, run_alert, run_ingest
from scout.domain.profile import Profile
from tests.unit.fakes import (
    FakeAlertLog,
    FakeNotifier,
    FakeRepository,
    FakeSource,
)


def test_run_ingest_prints_a_summary() -> None:
    out = io.StringIO()

    result = run_ingest(FakeSource(["a", "b", "c"]), FakeRepository(known=["a"]), None, out)

    assert result.saved == 2
    assert "active: 3 | already stored: 1 | saved now: 2 | vanished: 0" in out.getvalue()


def test_run_ingest_shows_progress_while_fetching() -> None:
    out = io.StringIO()

    run_ingest(FakeSource(["a", "b"]), FakeRepository(), None, out)

    assert "fetching details 2/2" in out.getvalue()


def test_run_ingest_respects_the_limit() -> None:
    source = FakeSource(["a", "b", "c"])

    run_ingest(source, FakeRepository(), 1, io.StringIO())

    assert source.detail_calls == ["a"]


def test_parser_reads_the_ingest_options() -> None:
    args = build_parser().parse_args(["ingest", "--limit", "5"])

    assert args.command == "ingest"
    assert args.limit == 5


def test_parser_requires_a_command() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_parser_reads_the_serve_options() -> None:
    args = build_parser().parse_args(["serve", "--port", "9000"])

    assert args.command == "serve"
    assert args.port == 9000
    assert args.host == "127.0.0.1"


def test_parser_reads_the_alert_options() -> None:
    args = build_parser().parse_args(
        ["alert", "--to", "a@example.com", "--keyword", "pan", "--keyword", "vigas", "--dry-run"]
    )

    assert args.to == "a@example.com"
    assert args.keyword == ["pan", "vigas"]
    assert args.dry_run


def test_alert_requires_a_recipient() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["alert"])


def test_run_alert_sends_and_reports() -> None:
    out = io.StringIO()
    notifier = FakeNotifier()

    result = run_alert(
        FakeRepository(known=["a"]),
        FakeAlertLog(),
        notifier,
        "o@example.com",
        Profile(),
        25,
        False,
        out,
    )

    assert result.sent
    assert notifier.deliveries == [("o@example.com", ["a"])]
    assert "sent 1 tenders to o@example.com" in out.getvalue()


def test_run_alert_dry_run_prints_a_preview_and_sends_nothing() -> None:
    out = io.StringIO()
    notifier = FakeNotifier()

    run_alert(
        FakeRepository(known=["a"]),
        FakeAlertLog(),
        notifier,
        "o@example.com",
        Profile(),
        25,
        True,
        out,
    )

    assert "[preview] 1 licitación nueva para tu perfil" in out.getvalue()
    assert "dry run: nothing was sent" in out.getvalue()
    assert notifier.deliveries == []
