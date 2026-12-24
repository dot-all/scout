import argparse
import os
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import TextIO

import uvicorn
from fastapi import FastAPI

from scout import __version__
from scout.adapters.files.local_files import LocalFileStore
from scout.adapters.http.app import create_app
from scout.adapters.notifiers.digest_email import (
    EmailDigestNotifier,
    digest_subject,
    render_digest_text,
)
from scout.adapters.notifiers.email import EmailNotifier, render_text, subject_for
from scout.adapters.organization_scope import OrganizationScope
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_activity import SqliteActivityLog
from scout.adapters.persistence.sqlite_alert_log import SqliteAlertLog
from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.adapters.persistence.sqlite_changes import SqliteChangeLog
from scout.adapters.persistence.sqlite_documents import SqliteDocumentRepository
from scout.adapters.persistence.sqlite_follows import SqliteFollowRepository
from scout.adapters.persistence.sqlite_profile import SqliteProfileRepository
from scout.adapters.persistence.sqlite_proposals import SqliteProposalRepository
from scout.adapters.persistence.sqlite_refresh_log import SqliteRefreshLog
from scout.adapters.persistence.sqlite_subscription import SqliteSubscriptionRepository
from scout.adapters.persistence.sqlite_tracking import SqliteTrackingRepository
from scout.adapters.persistence.sqlite_watchlist import SqliteWatchlistRepository
from scout.adapters.releases.github import GithubReleaseFeed
from scout.adapters.secrets import open_secret_store
from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.adapters.sources.bulk_csv.open_data import ChileCompraOpenData, open_uploaded
from scout.adapters.sources.bulk_csv.reader import (
    BulkFileError,
    read_award_lines,
    read_awards,
    read_tenders,
)
from scout.adapters.sources.compra_agil.client import CompraAgilSource
from scout.adapters.sources.mercado_publico.client import MercadoPublicoSource
from scout.adapters.sources.mercado_publico.ticket_check import MercadoPublicoTicketVerifier
from scout.application.build_digest import BuildDigest
from scout.application.check_update import CheckUpdate
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.import_tenders import ImportResult, ImportTenders
from scout.application.ingest_active_tenders import IngestActiveTenders, IngestResult
from scout.application.ingest_quick_buys import IngestQuickBuys, QuickBuyIngestResult
from scout.application.load_open_data import LoadOpenData
from scout.application.manage_access import ManageAccess
from scout.application.manage_calendar_feed import ManageCalendarFeed
from scout.application.manage_digest import ManageDigest
from scout.application.manage_ticket import TICKET_SECRET, ManageTicket
from scout.application.refresh_data import RefreshData
from scout.application.send_alerts import DEFAULT_MAX_ITEMS, AlertResult, SendAlerts
from scout.config import MissingSettingError, Settings, load_settings
from scout.domain.digest import Digest
from scout.domain.matching import Match
from scout.domain.profile import Profile
from scout.ports.activity_log import ActivityLog
from scout.ports.alert_log import AlertLog
from scout.ports.award_repository import AwardRepository
from scout.ports.digest_notifier import DigestNotifier
from scout.ports.document_repository import DocumentRepository
from scout.ports.file_store import FileStore
from scout.ports.follow_repository import FollowRepository
from scout.ports.notifier import NotificationError, Notifier
from scout.ports.profile_repository import ProfileRepository
from scout.ports.proposal_repository import ProposalRepository
from scout.ports.quick_buy_source import QuickBuySource
from scout.ports.secret_store import SecretStore, SecretStoreError
from scout.ports.tender_repository import TenderRepository
from scout.ports.tender_source import TenderSource, TenderSourceError
from scout.ports.tracking_repository import TrackingRepository
from scout.ports.watchlist_repository import WatchlistRepository
from scout.team_access import (
    bootstrap_owner,
    build_access,
    insecure_no_auth,
    reset_owner_password,
)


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


def run_ingest_quick_buys(
    source: QuickBuySource, repository: TenderRepository, out: TextIO
) -> QuickBuyIngestResult:
    def show_progress(done: int, total: int) -> None:
        print(f"\r  reading page {done}/{total}", end="", file=out, flush=True)

    result = IngestQuickBuys(source, repository).run(show_progress)
    print(file=out)
    print(f"open quick buys: {result.open} | saved: {result.saved}", file=out)
    return result


