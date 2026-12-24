import json
import shutil
import tempfile
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from scout import __version__
from scout.adapters.http.access import install_access
from scout.adapters.http.access_models import AuthState
from scout.adapters.organization_scope import OrganizationScope
from scout.adapters.tabular.csv_codec import (
    CsvFormatError,
    DelimiterName,
    Grid,
    decode_csv,
    detect_kind,
    follows_from_grid,
    grid_from_rows,
    read_follows_csv,
    read_watchlist_csv,
    watchlist_from_grid,
    write_csv,
)
from scout.adapters.tabular.xlsx_reader import XlsxFormatError, is_xlsx, read_xlsx
from scout.adapters.tabular.xlsx_writer import write_xlsx, write_xlsx_workbook
from scout.application.build_pack import BuildPack
from scout.application.check_update import CheckUpdate
from scout.application.competitors import TrackCompetitors
from scout.application.export_data import ExportData
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.get_agency_profile import GetAgencyProfile
from scout.application.get_price_benchmark import GetPriceBenchmark
from scout.application.import_data import ImportFollows, ImportWatchlist
from scout.application.load_open_data import LoadOpenData, LoadStatus
from scout.application.manage_access import ManageAccess
from scout.application.manage_calendar_feed import ManageCalendarFeed
from scout.application.manage_digest import ManageDigest
from scout.application.manage_ticket import ManageTicket
from scout.application.ordering import Order, sort_matches
from scout.application.refresh_data import RefreshData, RefreshStatus
from scout.application.search_filters import SearchFilters
from scout.application.watchlist import ManageWatchlist, SupplierNotFoundError, WatchlistFullError
from scout.config import SmtpSettings
from scout.domain.access import ActiveUser, Permission, can
from scout.domain.activity import ActivityAction, ActivityEntry
from scout.domain.calendar import Deadline, Milestone, render_calendar
from scout.domain.catalogs import segments
from scout.domain.competitor import Winner
from scout.domain.document import (
    MAX_FILE_BYTES,
    Document,
    expiry_clashes,
    expiry_state,
    safe_extension,
)
from scout.domain.follow import FollowStatus
from scout.domain.matching import Match, find_matches
from scout.domain.post_mortem import Loss, review_losses
from scout.domain.profile import Profile
from scout.domain.proposal import Proposal, ProposalState
from scout.domain.regions import REGIONS
from scout.domain.rubro_search import search_rubros
from scout.domain.tabular import (
    MAX_IMPORT_BYTES,
    FollowImportRow,
    ImportReport,
    Language,
    Table,
    follows_template_table,
    parse_follow_status,
    watchlist_template_table,
)
from scout.domain.tender_change import TenderChange
from scout.domain.tracking import ChecklistItem, Criterion, Tracking
from scout.ports.activity_log import ActivityLog
from scout.ports.award_repository import AwardRepository
from scout.ports.change_log import ChangeLog
from scout.ports.document_repository import DocumentRepository
from scout.ports.file_store import FileStore
from scout.ports.follow_repository import FollowRepository
from scout.ports.notifier import NotificationError
from scout.ports.profile_repository import ProfileRepository
from scout.ports.proposal_repository import ProposalRepository
from scout.ports.secret_store import SecretStoreError
from scout.ports.tender_repository import TenderRepository
from scout.ports.ticket_verifier import TicketCheck
from scout.ports.tracking_repository import TrackingRepository
from scout.ports.watchlist_repository import WatchlistRepository

STATIC_DIRECTORY = Path(__file__).parent / "static"


class TenderOut(BaseModel):
    follow: str | None
    code: str
    name: str
    description: str
    status: str
    agency_code: str
    agency: str
    region: str
    commune: str
    currency: str
    estimated_amount: float | None
    published_at: datetime | None
    closes_at: datetime | None
    item_count: int
    item_names: list[str]
    rubro_classes: list[str]
    matched_keywords: list[str]
    match_scope: str
    kind: str


class ItemOut(BaseModel):
    product_code: int
    category: str
    name: str
    quantity: float


class AwardOut(BaseModel):
    supplier_code: str
    supplier_name: str
    amount: float
    currency: str


class ScheduleOut(BaseModel):
    visit_at: datetime | None
    visit_address: str
    questions_until: datetime | None
    answers_at: datetime | None
    technical_opening_at: datetime | None
    economic_opening_at: datetime | None
    estimated_award_at: datetime | None
    renewable: bool | None
    subcontracting: bool | None


class TenderDetailOut(BaseModel):
    code: str
    name: str
    description: str
    status: str
    agency_code: str
    agency: str
    unit: str
    region: str
    commune: str
    currency: str
    estimated_amount: float | None
    published_at: datetime | None
    closes_at: datetime | None
    items: list[ItemOut]
    awards: list[AwardOut]
    kind: str
    schedule: ScheduleOut | None = None


class WinnerOut(BaseModel):
    supplier_code: str
    supplier_name: str
    amount: float
    currency: str
    followed: bool


class TerritoryHintOut(BaseModel):
    supplier_code: str
    supplier_name: str
    wins: int


class TenderCompetitorsOut(BaseModel):
    winners: list[WinnerOut]
    territory: list[TerritoryHintOut]


class LostTenderOut(BaseModel):
    tender_code: str
    winners: list[WinnerOut]


class FollowIn(BaseModel):
    status: FollowStatus


class FollowOut(BaseModel):
    tender_code: str
    status: FollowStatus
    updated_at: datetime
    archived: bool | None = None


class ChangeOut(BaseModel):
    tender_code: str
    name: str
    field: str
    before: str
    after: str
    seen_at: datetime


CHANGE_WINDOW_DAYS = 14
MAX_PROFILE_BYTES = 20 * 1024


class ActivityOut(BaseModel):
    id: int
    at: datetime
    username: str
    action: str
    tender_code: str
    tender_name: str | None = None
    detail: str


class ProposalNoteIn(BaseModel):
    note: str = Field(default="", max_length=1000)


class ProposalOut(BaseModel):
    tender_code: str
    proposed_by: str
    proposed_at: datetime
    note: str
    state: ProposalState
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_note: str = ""


class ArchiveIn(BaseModel):
    archived: bool | None


