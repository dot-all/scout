from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scout import cli
from scout.adapters.organization_scope import NoActiveOrganizationError, OrganizationScope
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.persistence.sqlite_awards import SqliteAwardRepository
from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.application.manage_digest import ManageDigest
from scout.config import Settings
from scout.domain.award import Award
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem

PASSWORD = "correct horse battery"
WRITE = {"X-Scout-Request": "1"}


def make_tender(code: str, name: str) -> TenderDetail:
    return TenderDetail(
        code=code,
        name=name,
        description="",
        status="Publicada",
        buyer=Buyer(
            agency_code="77",
            agency_name="Municipalidad",
            unit_name="U",
            region="Región Metropolitana de Santiago",
            commune="Santiago",
        ),
        currency="CLP",
        estimated_amount=1_000_000,
        closes_at=datetime.now() + timedelta(days=5),
        items=(TenderItem(product_code=50202301, category="Alimentos", name="Pan", quantity=1),),
    )


def make_settings(db_path: Path) -> Settings:
    return Settings(
        database_path=db_path,
        ticket=None,
        smtp=None,
    )


def build_team_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, TestClient]:
    monkeypatch.setattr(cli, "open_secret_store", EncryptedFileStore)
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones"))
    repository.save(make_tender("T-2", "Buses"))
    awards = SqliteAwardRepository(db_path)
    awards.replace_awards(
        [Award("T-1", "SUP-1", "Proveedor Uno", "77", "Municipalidad", 500.0, "CLP")]
    )
    app = cli.build_app(repository, db_path, make_settings(db_path), team=True)
    return db_path, TestClient(app)


def test_organization_scope_lazily_caches_and_restores_context() -> None:
    scope = OrganizationScope()
    created: list[int] = []

    def factory(org_id: int) -> dict[str, int]:
        created.append(org_id)
        return {"id": org_id}

    proxy = scope.bind(factory)
    with pytest.raises(NoActiveOrganizationError):
        _ = proxy.get("id")

    with scope.use(1):
        assert proxy.get("id") == 1
        with scope.use(2):
            assert proxy.get("id") == 2
        assert proxy.get("id") == 1

    assert created == [1, 2]
    with pytest.raises(NoActiveOrganizationError):
        _ = proxy.get("id")


def test_data_and_storage_are_isolated_across_organizations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path, owner = build_team_app(tmp_path, monkeypatch)
    assert (
        owner.post(
            "/auth/setup",
            json={"username": "ana", "password": PASSWORD, "organization": "Org A"},
            headers=WRITE,
        ).status_code
        == 200
    )

    # Save follow, tracking, watchlist, document + file, digest subscription, SMTP in Org A.
    assert owner.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 200
    assert (
        owner.put(
            "/tenders/T-1/tracking",
            json={"note": "nota A", "checklist": [{"label": "F30", "done": True}]},
            headers=WRITE,
        ).status_code
        == 200
    )
    assert owner.put("/watchlist/SUP-1", headers=WRITE).status_code == 200
    doc_a = owner.post("/documents", json={"name": "Doc A", "category": "legal"}, headers=WRITE)
    assert doc_a.status_code == 201
    doc_a_id = doc_a.json()["id"]
    assert (
        owner.put(
            f"/documents/{doc_a_id}/file?filename=a.pdf",
            content=b"pdf-a",
            headers=WRITE,
        ).status_code
        == 200
    )
    assert (
        owner.put(
            "/settings/digest",
            json={"email": "a@example.com", "profile": {}},
            headers=WRITE,
        ).status_code
        == 200
    )
    assert (
        owner.put(
            "/settings/smtp",
            json={"host": "smtp.a.example", "port": 587, "sender": "a@example.com"},
            headers=WRITE,
        ).status_code
        == 200
    )

    # Create Org B and switch into it.
    created = owner.post("/organizations", json={"name": "Org B"}, headers=WRITE)
    assert created.status_code == 201
    org_b_id = created.json()["organization"]["id"]

    # Shared tenders and awards remain visible in Org B.
    assert {t["code"] for t in owner.get("/tenders").json()["items"]} == {"T-1", "T-2"}
    assert owner.get("/suppliers?query=uno").json()[0]["code"] == "SUP-1"

    # Org-scoped data starts empty in Org B.
    assert owner.get("/follows").json() == []
    assert owner.get("/tenders?view=saved").json()["total"] == 0
    assert owner.get("/tenders/T-1/tracking").json()["note"] == ""
    assert owner.get("/watchlist").json() == []
    assert owner.get("/documents").json() == []
    assert owner.get(f"/documents/{doc_a_id}/file").status_code == 404
    assert owner.get("/settings/digest").json()["subscribed"] is False
    assert owner.get("/settings/digest").json()["smtp"]["configured"] is False

    # Write Org B data and confirm files live under orgs/<N>/ (not root).
    assert owner.put("/follows/T-2", json={"status": "saved"}, headers=WRITE).status_code == 200
    doc_b = owner.post("/documents", json={"name": "Doc B", "category": "tax"}, headers=WRITE)
    doc_b_id = doc_b.json()["id"]
    owner.put(f"/documents/{doc_b_id}/file?filename=b.pdf", content=b"pdf-b", headers=WRITE)
    owner.put(
        "/settings/smtp",
        json={"host": "smtp.b.example", "port": 587, "sender": "b@example.com"},
        headers=WRITE,
    )

    org_b_dir = db_path.parent / "orgs" / str(org_b_id)
    assert (org_b_dir / "scout.db").is_file()
    assert (org_b_dir / "documents" / doc_b_id).read_bytes() == b"pdf-b"
    assert (org_b_dir / "secrets.enc").is_file()
    assert (org_b_dir / "secrets.key").is_file()
    assert (db_path.parent / "documents" / doc_a_id).read_bytes() == b"pdf-a"

    # Switching back to Org A restores Org A's exact state.
    assert (
        owner.post("/auth/organization", json={"organization_id": 1}, headers=WRITE).status_code
        == 200
    )
    assert [f["tender_code"] for f in owner.get("/follows").json()] == ["T-1"]
    assert owner.get("/tenders/T-1/tracking").json()["note"] == "nota A"
    assert [w["supplier_code"] for w in owner.get("/watchlist").json()] == ["SUP-1"]
    assert [d["name"] for d in owner.get("/documents").json()] == ["Doc A"]
    assert owner.get("/settings/digest").json()["smtp"]["host"] == "smtp.a.example"