def run_import(
    repository: TenderRepository, awards: AwardRepository, path: Path, out: TextIO
) -> ImportResult:
    result = ImportTenders(repository, awards).run(
        read_tenders(path), read_awards(path), read_award_lines(path)
    )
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


CHECK_EVERY_SECONDS = 3600.0


def run_digest(
    repository: TenderRepository,
    follows: FollowRepository,
    notifier: DigestNotifier | None,
    recipient: str,
    profile: Profile,
    out: TextIO,
) -> Digest:
    digest = BuildDigest(FindMatchingTenders(repository), repository, follows).run(
        profile, datetime.now()
    )
    print(f"new this week: {digest.total_new} | deadlines: {len(digest.deadlines)}", file=out)
    if digest.is_empty:
        print("nothing to report this week", file=out)
    elif notifier is None:
        print(f"\n[preview] {digest_subject(digest)}\n", file=out)
        print(render_digest_text(digest), file=out)
        print("dry run: nothing was sent", file=out)
    else:
        notifier.send(recipient, digest)
        print(f"sent the weekly digest to {recipient}", file=out)
    return digest


def build_manage_digest(
    repository: TenderRepository, database_path: Path, settings: Settings
) -> ManageDigest:
    return ManageDigest(
        SqliteSubscriptionRepository(database_path),
        open_secret_store(database_path.parent),
        BuildDigest(
            FindMatchingTenders(repository), repository, SqliteFollowRepository(database_path)
        ),
        EmailDigestNotifier,
        settings.smtp,
    )


def _org_database(database_path: Path, organization_id: int) -> Path:
    if organization_id == 1:
        return database_path
    directory = database_path.parent / "orgs" / str(organization_id)
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "scout.db"


def _org_documents(database_path: Path, organization_id: int) -> Path:
    if organization_id == 1:
        return database_path.parent / "documents"
    return database_path.parent / "orgs" / str(organization_id) / "documents"


def _org_secrets(database_path: Path, organization_id: int) -> SecretStore:
    if organization_id == 1:
        return open_secret_store(database_path.parent)
    return EncryptedFileStore(database_path.parent / "orgs" / str(organization_id))


def build_open_data(database_path: Path, repository: TenderRepository) -> LoadOpenData:
    return LoadOpenData(
        repository,
        SqliteAwardRepository(database_path),
        ChileCompraOpenData(Path(tempfile.gettempdir())),
        open_uploaded,
    )


def update_check_off() -> bool:
    return os.environ.get("SCOUT_NO_UPDATE_CHECK") == "1"


def build_update_check() -> CheckUpdate:
    return CheckUpdate(GithubReleaseFeed(), __version__, datetime.now)


