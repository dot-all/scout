import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

import uvicorn

from scout.adapters.files.local_files import LocalFileStore
from scout.adapters.http.app import create_app
from scout.adapters.notifiers.email import EmailNotifier, render_text, subject_for
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_alert_log import SqliteAlertLog
from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.adapters.persistence.sqlite_documents import SqliteDocumentRepository
from scout.adapters.persistence.sqlite_follows import SqliteFollowRepository
from scout.adapters.persistence.sqlite_tracking import SqliteTrackingRepository
from scout.adapters.persistence.sqlite_watchlist import SqliteWatchlistRepository
from scout.adapters.secrets import open_secret_store
from scout.adapters.sources.bulk_csv.reader import BulkFileError, read_awards, read_tenders
from scout.adapters.sources.mercado_publico.client import MercadoPublicoSource
from scout.adapters.sources.mercado_publico.ticket_check import MercadoPublicoTicketVerifier
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.import_tenders import ImportResult, ImportTenders
from scout.application.ingest_active_tenders import IngestActiveTenders, IngestResult
from scout.application.manage_ticket import TICKET_SECRET, ManageTicket
from scout.application.send_alerts import DEFAULT_MAX_ITEMS, AlertResult, SendAlerts
from scout.config import MissingSettingError, load_settings
from scout.domain.matching import Match
from scout.domain.profile import Profile
from scout.ports.alert_log import AlertLog
from scout.ports.award_repository import AwardRepository
from scout.ports.notifier import NotificationError, Notifier
from scout.ports.secret_store import SecretStore, SecretStoreError
from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import TenderSource, TenderSourceError


def resolve_ticket(configured: str | None, store: SecretStore) -> str:
    ticket = configured or store.get(TICKET_SECRET)
    if not ticket:
        raise MissingSettingError(
            "no Mercado Público ticket found; add it in the Ajustes tab of the web page"
            " (scout serve) or set MERCADO_PUBLICO_TICKET"
        )
    return ticket


class NoopNotifier:
    def notify(self, recipient: str, matches: Sequence[Match]) -> None:
        return None


def run_ingest(
    source: TenderSource,
    repository: TenderRepository,
    limit: int | None,
    out: TextIO,
    fill_communes: bool = False,
) -> IngestResult:
    def show_progress(done: int, total: int) -> None:
        print(f"\r  fetching details {done}/{total}", end="", file=out, flush=True)

    result = IngestActiveTenders(source, repository).run(limit, show_progress, fill_communes)
    if result.saved or result.vanished or result.failed:
        print(file=out)
    print(
        f"active: {result.active} | already stored: {result.already_known} | "
        f"saved now: {result.saved} | vanished: {result.vanished} | failed: {result.failed}",
        file=out,
    )
    return result


def run_import(
    repository: TenderRepository, awards: AwardRepository, path: Path, out: TextIO
) -> ImportResult:
    result = ImportTenders(repository, awards).run(read_tenders(path), read_awards(path))
    print(
        f"read: {result.read} | already stored: {result.already_known} | "
        f"saved now: {result.saved} | awards: {result.awards}",
        file=out,
    )
    return result


def run_alert(
    repository: TenderRepository,
    log: AlertLog,
    notifier: Notifier,
    recipient: str,
    profile: Profile,
    max_items: int,
    dry_run: bool,
    out: TextIO,
) -> AlertResult:
    use_case = SendAlerts(FindMatchingTenders(repository), log, notifier)
    result = use_case.run(recipient, profile, max_items=max_items, dry_run=dry_run)
    print(f"matching: {result.matched} | new for {recipient}: {result.new}", file=out)
    if dry_run and result.batch:
        print(f"\n[preview] {subject_for(len(result.batch))}\n", file=out)
        print(render_text(result.batch), file=out)
        print("dry run: nothing was sent", file=out)
    elif result.sent:
        print(f"sent {len(result.batch)} tenders to {recipient}", file=out)
    else:
        print("nothing new to send", file=out)
    return result