class ChecklistItemModel(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    done: bool = False


class CriterionModel(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    weight: int = Field(ge=0, le=100)


class TrackingModel(BaseModel):
    note: str = Field(default="", max_length=5000)
    my_offer: float | None = Field(default=None, ge=0)
    loss_reason: Literal["", "document", "price", "deadline", "technical", "unknown"] = ""
    checklist: list[ChecklistItemModel] = Field(default_factory=list, max_length=50)
    criteria: list[CriterionModel] = Field(default_factory=list, max_length=10)


class TrackingSummaryOut(BaseModel):
    tender_code: str
    done: int
    total: int
    has_note: bool
    criteria: list[CriterionModel]


class DocumentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: Literal["tax", "legal", "technical", "other"] = "other"
    issued_on: date | None = None
    expires_on: date | None = None
    channels: list[Literal["tender", "direct", "agile"]] = Field(default_factory=list)


class DocumentOut(BaseModel):
    id: str
    name: str
    category: str
    issued_on: date | None
    expires_on: date | None
    channels: list[str]
    filename: str
    state: str
    days_left: int | None


class DocumentClashOut(BaseModel):
    document_id: str
    name: str
    expires_on: date
    tender_codes: list[str]


class LossReviewOut(BaseModel):
    lost: int
    reasons: dict[str, int]
    compared: int
    average_gap_percent: float | None


class RegionOut(BaseModel):
    code: str
    name: str


class SegmentOut(BaseModel):
    code: int
    name: str


class RubroOut(BaseModel):
    code: str
    name: str
    path: str
    kind: str
    reason: str


class RubroSearchOut(BaseModel):
    did_you_mean: str | None
    items: list[RubroOut]


class CommuneOut(BaseModel):
    name: str
    region_code: str | None
    tenders: int


class AgencyOut(BaseModel):
    code: str
    name: str
    tenders: int


class SupplierOut(BaseModel):
    code: str
    name: str
    amount: float
    tenders: int


class AgencyAwardsOut(BaseModel):
    code: str
    name: str
    amount: float
    tenders: int


class AgencyTopSupplierOut(BaseModel):
    supplier_code: str
    supplier_name: str
    tenders: int
    amount: float
    share_of_amount: float
    share_of_tenders: float


class PriceBenchmarkOut(BaseModel):
    product_code: int
    unit: str
    minimum: float
    typical_low: float
    median: float
    typical_high: float
    maximum: float
    lines: int
    tenders: int


class AgencyProfileOut(BaseModel):
    agency_code: str
    agency_name: str
    awards: int
    total_amount: float
    suppliers: int
    top_suppliers: list[AgencyTopSupplierOut]
    top_supplier_share: float


class TicketOut(BaseModel):
    configured: bool
    source: str | None
    hint: str | None


class OpenDataOut(BaseModel):
    state: str
    step: str | None
    month: str | None
    months_done: int
    months_total: int
    percent: int
    bytes_done: int
    bytes_total: int
    tenders: int
    awards: int
    skipped: list[str]
    problem: str | None
    free_mb: int
    download_mb_per_month: int
    stored_mb_per_month: int
    temp_mb: int


OPEN_DATA_DOWNLOAD_MB = 17
OPEN_DATA_STORED_MB = 12
OPEN_DATA_TEMP_MB = 300
OPEN_DATA_MAX_MONTHS = 24
OPEN_DATA_MAX_UPLOAD = 1_500_000_000


def open_data_out(status: LoadStatus) -> OpenDataOut:
    return OpenDataOut(
        state=status.state.value,
        step=status.step.value if status.step else None,
        month=status.month,
        months_done=status.months_done,
        months_total=status.months_total,
        percent=status.percent,
        bytes_done=status.bytes_done,
        bytes_total=status.bytes_total,
        tenders=status.tenders,
        awards=status.awards,
        skipped=list(status.skipped),
        problem=status.problem.value if status.problem else None,
        free_mb=shutil.disk_usage(tempfile.gettempdir()).free // 1_000_000,
        download_mb_per_month=OPEN_DATA_DOWNLOAD_MB,
        stored_mb_per_month=OPEN_DATA_STORED_MB,
        temp_mb=OPEN_DATA_TEMP_MB,
    )


class UpdateOut(BaseModel):
    current: str
    latest: str | None
    url: str | None
    available: bool


class RefreshOut(BaseModel):
    state: str
    step: str | None
    done: int
    total: int
    saved_tenders: int
    pending_tenders: int
    open_quick_buys: int
    problem: str | None
    finished_at: datetime | None


def refresh_out(status: RefreshStatus) -> RefreshOut:
    return RefreshOut(
        state=status.state.value,
        step=status.step.value if status.step else None,
        done=status.done,
        total=status.total,
        saved_tenders=status.saved_tenders,
        pending_tenders=status.pending_tenders,
        open_quick_buys=status.open_quick_buys,
        problem=status.problem.value if status.problem else None,
        finished_at=status.finished_at,
    )


class SettingsOut(BaseModel):
    storage: str
    ticket: TicketOut


class TicketIn(BaseModel):
    ticket: str = Field(min_length=8, max_length=200, pattern=r"^\S+$")


class TicketSaved(BaseModel):
    verified: bool
    ticket: TicketOut


class WatchedSupplierOut(BaseModel):
    supplier_code: str
    supplier_name: str
    added_at: datetime


class WatchedAwardOut(BaseModel):
    supplier_code: str
    supplier_name: str
    tender_code: str
    tender_name: str
    agency_name: str
    amount: float
    currency: str
    date: datetime | None


VOID_WINDOW_DAYS = 60
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "testserver"})
LOCAL_CLIENTS = frozenset({"127.0.0.1", "::1", "testclient"})


def require_local(request: Request) -> None:
    host = urlsplit("//" + (request.headers.get("host") or "")).hostname or ""
    client = request.client.host if request.client else ""
    if host not in LOCAL_HOSTS or client not in LOCAL_CLIENTS:
        raise HTTPException(403, "settings can only be changed from this computer")


class ProfileIn(BaseModel):
    keywords: list[str] = []
    exclude: list[str] = []
    region_codes: list[str] = []
    segments: list[int] = []
    rubro_codes: list[str] = []
    communes: list[str] = []
    agency_codes: list[str] = []
    min_amount: float | None = Field(default=None, ge=0)
    max_amount: float | None = Field(default=None, ge=0)

    def to_profile(self) -> Profile:
        return Profile(
            keywords=tuple(self.keywords),
            exclude_keywords=tuple(self.exclude),
            region_codes=tuple(self.region_codes),
            segments=tuple(self.segments),
            rubro_codes=tuple(self.rubro_codes),
            communes=tuple(self.communes),
            agency_codes=tuple(self.agency_codes),
            min_amount=self.min_amount,
            max_amount=self.max_amount,
        )


class DigestIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    profile: ProfileIn


class SmtpIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    username: str = Field(default="", max_length=254)
    password: str = Field(default="", max_length=512)
    sender: str = Field(min_length=3, max_length=254)
    sender_name: str = Field(default="", max_length=80, pattern=r"^[^\r\n]*$")


class SmtpOut(BaseModel):
    configured: bool
    source: str | None
    host: str | None
    sender: str | None
    sender_name: str | None


class DigestOut(BaseModel):
    subscribed: bool
    email: str | None
    last_sent_at: datetime | None
    smtp: SmtpOut


class CalendarFeedOut(BaseModel):
    token: str | None


class DigestSent(BaseModel):
    outcome: str


class TenderPage(BaseModel):
    total: int
    items: list[TenderOut]


class SkippedRowOut(BaseModel):
    row: int
    reason: str


class ImportReportOut(BaseModel):
    rows: int
    will_add: int
    will_update: int
    skipped: list[SkippedRowOut]


class ImportSectionOut(BaseModel):
    kind: Literal["follows", "watchlist"]
    sheet: str
    report: ImportReportOut


class AutoImportOut(BaseModel):
    sections: list[ImportSectionOut]
    ignored: list[str]