def build_app(
    repository: TenderRepository,
    database_path: Path,
    settings: Settings,
    team: bool = False,
    insecure: bool | None = None,
) -> FastAPI:
    """Sign-in is always required. ``team`` marks a shared server (any host name, organization
    name asked at setup); ``insecure`` (default: SCOUT_INSECURE_NO_AUTH=1) turns sign-in off."""
    manage_ticket = ManageTicket(
        open_secret_store(database_path.parent),
        MercadoPublicoTicketVerifier(),
        settings.ticket,
    )
    refresh = RefreshData(
        repository,
        SqliteRefreshLog(database_path),
        manage_ticket.current,
        MercadoPublicoSource,
        CompraAgilSource,
    )
    if insecure_no_auth() if insecure is None else insecure:
        manage_digest = build_manage_digest(repository, database_path, settings)
        threading.Thread(target=send_digest_weekly, args=(manage_digest,), daemon=True).start()
        return create_app(
            repository,
            SqliteAwardRepository(database_path),
            SqliteFollowRepository(database_path),
            SqliteTrackingRepository(database_path),
            ticket=manage_ticket,
            refresh=refresh,
            watchlist=SqliteWatchlistRepository(database_path),
            documents=SqliteDocumentRepository(database_path),
            changes=SqliteChangeLog(database_path),
            files=LocalFileStore(database_path.parent / "documents"),
            digest=manage_digest,
            calendar_feed=ManageCalendarFeed(open_secret_store(database_path.parent)),
            open_data=build_open_data(database_path, repository),
            insecure_no_auth=True,
        )

    access = build_access(database_path)
    bootstrap_owner(access, datetime.now())
    scope = OrganizationScope()
    follows: FollowRepository = scope.bind(
        lambda org_id: SqliteFollowRepository(_org_database(database_path, org_id))
    )
    tracking: TrackingRepository = scope.bind(
        lambda org_id: SqliteTrackingRepository(_org_database(database_path, org_id))
    )
    watchlist: WatchlistRepository = scope.bind(
        lambda org_id: SqliteWatchlistRepository(_org_database(database_path, org_id))
    )
    documents: DocumentRepository = scope.bind(
        lambda org_id: SqliteDocumentRepository(_org_database(database_path, org_id))
    )
    files: FileStore = scope.bind(
        lambda org_id: LocalFileStore(_org_documents(database_path, org_id))
    )
    manage_digest = scope.bind(
        lambda org_id: ManageDigest(
            SqliteSubscriptionRepository(_org_database(database_path, org_id)),
            _org_secrets(database_path, org_id),
            BuildDigest(
                FindMatchingTenders(repository),
                repository,
                SqliteFollowRepository(_org_database(database_path, org_id)),
            ),
            EmailDigestNotifier,
            settings.smtp,
        )
    )
    calendar_feed = scope.bind(
        lambda org_id: ManageCalendarFeed(_org_secrets(database_path, org_id))
    )
    profile_store: ProfileRepository = scope.bind(
        lambda org_id: SqliteProfileRepository(_org_database(database_path, org_id))
    )
    activity: ActivityLog = scope.bind(
        lambda org_id: SqliteActivityLog(_org_database(database_path, org_id))
    )
    proposals: ProposalRepository = scope.bind(
        lambda org_id: SqliteProposalRepository(_org_database(database_path, org_id))
    )
    threading.Thread(
        target=send_digest_weekly,
        args=(manage_digest, CHECK_EVERY_SECONDS, access, scope),
        daemon=True,
    ).start()
    return create_app(
        repository,
        SqliteAwardRepository(database_path),
        follows,
        tracking,
        ticket=manage_ticket,
        access=access,
        scope=scope,
        refresh=refresh,
        watchlist=watchlist,
        documents=documents,
        files=files,
        digest=manage_digest,
        calendar_feed=calendar_feed,
        profile_store=profile_store,
        activity=activity,
        proposals=proposals,
        changes=SqliteChangeLog(database_path),
        updates=None if team or update_check_off() else build_update_check(),
        open_data=build_open_data(database_path, repository),
        shared=team,
    )


def run_digest_cycle(
    manage: ManageDigest,
    at: datetime,
    access: ManageAccess | None = None,
    scope: OrganizationScope | None = None,
) -> None:
    if access is None or scope is None:
        manage.send(at)
        return
    for organization in access.organizations():
        try:
            with scope.use(organization.id):
                manage.send(at)
        except Exception as error:  # a failed org send must not stop the others
            print(f"weekly digest (org {organization.id}): {type(error).__name__}", file=sys.stderr)


def send_digest_weekly(
    manage: ManageDigest,
    check_every: float = CHECK_EVERY_SECONDS,
    access: ManageAccess | None = None,
    scope: OrganizationScope | None = None,
) -> None:
    """Runs next to the server: once an hour, sends the digest if the subscription is due."""
    while True:
        try:
            run_digest_cycle(manage, datetime.now(), access=access, scope=scope)
        except Exception as error:  # a failed send must not stop the loop
            print(f"weekly digest: {type(error).__name__}", file=sys.stderr)
        time.sleep(check_every)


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