def test_role_per_org_allows_owner_in_a_and_blocks_viewer_in_b(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, ana = build_team_app(tmp_path, monkeypatch)
    ana.post("/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE)
    org_b_id = ana.post("/organizations", json={"name": "Org B"}, headers=WRITE).json()[
        "organization"
    ]["id"]
    ana.post(
        "/users", json={"username": "beto", "password": PASSWORD, "role": "viewer"}, headers=WRITE
    )

    beto = TestClient(ana.app)
    beto.post("/auth/login", json={"username": "beto", "password": PASSWORD}, headers=WRITE)
    assert beto.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 403

    # Beto creates Org C where he is owner -> can write there.
    org_c_id = beto.post("/organizations", json={"name": "Org C"}, headers=WRITE).json()[
        "organization"
    ]["id"]
    assert beto.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 200

    # Switching back to Org B makes Beto a viewer again.
    beto.post("/auth/organization", json={"organization_id": org_b_id}, headers=WRITE)
    assert beto.get("/follows").json() == []
    assert beto.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 403
    assert org_c_id != org_b_id


def test_calendar_token_serves_only_its_own_organization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, owner = build_team_app(tmp_path, monkeypatch)
    owner.post("/auth/setup", json={"username": "ana", "password": PASSWORD}, headers=WRITE)
    owner.put("/follows/T-1", json={"status": "saved"}, headers=WRITE)
    token_a = owner.put("/settings/calendar", headers=WRITE).json()["token"]

    owner.post("/organizations", json={"name": "Org B"}, headers=WRITE)
    owner.put("/follows/T-2", json={"status": "saved"}, headers=WRITE)
    token_b = owner.put("/settings/calendar", headers=WRITE).json()["token"]

    # Request Org B's token while owner is signed into Org A.
    owner.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    public = TestClient(owner.app)

    cal_a = public.get(f"/calendar/{token_a}.ics")
    cal_b = public.get(f"/calendar/{token_b}.ics")
    cal_b_from_a = owner.get(f"/calendar/{token_b}.ics")

    assert cal_a.status_code == 200
    assert "UID:T-1@scout" in cal_a.text and "UID:T-2@scout" not in cal_a.text
    assert cal_b.status_code == 200
    assert "UID:T-2@scout" in cal_b.text and "UID:T-1@scout" not in cal_b.text
    assert cal_b_from_a.status_code == 200
    assert "UID:T-2@scout" in cal_b_from_a.text and "UID:T-1@scout" not in cal_b_from_a.text
    assert public.get("/calendar/unknown.ics").status_code == 404


def test_run_digest_cycle_iterates_all_organizations(tmp_path: Path) -> None:
    from scout.adapters.persistence.sqlite_users import SqliteSessionStore, SqliteUserRepository
    from scout.application.manage_access import ManageAccess

    class QuickHasher:
        def hash(self, password: str) -> str:
            return "h:" + password

        def verify(self, password: str, stored: str) -> bool:
            return stored == "h:" + password

    db_path = tmp_path / "t.db"
    access = ManageAccess(SqliteUserRepository(db_path), SqliteSessionStore(db_path), QuickHasher())
    access.setup_owner("ana", PASSWORD, datetime(2026, 12, 20, 12, 0))
    token, _ = access.login("ana", PASSWORD, datetime(2026, 12, 20, 12, 0))
    org_2_id = access.create_organization(
        token, "Org B", datetime(2026, 12, 20, 12, 0)
    ).organization.id

    seen: list[int] = []
    scope = OrganizationScope()

    class StubDigest:
        def __init__(self, org_id: int) -> None:
            self.org_id = org_id

        def send(self, at: datetime) -> None:
            seen.append(self.org_id)

    manage: ManageDigest = scope.bind(lambda org_id: StubDigest(org_id))  # type: ignore[arg-type, return-value]
    cli.run_digest_cycle(manage, datetime(2026, 12, 20, 12, 0), access=access, scope=scope)
    assert seen == [1, org_2_id]


def test_local_mode_works_without_organizations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "open_secret_store", EncryptedFileStore)
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones"))
    app = cli.build_app(repository, db_path, make_settings(db_path), team=False)
    client = TestClient(app)

    assert client.put("/follows/T-1", json={"status": "saved"}).status_code == 200
    assert [f["tender_code"] for f in client.get("/follows").json()] == ["T-1"]
    assert not (tmp_path / "orgs").exists()
