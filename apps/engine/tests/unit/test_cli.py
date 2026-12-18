import io

import pytest

from scout.cli import build_parser, run_ingest
from tests.unit.fakes import FakeRepository, FakeSource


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