def profile_from_args(args: argparse.Namespace) -> Profile:
    return Profile(
        keywords=tuple(args.keyword),
        regions=tuple(args.region),
        segments=tuple(args.segment),
        min_amount=args.min_amount,
        max_amount=args.max_amount,
        exclude_keywords=tuple(args.exclude),
        region_codes=tuple(args.region_code),
        communes=tuple(args.commune),
        agency_codes=tuple(args.agency_code),
        rubro_codes=tuple(args.rubro),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scout")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="store the details of new active tenders")
    ingest.add_argument("--limit", type=int, help="fetch at most this many new tenders")
    ingest.add_argument(
        "--fill-communes",
        action="store_true",
        help="also refetch stored tenders that have no commune yet",
    )
    ingest.add_argument("--db", type=Path, help="path of the SQLite database")
    bulk = commands.add_parser("import-bulk", help="load a monthly open-data tenders file")
    bulk.add_argument("file", type=Path, help="CSV extracted from a lic-da monthly zip")
    bulk.add_argument("--db", type=Path, help="path of the SQLite database")
    serve = commands.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--db", type=Path, help="path of the SQLite database")
    alert = commands.add_parser("alert", help="email the new tenders that match a profile")
    alert.add_argument("--to", required=True, help="recipient email address")
    alert.add_argument("--keyword", action="append", default=[], help="repeatable")
    alert.add_argument("--region", action="append", default=[], help="repeatable")
    alert.add_argument("--segment", action="append", type=int, default=[], help="repeatable")
    alert.add_argument("--region-code", action="append", default=[], help="e.g. 13; repeatable")
    alert.add_argument("--commune", action="append", default=[], help="repeatable")
    alert.add_argument("--agency-code", action="append", default=[], help="repeatable")
    alert.add_argument("--rubro", action="append", default=[], help="8-digit class; repeatable")
    alert.add_argument("--min-amount", type=float)
    alert.add_argument("--max-amount", type=float)
    alert.add_argument("--exclude", action="append", default=[], help="repeatable")
    alert.add_argument("--max-items", type=int, default=DEFAULT_MAX_ITEMS)
    alert.add_argument("--dry-run", action="store_true", help="print the email, send nothing")
    alert.add_argument("--db", type=Path, help="path of the SQLite database")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        database_path = args.db or settings.database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        repository = SqliteTenderRepository(database_path)
        if args.command == "serve":
            app = create_app(
                repository,
                SqliteAwardRepository(database_path),
                SqliteFollowRepository(database_path),
                SqliteTrackingRepository(database_path),
                ticket=ManageTicket(
                    open_secret_store(database_path.parent),
                    MercadoPublicoTicketVerifier(),
                    settings.ticket,
                ),
                watchlist=SqliteWatchlistRepository(database_path),
                documents=SqliteDocumentRepository(database_path),
                files=LocalFileStore(database_path.parent / "documents"),
            )
            uvicorn.run(app, host=args.host, port=args.port)
        elif args.command == "import-bulk":
            run_import(repository, SqliteAwardRepository(database_path), args.file, sys.stdout)
        elif args.command == "alert":
            profile = profile_from_args(args)
            notifier = (
                EmailNotifier(settings.require_smtp()) if not args.dry_run else NoopNotifier()
            )
            run_alert(
                repository,
                SqliteAlertLog(database_path),
                notifier,
                args.to,
                profile,
                args.max_items,
                args.dry_run,
                sys.stdout,
            )
        else:
            run_ingest(
                MercadoPublicoSource(
                    resolve_ticket(settings.ticket, open_secret_store(database_path.parent))
                ),
                repository,
                args.limit,
                sys.stdout,
                args.fill_communes,
            )
    except MissingSettingError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except SecretStoreError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except NotificationError as error:
        print(
            f"error: {error}. Nothing was marked as sent; run the command again.", file=sys.stderr
        )
        return 1
    except TenderSourceError as error:
        print(
            f"\nerror: {error}. Progress is saved; run the command again to resume.",
            file=sys.stderr,
        )
        return 1
    except (BulkFileError, OSError) as error:
        print(f"error: cannot read the bulk file: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted. Progress is saved; run the command again to resume.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
