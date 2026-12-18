import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.sources.mercado_publico.client import MercadoPublicoSource
from scout.application.ingest_active_tenders import IngestActiveTenders, IngestResult
from scout.config import MissingSettingError, load_settings
from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import TenderSource, TenderSourceError


def run_ingest(
    source: TenderSource, repository: TenderRepository, limit: int | None, out: TextIO
) -> IngestResult:
    def show_progress(done: int, total: int) -> None:
        print(f"\r  fetching details {done}/{total}", end="", file=out, flush=True)

    result = IngestActiveTenders(source, repository).run(limit, show_progress)
    if result.saved or result.vanished:
        print(file=out)
    print(
        f"active: {result.active} | already stored: {result.already_known} | "
        f"saved now: {result.saved} | vanished: {result.vanished}",
        file=out,
    )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scout")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="store the details of new active tenders")
    ingest.add_argument("--limit", type=int, help="fetch at most this many new tenders")
    ingest.add_argument("--db", type=Path, help="path of the SQLite database")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        database_path = args.db or settings.database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        run_ingest(
            MercadoPublicoSource(settings.require_ticket()),
            SqliteTenderRepository(database_path),
            args.limit,
            sys.stdout,
        )
    except MissingSettingError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except TenderSourceError as error:
        print(
            f"\nerror: {error}. Progress is saved; run the command again to resume.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted. Progress is saved; run the command again to resume.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