ExportFormat = Literal["csv", "xlsx"]

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _tabular_response(
    table: Table,
    filename_stem: str,
    fmt: ExportFormat,
    delimiter: DelimiterName = "comma",
) -> Response:
    if fmt == "xlsx":
        content = write_xlsx(table)
        media_type = XLSX_MEDIA_TYPE
    else:
        content = write_csv(table, delimiter=delimiter)
        media_type = "text/csv; charset=utf-8"
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename_stem}.{fmt}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _report_out(report: ImportReport) -> ImportReportOut:
    return ImportReportOut(
        rows=report.rows,
        will_add=report.will_add,
        will_update=report.will_update,
        skipped=[SkippedRowOut(row=s.row, reason=s.reason) for s in report.skipped],
    )


def _read_sheets(content: bytes) -> list[tuple[str, Grid]]:
    if is_xlsx(content):
        grids: list[tuple[str, Grid]] = []
        for name, rows in read_xlsx(content):
            try:
                grids.append((name, grid_from_rows(rows)))
            except CsvFormatError:
                continue
        if not grids:
            raise XlsxFormatError("The workbook has no data")
        return grids
    return [("", decode_csv(content))]


async def _read_import_body(request: Request) -> bytes:
    header = request.headers.get("content-length") or "0"
    declared = int(header) if header.isdigit() else 0
    if declared > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Import file exceeds the 1 MB limit")
    content = await request.body()
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Import file exceeds the 1 MB limit")
    return content


