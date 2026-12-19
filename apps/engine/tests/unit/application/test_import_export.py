from datetime import datetime

from scout.application.export_data import ExportData
from scout.application.import_data import ImportFollows, ImportWatchlist
from scout.domain.award import Award
from scout.domain.follow import FollowStatus
from scout.domain.profile import Profile
from scout.domain.tabular import FollowImportRow, WatchlistImportRow
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.tracking import ChecklistItem, Tracking
from scout.domain.watchlist import MAX_WATCHED_SUPPLIERS
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
    FakeWatchlistRepository,
)

NOW = datetime(2026, 12, 19, 12, 0)


def _tender(code: str, name: str = "Ambulancias") -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer("10", "Hospital", "U", "RM", "Santiago"),
        currency="CLP",
        estimated_amount=5000000.0,
        closes_at=datetime(2027, 2, 1, 12, 0),
    )


def test_export_data_saved_radar_and_watchlist() -> None:
    repo = FakeRepository()
    repo.save(_tender("t1", "Ambulancias"))
    repo.save(_tender("t2", "Buses"))
    follows = FakeFollowRepository()
    follows.set_status("t1", FollowStatus.APPLIED, NOW)
    follows.set_status("t2", FollowStatus.DISCARDED, NOW)
    tracking = FakeTrackingRepository()
    tracking.save(Tracking("t1", note="Listo", my_offer=4500000.0), NOW)
    wl = FakeWatchlistRepository()
    wl.add("76123456-7", "ACME", NOW)

    exporter = ExportData(repo, follows, tracking, wl)

    saved = exporter.saved()
    assert len(saved.rows) == 1
    assert saved.rows[0][0] == "t1"
    assert saved.rows[0][8] == 4500000.0
    assert saved.rows[0][10] == "Listo"

    radar = exporter.radar(Profile(keywords=("ambulancias",)), open_at=NOW)
    assert len(radar.rows) == 1
    assert radar.rows[0][0] == "t1"

    watchlist = exporter.watchlist()
    assert len(watchlist.rows) == 1
    assert watchlist.rows[0][0] == "76123456-7"


def test_import_follows_preview_and_apply_preserves_existing_data() -> None:
    repo = FakeRepository(["t1", "t2", "t3"])
    follows = FakeFollowRepository()
    follows.set_status("t1", FollowStatus.SAVED, NOW)
    follows.set_status("t3", FollowStatus.WON, NOW)
    tracking = FakeTrackingRepository()
    tracking.save(
        Tracking(
            "t1",
            note="Nota previa",
            checklist=(ChecklistItem("F30", True),),
            my_offer=900000.0,
        ),
        NOW,
    )
    importer = ImportFollows(repo, follows, tracking)
    rows = [
        FollowImportRow(2, "t1", "Postulé", "Nota nueva"),
        FollowImportRow(3, "t2", "saved", ""),
        FollowImportRow(4, "t2", "applied", "duplicada"),
        FollowImportRow(5, "missing", "saved", ""),
        FollowImportRow(6, "t3", "invalido", ""),
    ]

    preview = importer.run(rows, NOW, apply=False)
    assert preview.rows == 5
    assert preview.will_add == 1
    assert preview.will_update == 1
    assert [(s.row, s.reason) for s in preview.skipped] == [
        (4, "duplicate code"),
        (5, "unknown tender"),
        (6, "invalid status"),
    ]
    assert "t2" not in follows.follows
    assert follows.follows["t1"].status is FollowStatus.SAVED

    applied = importer.run(rows, NOW, apply=True)
    assert applied == preview
    assert follows.follows["t1"].status is FollowStatus.APPLIED
    assert follows.follows["t2"].status is FollowStatus.SAVED
    assert follows.follows["t3"].status is FollowStatus.WON
    updated_track = tracking.get("t1")
    assert updated_track.note == "Nota nueva"
    assert updated_track.my_offer == 900000.0
    assert updated_track.checklist == (ChecklistItem("F30", True),)


def test_import_watchlist_respects_limit_and_resolves_names() -> None:
    wl = FakeWatchlistRepository()
    for i in range(MAX_WATCHED_SUPPLIERS - 1):
        wl.add(f"s{i}", f"Supplier {i}", NOW)
    awards = FakeAwardRepository()
    awards.replace_awards([Award("t1", "s-new", "Desde Awards", "10", "Hospital", 1000.0, "CLP")])

    importer = ImportWatchlist(wl, awards)
    rows = [
        WatchlistImportRow(2, "s0", "Nombre Actualizado"),
        WatchlistImportRow(3, "s-new", ""),
        WatchlistImportRow(4, "s-over", "Excede limite"),
        WatchlistImportRow(5, "s0", "Duplicado"),
    ]

    preview = importer.run(rows, NOW, apply=False)
    assert preview.rows == 4
    assert preview.will_add == 1
    assert preview.will_update == 1
    assert [(s.row, s.reason) for s in preview.skipped] == [
        (4, "watchlist limit reached"),
        (5, "duplicate supplier_code"),
    ]
    assert "s-new" not in wl.suppliers

    applied = importer.run(rows, NOW, apply=True)
    assert applied == preview
    assert wl.suppliers["s0"].supplier_name == "Nombre Actualizado"
    assert wl.suppliers["s-new"].supplier_name == "Desde Awards"
    assert "s-over" not in wl.suppliers
    assert len(wl.suppliers) == MAX_WATCHED_SUPPLIERS


def test_a_blank_status_cell_means_saved() -> None:
    from datetime import datetime

    from scout.application.import_data import ImportFollows
    from scout.domain.tabular import FollowImportRow
    from tests.unit.fakes import (
        FakeFollowRepository,
        FakeRepository,
        FakeTrackingRepository,
        make_detail,
    )

    repository = FakeRepository()
    repository.save(make_detail("t1"))
    report = ImportFollows(repository, FakeFollowRepository(), FakeTrackingRepository()).run(
        [FollowImportRow(2, "t1", "", None)], datetime(2026, 12, 19), apply=True
    )

    assert report.will_add == 1 and not report.skipped