def add_profile_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--keyword", action="append", default=[], help="repeatable")
    command.add_argument("--region", action="append", default=[], help="repeatable")
    command.add_argument("--segment", action="append", type=int, default=[], help="repeatable")
    command.add_argument("--region-code", action="append", default=[], help="e.g. 13; repeatable")
    command.add_argument("--commune", action="append", default=[], help="repeatable")
    command.add_argument("--agency-code", action="append", default=[], help="repeatable")
    command.add_argument("--rubro", action="append", default=[], help="8-digit class; repeatable")
    command.add_argument("--min-amount", type=float)
    command.add_argument("--max-amount", type=float)
    command.add_argument("--exclude", action="append", default=[], help="repeatable")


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
    quick = commands.add_parser("ingest-quick-buys", help="store the open Compra Ágil purchases")
    quick.add_argument("--db", type=Path, help="path of the SQLite database")
    bulk = commands.add_parser("import-bulk", help="load a monthly open-data tenders file")
    bulk.add_argument("file", type=Path, help="CSV extracted from a lic-da monthly zip")
    bulk.add_argument("--db", type=Path, help="path of the SQLite database")
    serve = commands.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--db", type=Path, help="path of the SQLite database")
    serve.add_argument(
        "--team",
        action="store_true",
        help="shared server: answer to any host name and ask for the organization name at setup"
        " (sign-in is always required)",
    )
    recover = commands.add_parser(
        "reset-owner-password",
        help="give an owner a one-time password (works on the local database file only)",
    )
    recover.add_argument("--username", required=True, help="username of the owner")
    recover.add_argument("--db", type=Path, help="path of the SQLite database")
    alert = commands.add_parser("alert", help="email the new tenders that match a profile")
    alert.add_argument("--to", required=True, help="recipient email address")
    add_profile_options(alert)
    alert.add_argument("--max-items", type=int, default=DEFAULT_MAX_ITEMS)
    alert.add_argument("--dry-run", action="store_true", help="print the email, send nothing")
    alert.add_argument("--db", type=Path, help="path of the SQLite database")
    digest = commands.add_parser(
        "digest", help="email a weekly summary of new tenders and deadlines"
    )
    digest.add_argument("--to", help="recipient email address")
    digest.add_argument(
        "--subscribed",
        action="store_true",
        help="send to the subscription saved in the web app, if it is due",
    )
    add_profile_options(digest)
    digest.add_argument("--dry-run", action="store_true", help="print the email, send nothing")
    digest.add_argument("--db", type=Path, help="path of the SQLite database")
    desktop = commands.add_parser("desktop", help="open Scout in its own window")
    where = desktop.add_mutually_exclusive_group()
    where.add_argument("--server", metavar="URL", help="open a team server (https) from now on")
    where.add_argument("--local", action="store_true", help="use only this computer from now on")
    where.add_argument(
        "--self-test",
        action="store_true",
        help="start the bundled server, check /health and exit without opening a window",
    )
    where.add_argument(
        "--reset-owner-password",
        metavar="USERNAME",
        help="give the owner of this computer's Scout a one-time password and exit",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        if args.command == "desktop":
            from scout.desktop import reset_desktop_owner, run_desktop, run_self_test

            if args.self_test:
                return run_self_test(settings)
            if args.reset_owner_password:
                return reset_desktop_owner(settings, args.reset_owner_password)
            return run_desktop(settings, server=args.server, local=args.local)
        database_path = args.db or settings.database_path
        if args.command == "reset-owner-password":
            return reset_owner_password(database_path, args.username, sys.stdout)
        database_path.parent.mkdir(parents=True, exist_ok=True)
        repository = SqliteTenderRepository(database_path)
        if args.command == "serve":
            app = build_app(repository, database_path, settings, team=args.team)
            uvicorn.run(app, host=args.host, port=args.port)
        elif args.command == "ingest-quick-buys":
            run_ingest_quick_buys(
                CompraAgilSource(
                    resolve_ticket(settings.ticket, open_secret_store(database_path.parent))
                ),
                repository,
                sys.stdout,
            )
        elif args.command == "import-bulk":
            run_import(repository, SqliteAwardRepository(database_path), args.file, sys.stdout)
        elif args.command == "digest" and args.subscribed:
            outcome = build_manage_digest(repository, database_path, settings).send(datetime.now())
            print(f"weekly digest: {outcome.value}")
        elif args.command == "digest":
            if not args.to:
                print("error: --to is required unless --subscribed is used", file=sys.stderr)
                return 2
            run_digest(
                repository,
                SqliteFollowRepository(database_path),
                None if args.dry_run else EmailDigestNotifier(settings.require_smtp()),
                args.to,
                profile_from_args(args),
                sys.stdout,
            )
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