def to_output(found: Match, follow: str | None) -> TenderOut:
    tender = found.tender
    return TenderOut(
        follow=follow,
        code=tender.code,
        name=tender.name,
        description=tender.description,
        status=tender.status,
        agency_code=tender.buyer.agency_code,
        agency=tender.buyer.agency_name,
        region=tender.buyer.region,
        commune=tender.buyer.commune,
        currency=tender.currency,
        estimated_amount=tender.estimated_amount,
        published_at=tender.published_at,
        closes_at=tender.closes_at,
        item_count=len(tender.items),
        item_names=list(dict.fromkeys(i.name for i in tender.items))[:3],
        rubro_classes=list(dict.fromkeys(str(i.product_code // 100 * 100) for i in tender.items))[
            :5
        ],
        matched_keywords=list(found.keywords),
        match_scope=found.scope,
        kind=tender.kind,
    )


def create_app(
    repository: TenderRepository,
    awards: AwardRepository,
    follows: FollowRepository,
    tracking: TrackingRepository,
    now: Callable[[], datetime] = datetime.now,
    ticket: ManageTicket | None = None,
    watchlist: WatchlistRepository | None = None,
    documents: DocumentRepository | None = None,
    changes: ChangeLog | None = None,
    files: FileStore | None = None,
    digest: ManageDigest | None = None,
    calendar_feed: ManageCalendarFeed | None = None,
    refresh: RefreshData | None = None,
    access: ManageAccess | None = None,
    scope: OrganizationScope | None = None,
    profile_store: ProfileRepository | None = None,
    activity: ActivityLog | None = None,
    proposals: ProposalRepository | None = None,
    updates: CheckUpdate | None = None,
    open_data: LoadOpenData | None = None,
    shared: bool = False,
    insecure_no_auth: bool = False,
) -> FastAPI:
    """Without ``access`` the app has no sign-in at all, so that must be asked for explicitly
    with ``insecure_no_auth`` (tests and throwaway demos only)."""
    if access is None and not insecure_no_auth:
        raise ValueError("create_app needs access, or insecure_no_auth=True to run without sign-in")
    app = FastAPI(title="Scout")
    finder = FindMatchingTenders(repository)
    filters = SearchFilters(repository)
    agency_profiles = GetAgencyProfile(awards)
    price_benchmarks = GetPriceBenchmark(awards, lambda: now().date())
    exporter = ExportData(repository, follows, tracking, watchlist)
    follows_importer = ImportFollows(repository, follows, tracking)
    watchlist_importer: ImportWatchlist | None = None

    def current_user(request: Request) -> ActiveUser | None:
        return getattr(request.state, "user", None)

    def record_activity(
        request: Request,
        action: ActivityAction,
        tender_code: str = "",
        detail: str = "",
        at: datetime | None = None,
    ) -> None:
        if activity is None:
            return
        user = current_user(request)
        if user is None:
            return
        activity.record(at or now(), user.username, action, tender_code, detail)

    def ensure_applied_allowed(request: Request, status: FollowStatus) -> None:
        if status != FollowStatus.APPLIED:
            return
        user = current_user(request)
        if user is not None and not can(user.role, Permission.DECIDE_BID):
            raise HTTPException(status_code=403, detail="needs_approval")

    def ensure_import_allowed(
        request: Request, rows: Sequence[FollowImportRow], apply: bool
    ) -> None:
        if not apply:
            return
        user = current_user(request)
        if user is None or can(user.role, Permission.DECIDE_BID):
            return
        for item in rows:
            raw_status = (item.status or "").strip()
            if raw_status and parse_follow_status(raw_status) == FollowStatus.APPLIED:
                raise HTTPException(status_code=403, detail="needs_approval")

    def activity_out(entry: ActivityEntry) -> ActivityOut:
        tender = repository.get(entry.tender_code) if entry.tender_code else None
        return ActivityOut(
            id=entry.id,
            at=entry.at,
            username=entry.username,
            action=entry.action.value,
            tender_code=entry.tender_code,
            tender_name=tender.name if tender is not None else None,
            detail=entry.detail,
        )

    def proposal_out(value: Proposal) -> ProposalOut:
        return ProposalOut(
            tender_code=value.tender_code,
            proposed_by=value.proposed_by,
            proposed_at=value.proposed_at,
            note=value.note,
            state=value.state,
            decided_by=value.decided_by,
            decided_at=value.decided_at,
            decision_note=value.decision_note,
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    if open_data is not None:
        loader = open_data

        @app.get("/open-data", dependencies=[Depends(require_local)])
        def open_data_status() -> OpenDataOut:
            return open_data_out(loader.status())

        @app.post("/open-data", status_code=202, dependencies=[Depends(require_local)])
        def open_data_start(
            months: Annotated[int, Query(ge=1, le=OPEN_DATA_MAX_MONTHS)] = 12,
        ) -> OpenDataOut:
            return open_data_out(loader.start_months(months))

        @app.post("/open-data/file", status_code=202, dependencies=[Depends(require_local)])
        async def open_data_upload(request: Request) -> OpenDataOut:
            if loader.status().state.value == "running":
                raise HTTPException(status_code=409, detail="open_data_busy")
            folder = Path(tempfile.mkdtemp(prefix="open-data-upload-"))
            path = folder / "upload"
            size = 0
            try:
                with path.open("wb") as target:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > OPEN_DATA_MAX_UPLOAD:
                            raise HTTPException(status_code=413, detail="file_too_large")
                        target.write(chunk)
            except BaseException:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            return open_data_out(loader.start_file(path))

        @app.delete("/open-data", status_code=204, dependencies=[Depends(require_local)])
        def open_data_cancel() -> None:
            loader.cancel()

    if updates is not None:
        update_check = updates

        @app.get("/update")
        def update_status() -> UpdateOut:
            status = update_check.status()
            return UpdateOut(
                current=status.current,
                latest=status.latest,
                url=status.url,
                available=status.available,
            )

    if refresh is not None:
        updater = refresh

        @app.get("/refresh")
        def refresh_status() -> RefreshOut:
            return refresh_out(updater.status())

        @app.post("/refresh", status_code=202, dependencies=[Depends(require_local)])
        def refresh_start() -> RefreshOut:
            return refresh_out(updater.start())

    if ticket is not None:
        manage = ticket

        def ticket_out() -> TicketOut:
            state = manage.state()
            return TicketOut(configured=state.configured, source=state.source, hint=state.hint)

        @app.get("/settings", dependencies=[Depends(require_local)])
        def read_settings() -> SettingsOut:
            return SettingsOut(storage=manage.storage, ticket=ticket_out())

        @app.put("/settings/ticket", dependencies=[Depends(require_local)])
        def save_ticket(body: TicketIn) -> TicketSaved:
            try:
                result = manage.save(body.ticket)
            except SecretStoreError as error:
                raise HTTPException(503, str(error)) from error
            if result is TicketCheck.INVALID:
                raise HTTPException(422, "Mercado Público rechazó este ticket")
            return TicketSaved(verified=result is TicketCheck.VALID, ticket=ticket_out())

        @app.delete("/settings/ticket", status_code=204, dependencies=[Depends(require_local)])
        def remove_ticket() -> None:
            try:
                manage.remove()
            except SecretStoreError as error:
                raise HTTPException(503, str(error)) from error

    if digest is not None:
        mailing = digest

        def digest_out() -> DigestOut:
            subscription = mailing.subscription()
            smtp = mailing.smtp_state()
            return DigestOut(
                subscribed=subscription is not None,
                email=subscription.email if subscription else None,
                last_sent_at=subscription.last_sent_at if subscription else None,
                smtp=SmtpOut(
                    configured=smtp.configured,
                    source=smtp.source,
                    host=smtp.host,
                    sender=smtp.sender,
                    sender_name=smtp.sender_name,
                ),
            )

        @app.get("/settings/digest", dependencies=[Depends(require_local)])
        def read_digest() -> DigestOut:
            return digest_out()

        @app.put("/settings/digest", dependencies=[Depends(require_local)])
        def subscribe_digest(body: DigestIn) -> DigestOut:
            mailing.subscribe(body.email, body.profile.to_profile())
            return digest_out()

        @app.delete("/settings/digest", status_code=204, dependencies=[Depends(require_local)])
        def unsubscribe_digest() -> None:
            mailing.unsubscribe()

        @app.post("/settings/digest/send", dependencies=[Depends(require_local)])
        def send_digest() -> DigestSent:
            try:
                outcome = mailing.send(now(), force=True)
            except NotificationError as error:
                raise HTTPException(502, str(error)) from error
            return DigestSent(outcome=outcome.value)

        @app.put("/settings/smtp", dependencies=[Depends(require_local)])
        def save_smtp(body: SmtpIn) -> DigestOut:
            try:
                mailing.save_smtp(
                    SmtpSettings(
                        body.host,
                        body.port,
                        body.username or None,
                        body.password or None,
                        body.sender,
                        body.sender_name.strip() or None,
                    )
                )
            except SecretStoreError as error:
                raise HTTPException(503, str(error)) from error
            return digest_out()

        @app.delete("/settings/smtp", status_code=204, dependencies=[Depends(require_local)])
        def remove_smtp() -> None:
            mailing.remove_smtp()

    @app.get("/regions")
    def regions() -> list[RegionOut]:
        return [RegionOut(code=region.code, name=region.name) for region in REGIONS]

    @app.get("/segments")
    def segment_options() -> list[SegmentOut]:
        return [SegmentOut(code=int(segment.code), name=segment.name) for segment in segments()]

    @app.get("/rubros")
    def rubros(query: str = "", limit: Annotated[int, Query(ge=1, le=50)] = 15) -> RubroSearchOut:
        result = search_rubros(query, limit)
        return RubroSearchOut(
            did_you_mean=result.did_you_mean,
            items=[
                RubroOut(code=h.code, name=h.name, path=h.path, kind=h.kind, reason=h.reason)
                for h in result.hits
            ],
        )

    @app.get("/communes")
    def communes(
        query: str = "",
        region_code: Annotated[list[str] | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> list[CommuneOut]:
        found = filters.communes(query, tuple(region_code or ()), limit)
        return [
            CommuneOut(name=c.name, region_code=c.region_code, tenders=c.tenders) for c in found
        ]

    @app.get("/agencies")
    def agencies(
        query: str = "", limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> list[AgencyOut]:
        found = filters.agencies(query, limit)
        return [AgencyOut(code=a.code, name=a.name, tenders=a.tenders) for a in found]

    @app.get("/suppliers")
    def suppliers(query: str, limit: Annotated[int, Query(ge=1, le=50)] = 15) -> list[SupplierOut]:
        found = awards.find_suppliers(query, limit)
        return [
            SupplierOut(
                code=s.supplier_code, name=s.supplier_name, amount=s.amount, tenders=s.tenders
            )
            for s in found
        ]

    @app.get("/agencies/{agency_code}/suppliers")
    def agency_suppliers(
        agency_code: str, limit: Annotated[int, Query(ge=1, le=50)] = 10
    ) -> list[SupplierOut]:
        found = awards.top_suppliers(agency_code, limit)
        return [
            SupplierOut(
                code=s.supplier_code, name=s.supplier_name, amount=s.amount, tenders=s.tenders
            )
            for s in found
        ]

    @app.get("/price-benchmark/{product_code}")
    def price_benchmark(product_code: int) -> list[PriceBenchmarkOut]:
        return [PriceBenchmarkOut(**asdict(b)) for b in price_benchmarks.run(product_code)]

    @app.get("/agencies/{agency_code}/profile")
    def agency_profile(
        agency_code: str,
        rubro: Annotated[list[str] | None, Query()] = None,
    ) -> AgencyProfileOut:
        try:
            profile = agency_profiles.run(agency_code, rubro_codes=tuple(rubro or ()))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        if profile is None:
            raise HTTPException(status_code=404, detail="Agency has no awards")
        return AgencyProfileOut(
            agency_code=profile.agency_code,
            agency_name=profile.agency_name,
            awards=profile.awards,
            total_amount=profile.total_amount,
            suppliers=profile.suppliers,
            top_suppliers=[
                AgencyTopSupplierOut(
                    supplier_code=s.supplier_code,
                    supplier_name=s.supplier_name,
                    tenders=s.tenders,
                    amount=s.amount,
                    share_of_amount=s.share_of_amount,
                    share_of_tenders=s.share_of_tenders,
                )
                for s in profile.top_suppliers
            ],
            top_supplier_share=profile.top_supplier_share,
        )

    @app.get("/suppliers/{supplier_code}/agencies")
    def supplier_agencies(
        supplier_code: str, limit: Annotated[int, Query(ge=1, le=50)] = 10
    ) -> list[AgencyAwardsOut]:
        found = awards.top_agencies(supplier_code, limit)
        return [
            AgencyAwardsOut(
                code=g.agency_code, name=g.agency_name, amount=g.amount, tenders=g.tenders
            )
            for g in found
        ]

    @app.get("/tenders")
    def tenders(
        keyword: Annotated[list[str] | None, Query()] = None,
        region: Annotated[list[str] | None, Query()] = None,
        region_code: Annotated[list[str] | None, Query()] = None,
        commune: Annotated[list[str] | None, Query()] = None,
        agency_code: Annotated[list[str] | None, Query()] = None,
        segment: Annotated[list[int] | None, Query()] = None,
        rubro: Annotated[list[str] | None, Query()] = None,
        min_amount: Annotated[float | None, Query(ge=0)] = None,
        max_amount: Annotated[float | None, Query(ge=0)] = None,
        exclude: Annotated[list[str] | None, Query()] = None,
        kind: Literal["tender", "quick_buy"] | None = None,
        open_only: bool = True,
        view: Literal["radar", "saved", "discarded", "void"] = "radar",
        sort: Order = "relevance",
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> TenderPage:
        profile = Profile(
            keywords=tuple(keyword or ()),
            regions=tuple(region or ()),
            segments=tuple(segment or ()),
            rubro_codes=tuple(rubro or ()),
            min_amount=min_amount,
            max_amount=max_amount,
            exclude_keywords=tuple(exclude or ()),
            region_codes=tuple(region_code or ()),
            communes=tuple(commune or ()),
            agency_codes=tuple(agency_code or ()),
        )
        decided = {f.tender_code: f.status for f in follows.all()}
        if view == "radar":
            found = [
                m
                for m in finder.run(profile, open_at=now() if open_only else None)
                if decided.get(m.tender.code) != FollowStatus.DISCARDED
            ]
        elif view == "void":
            found = find_matches(
                profile,
                repository.list_void_closed(now() - timedelta(days=VOID_WINDOW_DAYS), now()),
            )
        else:
            stored = (
                repository.get(code)
                for code, status in decided.items()
                if (status != FollowStatus.DISCARDED) == (view == "saved")
            )
            found = [Match(tender, (), 0, "") for tender in stored if tender is not None]
        if kind is not None:
            found = [m for m in found if m.tender.kind == kind]
        found = sort_matches(found, sort)
        page = found[offset : offset + limit]
        return TenderPage(
            total=len(found),
            items=[
                to_output(
                    item, decided[item.tender.code].value if item.tender.code in decided else None
                )
                for item in page
            ],
        )

    def tracking_out(value: Tracking) -> TrackingModel:
        return TrackingModel(
            note=value.note,
            my_offer=value.my_offer,
            loss_reason=value.loss_reason,  # type: ignore[arg-type]
            checklist=[ChecklistItemModel(label=i.label, done=i.done) for i in value.checklist],
            criteria=[CriterionModel(name=c.name, weight=c.weight) for c in value.criteria],
        )

    @app.get("/tenders/{code}/tracking")
    def get_tracking(code: str) -> TrackingModel:
        if repository.get(code) is None:
            raise HTTPException(status_code=404, detail="Tender not found")
        return tracking_out(tracking.get(code))

    @app.put("/tenders/{code}/tracking")
    def put_tracking(code: str, body: TrackingModel, request: Request) -> TrackingModel:
        if repository.get(code) is None:
            raise HTTPException(status_code=404, detail="Tender not found")
        before = tracking.get(code)
        value = Tracking(
            tender_code=code,
            note=body.note,
            checklist=tuple(ChecklistItem(i.label.strip(), i.done) for i in body.checklist),
            my_offer=body.my_offer,
            loss_reason=body.loss_reason,
            criteria=tuple(Criterion(c.name.strip(), c.weight) for c in body.criteria),
        )
        at = now()
        tracking.save(value, at)
        changed = [
            field
            for field in ("note", "checklist", "my_offer", "loss_reason", "criteria")
            if getattr(before, field) != getattr(value, field)
        ]
        if changed:
            record_activity(request, ActivityAction.TRACKING_UPDATED, code, ", ".join(changed), at)
        return tracking_out(value)

    @app.get("/tracking")
    def tracking_summaries() -> list[TrackingSummaryOut]:
        return [
            TrackingSummaryOut(
                tender_code=t.tender_code,
                done=t.done_count,
                total=len(t.checklist),
                has_note=bool(t.note.strip()),
                criteria=[CriterionModel(name=c.name, weight=c.weight) for c in t.criteria],
            )
            for t in tracking.all()
        ]

    @app.get("/losses")
    def loss_review() -> LossReviewOut:
        losses = []
        for follow in follows.all():
            if follow.status != FollowStatus.LOST:
                continue
            notes = tracking.get(follow.tender_code)
            winners = awards.for_tender(follow.tender_code)
            amount = (
                winners[0].amount if len(winners) == 1 and winners[0].currency == "CLP" else None
            )
            losses.append(Loss(notes.loss_reason, notes.my_offer, amount))
        review = review_losses(losses)
        return LossReviewOut(
            lost=review.lost,
            reasons=review.reasons,
            compared=review.compared,
            average_gap_percent=review.average_gap_percent,
        )

    @app.get("/tenders/{code}/calendar.ics")
    def tender_calendar(code: str) -> Response:
        tender = repository.get(code)
        if tender is None or tender.closes_at is None:
            raise HTTPException(status_code=404, detail="Tender has no closing date")
        deadline = Deadline(tender.code, tender.name, tender.buyer.agency_name, tender.closes_at)
        return Response(
            render_calendar([deadline], now()),
            media_type="text/calendar",
            headers={"Content-Disposition": f'attachment; filename="scout-{tender.code}.ics"'},
        )

    def deadlines_response() -> Response:
        at = now()
        open_steps = {FollowStatus.SAVED, FollowStatus.PENDING, FollowStatus.APPLIED}
        deadlines = []
        milestones: list[Milestone] = []
        for follow in follows.all():
            tender = repository.get(follow.tender_code)
            if follow.status not in open_steps or tender is None or tender.closes_at is None:
                continue
            steps = (
                (
                    "visit",
                    "Visita a terreno",
                    tender.schedule.visit_at if tender.schedule else None,
                ),
                (
                    "questions",
                    "Fin de consultas",
                    tender.schedule.questions_until if tender.schedule else None,
                ),
            )
            milestones += [
                Milestone(tender.code, tender.name, tender.buyer.agency_name, key, label, when)
                for key, label, when in steps
                if when is not None and when >= at
            ]
            if tender.closes_at >= at:
                deadlines.append(
                    Deadline(tender.code, tender.name, tender.buyer.agency_name, tender.closes_at)
                )
        deadlines.sort(key=lambda d: d.closes_at)
        return Response(
            render_calendar(deadlines, at, milestones),
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="scout-plazos.ics"'},
        )

    @app.get("/calendar.ics", dependencies=[Depends(require_local)])
    def deadlines_calendar() -> Response:
        return deadlines_response()

    if calendar_feed is not None:
        feed = calendar_feed

        @app.get("/settings/calendar", dependencies=[Depends(require_local)])
        def read_calendar_feed() -> CalendarFeedOut:
            return CalendarFeedOut(token=feed.token())

        @app.put("/settings/calendar", dependencies=[Depends(require_local)])
        def create_calendar_feed() -> CalendarFeedOut:
            try:
                return CalendarFeedOut(token=feed.create())
            except SecretStoreError as error:
                raise HTTPException(503, str(error)) from error

        @app.delete("/settings/calendar", status_code=204, dependencies=[Depends(require_local)])
        def revoke_calendar_feed() -> None:
            feed.revoke()

        @app.get("/calendar/{token}.ics")
        def subscribed_calendar(token: str) -> Response:
            if access is not None and scope is not None:
                matched_organization_id: int | None = None
                for organization in access.organizations():
                    with scope.use(organization.id):
                        if feed.accepts(token):
                            matched_organization_id = organization.id
                if matched_organization_id is None:
                    raise HTTPException(status_code=404, detail="Not found")
                with scope.use(matched_organization_id):
                    return deadlines_response()
            if not feed.accepts(token):
                raise HTTPException(status_code=404, detail="Not found")
            return deadlines_response()

    if changes is not None:
        change_log = changes

        def change_out(change: TenderChange) -> ChangeOut:
            tender = repository.get(change.tender_code)
            return ChangeOut(
                tender_code=change.tender_code,
                name=tender.name if tender else change.tender_code,
                field=change.field,
                before=change.before,
                after=change.after,
                seen_at=change.seen_at,
            )

        @app.get("/changes")
        def recent_changes(
            days: Annotated[int, Query(ge=1, le=60)] = CHANGE_WINDOW_DAYS,
        ) -> list[ChangeOut]:
            followed = {f.tender_code for f in follows.all()}
            since = now() - timedelta(days=days)
            return [change_out(c) for c in change_log.since(since) if c.tender_code in followed]

        @app.get("/tenders/{code}/changes")
        def tender_changes(code: str) -> list[ChangeOut]:
            return [change_out(c) for c in change_log.for_tender(code)]

    @app.get("/follows")
    def list_follows() -> list[FollowOut]:
        return [
            FollowOut(
                tender_code=f.tender_code,
                status=f.status,
                updated_at=f.updated_at,
                archived=f.archived,
            )
            for f in follows.all()
        ]

    @app.put("/follows/{code}")
    def set_follow(code: str, body: FollowIn, request: Request) -> FollowOut:
        if repository.get(code) is None:
            raise HTTPException(status_code=404, detail="Tender not found")
        ensure_applied_allowed(request, body.status)
        at = now()
        follows.set_status(code, body.status, at)
        record_activity(request, ActivityAction.FOLLOW_SET, code, body.status.value, at)
        return FollowOut(tender_code=code, status=body.status, updated_at=at)

    @app.put("/follows/{code}/archive", status_code=204)
    def archive_follow(code: str, body: ArchiveIn, request: Request) -> None:
        if not follows.set_archived(code, body.archived):
            raise HTTPException(status_code=404, detail="Tender is not followed")
        action = (
            ActivityAction.FOLLOW_ARCHIVED
            if body.archived is True
            else ActivityAction.FOLLOW_UNARCHIVED
        )
        record_activity(request, action, code)

    @app.delete("/follows/{code}", status_code=204)
    def clear_follow(code: str, request: Request) -> None:
        existed = any(f.tender_code == code for f in follows.all())
        follows.remove(code)
        if existed:
            record_activity(request, ActivityAction.FOLLOW_REMOVED, code)

    if profile_store is not None:
        shared_profile = profile_store

        @app.get("/profile")
        def get_profile() -> dict[str, Any]:
            return shared_profile.get()

        @app.put("/profile")
        async def put_profile(request: Request) -> dict[str, Any]:
            header = request.headers.get("content-length") or "0"
            declared = int(header) if header.isdigit() else 0
            if declared > MAX_PROFILE_BYTES:
                raise HTTPException(status_code=413, detail="profile_too_large")
            raw = await request.body()
            if len(raw) > MAX_PROFILE_BYTES:
                raise HTTPException(status_code=413, detail="profile_too_large")
            try:
                payload = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                raise HTTPException(status_code=422, detail="invalid_profile") from error
            if not isinstance(payload, dict):
                raise HTTPException(status_code=422, detail="invalid_profile")
            before = shared_profile.get()
            changed = sorted(
                key for key in set(before) | set(payload) if before.get(key) != payload.get(key)
            )
            at = now()
            shared_profile.save(payload, at)
            if changed:
                record_activity(
                    request, ActivityAction.PROFILE_UPDATED, detail=", ".join(changed), at=at
                )
            return payload

    if activity is not None:
        events = activity

        @app.get("/activity")
        def recent_activity(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[ActivityOut]:
            return [activity_out(entry) for entry in events.recent(limit)]

        @app.get("/tenders/{code}/activity")
        def tender_activity(
            code: str, limit: Annotated[int, Query(ge=1, le=200)] = 50
        ) -> list[ActivityOut]:
            if repository.get(code) is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            return [activity_out(entry) for entry in events.for_tender(code, limit)]

    if proposals is not None:
        proposal_store = proposals

        @app.get("/proposals")
        def list_proposals(state: ProposalState | None = None) -> list[ProposalOut]:
            return [proposal_out(item) for item in proposal_store.list(state)]

        @app.get("/tenders/{code}/proposal")
        def get_proposal(code: str) -> ProposalOut | None:
            if repository.get(code) is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            found = proposal_store.get(code)
            return proposal_out(found) if found is not None else None

        @app.put("/tenders/{code}/proposal")
        def propose_bid(code: str, body: ProposalNoteIn, request: Request) -> ProposalOut:
            if repository.get(code) is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            user = current_user(request)
            if user is None:
                raise HTTPException(status_code=401, detail="sign_in_required")
            at = now()
            current_follow = next((f for f in follows.all() if f.tender_code == code), None)
            if current_follow is None or current_follow.status == FollowStatus.DISCARDED:
                follows.set_status(code, FollowStatus.PENDING, at)
            note = body.note.strip()
            proposal = Proposal(
                tender_code=code,
                proposed_by=user.username,
                proposed_at=at,
                note=note,
                state=ProposalState.PENDING,
            )
            proposal_store.save(proposal)
            record_activity(request, ActivityAction.PROPOSAL_CREATED, code, note[:200], at)
            return proposal_out(proposal)

        @app.post("/tenders/{code}/proposal/approve")
        def approve_proposal(
            code: str, request: Request, body: ProposalNoteIn | None = None
        ) -> ProposalOut:
            if repository.get(code) is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            existing = proposal_store.get(code)
            if existing is None:
                raise HTTPException(status_code=404, detail="Proposal not found")
            if existing.state != ProposalState.PENDING:
                raise HTTPException(status_code=409, detail="proposal_not_pending")
            user = current_user(request)
            if user is None:
                raise HTTPException(status_code=401, detail="sign_in_required")
            at = now()
            decision_note = body.note.strip() if body is not None else ""
            updated = Proposal(
                tender_code=existing.tender_code,
                proposed_by=existing.proposed_by,
                proposed_at=existing.proposed_at,
                note=existing.note,
                state=ProposalState.APPROVED,
                decided_by=user.username,
                decided_at=at,
                decision_note=decision_note,
            )
            proposal_store.save(updated)
            follows.set_status(code, FollowStatus.APPLIED, at)
            record_activity(
                request, ActivityAction.PROPOSAL_APPROVED, code, decision_note[:200], at
            )
            return proposal_out(updated)

        @app.post("/tenders/{code}/proposal/reject")
        def reject_proposal(
            code: str, request: Request, body: ProposalNoteIn | None = None
        ) -> ProposalOut:
            if repository.get(code) is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            existing = proposal_store.get(code)
            if existing is None:
                raise HTTPException(status_code=404, detail="Proposal not found")
            if existing.state != ProposalState.PENDING:
                raise HTTPException(status_code=409, detail="proposal_not_pending")
            user = current_user(request)
            if user is None:
                raise HTTPException(status_code=401, detail="sign_in_required")
            at = now()
            decision_note = body.note.strip() if body is not None else ""
            updated = Proposal(
                tender_code=existing.tender_code,
                proposed_by=existing.proposed_by,
                proposed_at=existing.proposed_at,
                note=existing.note,
                state=ProposalState.REJECTED,
                decided_by=user.username,
                decided_at=at,
                decision_note=decision_note,
            )
            proposal_store.save(updated)
            record_activity(
                request, ActivityAction.PROPOSAL_REJECTED, code, decision_note[:200], at
            )
            return proposal_out(updated)

    if documents is not None and files is not None:
        local = [Depends(require_local)]

        def document_out(value: Document) -> DocumentOut:
            state, days = expiry_state(value, now().date())
            return DocumentOut(
                id=value.id,
                name=value.name,
                category=value.category,
                issued_on=value.issued_on,
                expires_on=value.expires_on,
                channels=list(value.channels),
                filename=value.filename,
                state=state,
                days_left=days,
            )

        def from_input(identifier: str, body: DocumentIn, filename: str) -> Document:
            return Document(
                identifier,
                body.name.strip(),
                body.category,
                body.issued_on,
                body.expires_on,
                tuple(dict.fromkeys(body.channels)),
                filename,
            )

        @app.get("/documents", dependencies=local)
        def list_documents() -> list[DocumentOut]:
            return [document_out(d) for d in documents.all()]

        @app.post("/documents", status_code=201, dependencies=local)
        def add_document(body: DocumentIn) -> DocumentOut:
            created = from_input(uuid4().hex, body, "")
            documents.add(created)
            return document_out(created)

        @app.put("/documents/{document_id}", dependencies=local)
        def update_document(document_id: str, body: DocumentIn) -> DocumentOut:
            current = documents.get(document_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Document not found")
            changed = from_input(document_id, body, current.filename)
            documents.update(changed)
            return document_out(changed)

        @app.delete("/documents/{document_id}", status_code=204, dependencies=local)
        def delete_document(document_id: str) -> None:
            documents.remove(document_id)
            files.delete(document_id)

        @app.put("/documents/{document_id}/file", dependencies=local)
        async def upload_document(
            document_id: str, request: Request, filename: Annotated[str, Query(max_length=200)]
        ) -> DocumentOut:
            current = documents.get(document_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Document not found")
            if safe_extension(filename) is None:
                raise HTTPException(status_code=415, detail="File type not allowed")
            declared = int(request.headers.get("content-length") or 0)
            content = await request.body() if declared <= MAX_FILE_BYTES else b""
            if declared > MAX_FILE_BYTES or len(content) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="File too large")
            if not content:
                raise HTTPException(status_code=422, detail="Empty file")
            files.save(document_id, content)
            changed = Document(
                current.id,
                current.name,
                current.category,
                current.issued_on,
                current.expires_on,
                current.channels,
                filename.strip(),
            )
            documents.update(changed)
            return document_out(changed)

        @app.get("/documents/{document_id}/file", dependencies=local)
        def download_document(document_id: str) -> Response:
            current = documents.get(document_id)
            content = files.read(document_id) if current is not None else None
            if current is None or content is None:
                raise HTTPException(status_code=404, detail="File not found")
            quoted = urllib.parse.quote(current.filename)
            return Response(
                content,
                media_type="application/octet-stream",
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{quoted}",
                    "X-Content-Type-Options": "nosniff",
                },
            )

        @app.get("/documents-pack/{channel}", dependencies=local)
        def download_pack(channel: Literal["tender", "direct", "agile"]) -> Response:
            pack = BuildPack(documents, files).run(channel, now().date())
            if not pack.included:
                raise HTTPException(status_code=404, detail="No documents ready for this kind")
            return Response(
                pack.content,
                media_type="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="scout-{channel}.zip"',
                    "X-Content-Type-Options": "nosniff",
                },
            )

        @app.get("/documents-alerts", dependencies=local)
        def document_alerts() -> list[DocumentClashOut]:
            at = now()
            closings = {}
            for follow in follows.all():
                if follow.status not in (
                    FollowStatus.SAVED,
                    FollowStatus.PENDING,
                    FollowStatus.APPLIED,
                ):
                    continue
                tender = repository.get(follow.tender_code)
                if tender is not None and tender.closes_at is not None and tender.closes_at >= at:
                    closings[tender.code] = tender.closes_at
            return [
                DocumentClashOut(
                    document_id=c.document.id,
                    name=c.document.name,
                    expires_on=c.document.expires_on,  # type: ignore[arg-type]
                    tender_codes=list(c.tender_codes),
                )
                for c in expiry_clashes(list(documents.all()), closings)
            ]

    if watchlist is not None:
        watchlist_service = ManageWatchlist(watchlist, awards, repository)

        @app.get("/watchlist")
        def list_watchlist() -> list[WatchedSupplierOut]:
            return [
                WatchedSupplierOut(
                    supplier_code=s.supplier_code,
                    supplier_name=s.supplier_name,
                    added_at=s.added_at,
                )
                for s in watchlist_service.all()
            ]

        @app.get("/watchlist/awards")
        def watchlist_awards(
            limit: Annotated[int, Query(ge=1, le=200)] = 50,
        ) -> list[WatchedAwardOut]:
            return [
                WatchedAwardOut(
                    supplier_code=a.supplier_code,
                    supplier_name=a.supplier_name,
                    tender_code=a.tender_code,
                    tender_name=a.tender_name,
                    agency_name=a.agency_name,
                    amount=a.amount,
                    currency=a.currency,
                    date=a.date,
                )
                for a in watchlist_service.recent_awards(limit)
            ]

        @app.put("/watchlist/{supplier_code}")
        def watch_supplier(supplier_code: str) -> WatchedSupplierOut:
            try:
                saved = watchlist_service.add(supplier_code, now())
            except SupplierNotFoundError as error:
                raise HTTPException(status_code=404, detail="Supplier not found") from error
            except WatchlistFullError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
            return WatchedSupplierOut(
                supplier_code=saved.supplier_code,
                supplier_name=saved.supplier_name,
                added_at=saved.added_at,
            )

        @app.delete("/watchlist/{supplier_code}", status_code=204)
        def unwatch_supplier(supplier_code: str) -> None:
            watchlist_service.remove(supplier_code)

        competitors = TrackCompetitors(watchlist, awards, follows)

        def winners_out(found: list[Winner]) -> list[WinnerOut]:
            return [
                WinnerOut(
                    supplier_code=w.supplier_code,
                    supplier_name=w.supplier_name,
                    amount=w.amount,
                    currency=w.currency,
                    followed=w.followed,
                )
                for w in found
            ]

        @app.get("/competitors/lost")
        def competitors_lost() -> list[LostTenderOut]:
            return [
                LostTenderOut(tender_code=item.tender_code, winners=winners_out(item.winners))
                for item in competitors.lost_tenders()
            ]

        @app.get("/tenders/{code}/competitors")
        def tender_competitors(code: str) -> TenderCompetitorsOut:
            tender = repository.get(code)
            if tender is None:
                raise HTTPException(status_code=404, detail="Tender not found")
            return TenderCompetitorsOut(
                winners=winners_out(competitors.winners(code)),
                territory=[
                    TerritoryHintOut(
                        supplier_code=h.supplier_code,
                        supplier_name=h.supplier_name,
                        wins=h.wins,
                    )
                    for h in competitors.territory(code, tender.buyer.agency_code)
                ],
            )

        watchlist_importer = ImportWatchlist(watchlist, awards)

        @app.get("/export/watchlist.{fmt}", dependencies=[Depends(require_local)])
        def export_watchlist(
            fmt: ExportFormat,
            delimiter: DelimiterName = "comma",
            lang: Language = "en",
        ) -> Response:
            return _tabular_response(exporter.watchlist(lang), "scout-watchlist", fmt, delimiter)

        @app.post("/import/watchlist", dependencies=[Depends(require_local)])
        async def import_watchlist(request: Request, apply: bool = False) -> ImportReportOut:
            content = await _read_import_body(request)
            try:
                rows = read_watchlist_csv(content)
            except CsvFormatError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
            return _report_out(watchlist_importer.run(rows, now(), apply=apply))

    @app.get("/export/saved.{fmt}", dependencies=[Depends(require_local)])
    def export_saved(
        fmt: ExportFormat,
        delimiter: DelimiterName = "comma",
        lang: Language = "en",
    ) -> Response:
        return _tabular_response(exporter.saved(lang), "scout-saved", fmt, delimiter)

    @app.get("/export/radar.{fmt}", dependencies=[Depends(require_local)])
    def export_radar(
        fmt: ExportFormat,
        keyword: Annotated[list[str] | None, Query()] = None,
        region: Annotated[list[str] | None, Query()] = None,
        region_code: Annotated[list[str] | None, Query()] = None,
        commune: Annotated[list[str] | None, Query()] = None,
        agency_code: Annotated[list[str] | None, Query()] = None,
        segment: Annotated[list[int] | None, Query()] = None,
        rubro: Annotated[list[str] | None, Query()] = None,
        min_amount: Annotated[float | None, Query(ge=0)] = None,
        max_amount: Annotated[float | None, Query(ge=0)] = None,
        exclude: Annotated[list[str] | None, Query()] = None,
        open_only: bool = True,
        sort: Order = "relevance",
        delimiter: DelimiterName = "comma",
        lang: Language = "en",
    ) -> Response:
        profile = Profile(
            keywords=tuple(keyword or ()),
            regions=tuple(region or ()),
            segments=tuple(segment or ()),
            rubro_codes=tuple(rubro or ()),
            min_amount=min_amount,
            max_amount=max_amount,
            exclude_keywords=tuple(exclude or ()),
            region_codes=tuple(region_code or ()),
            communes=tuple(commune or ()),
            agency_codes=tuple(agency_code or ()),
        )
        table = exporter.radar(profile, open_at=now() if open_only else None, sort=sort, lang=lang)
        return _tabular_response(table, "scout-opportunities", fmt, delimiter)

    @app.post("/import/follows", dependencies=[Depends(require_local)])
    async def import_follows(request: Request, apply: bool = False) -> ImportReportOut:
        content = await _read_import_body(request)
        try:
            rows = read_follows_csv(content)
        except CsvFormatError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        ensure_import_allowed(request, rows, apply)
        return _report_out(follows_importer.run(rows, now(), apply=apply))

    @app.get("/export/all.xlsx", dependencies=[Depends(require_local)])
    def export_all(lang: Language = "en") -> Response:
        content = write_xlsx_workbook([exporter.saved(lang), exporter.watchlist(lang)])
        return Response(
            content,
            media_type=XLSX_MEDIA_TYPE,
            headers={
                "Content-Disposition": 'attachment; filename="scout-data.xlsx"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.post("/import/auto", dependencies=[Depends(require_local)])
    async def import_auto(request: Request, apply: bool = False) -> AutoImportOut:
        content = await _read_import_body(request)
        try:
            sheets = _read_sheets(content)
        except (CsvFormatError, XlsxFormatError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        sections: list[ImportSectionOut] = []
        ignored: list[str] = []
        for sheet, grid in sheets:
            kind = detect_kind(grid[0])
            if kind == "follows":
                follow_rows = follows_from_grid(grid)
                ensure_import_allowed(request, follow_rows, apply)
                report = follows_importer.run(follow_rows, now(), apply=apply)
            elif kind == "watchlist" and watchlist_importer is not None:
                report = watchlist_importer.run(watchlist_from_grid(grid), now(), apply=apply)
            else:
                ignored.append(sheet)
                continue
            sections.append(ImportSectionOut(kind=kind, sheet=sheet, report=_report_out(report)))
        if not sections:
            raise HTTPException(status_code=422, detail="unrecognized_columns")
        return AutoImportOut(sections=sections, ignored=ignored)

    @app.get("/import/template/{kind}.csv")
    def import_template(
        kind: Literal["follows", "watchlist"],
        delimiter: DelimiterName = "comma",
        lang: Language = "en",
    ) -> Response:
        table = (
            follows_template_table(lang) if kind == "follows" else watchlist_template_table(lang)
        )
        return _tabular_response(table, f"scout-template-{kind}", "csv", delimiter)

    @app.get("/tenders/{code}")
    def tender_detail(code: str) -> TenderDetailOut:
        tender = repository.get(code)
        if tender is None:
            raise HTTPException(status_code=404, detail="Tender not found")
        return TenderDetailOut(
            code=tender.code,
            name=tender.name,
            description=tender.description,
            status=tender.status,
            agency_code=tender.buyer.agency_code,
            agency=tender.buyer.agency_name,
            unit=tender.buyer.unit_name,
            region=tender.buyer.region,
            commune=tender.buyer.commune,
            currency=tender.currency,
            estimated_amount=tender.estimated_amount,
            published_at=tender.published_at,
            closes_at=tender.closes_at,
            items=[
                ItemOut(
                    product_code=i.product_code,
                    category=i.category,
                    name=i.name,
                    quantity=i.quantity,
                )
                for i in tender.items
            ],
            awards=[
                AwardOut(
                    supplier_code=a.supplier_code,
                    supplier_name=a.supplier_name,
                    amount=a.amount,
                    currency=a.currency,
                )
                for a in awards.for_tender(code)
            ],
            kind=tender.kind,
            schedule=ScheduleOut(**asdict(tender.schedule)) if tender.schedule else None,
        )

    if access is not None:
        app.dependency_overrides[require_local] = lambda: None
        install_access(app, access, now, scope=scope, shared=shared)
    else:

        @app.get("/auth/state")
        def insecure_state() -> AuthState:
            return AuthState(mode="insecure", needs_setup=False, user=None)

    app.mount("/", StaticFiles(directory=STATIC_DIRECTORY, html=True), name="radar")
    return app
