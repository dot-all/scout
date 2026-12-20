import io
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scout import cli
from scout.adapters.persistence.sqlite import SqliteTenderRepository
from scout.adapters.secrets.file_store import EncryptedFileStore
from scout.config import Settings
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


def build_team_clients(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, TestClient, TestClient, TestClient]:
    monkeypatch.setattr(cli, "open_secret_store", EncryptedFileStore)
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones escolares"))
    repository.save(make_tender("T-2", "Servicio de aseo"))
    repository.save(make_tender("T-3", "Transporte comunal"))
    app = cli.build_app(
        repository, db_path, Settings(database_path=db_path, ticket=None, smtp=None), team=True
    )

    owner = TestClient(app)
    assert (
        owner.post(
            "/auth/setup",
            json={"username": "ana", "password": PASSWORD, "organization": "Org A"},
            headers=WRITE,
        ).status_code
        == 200
    )
    for username, role in (("marta", "manager"), ("luis", "analyst"), ("vera", "viewer")):
        assert (
            owner.post(
                "/users",
                json={"username": username, "password": PASSWORD, "role": role},
                headers=WRITE,
            ).status_code
            == 201
        )

    manager = TestClient(app)
    assert (
        manager.post(
            "/auth/login", json={"username": "marta", "password": PASSWORD}, headers=WRITE
        ).status_code
        == 200
    )
    analyst = TestClient(app)
    assert (
        analyst.post(
            "/auth/login", json={"username": "luis", "password": PASSWORD}, headers=WRITE
        ).status_code
        == 200
    )
    viewer = TestClient(app)
    assert (
        viewer.post(
            "/auth/login", json={"username": "vera", "password": PASSWORD}, headers=WRITE
        ).status_code
        == 200
    )
    return owner, manager, analyst, viewer


def test_profile_permissions_validation_and_org_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, manager, analyst, viewer = build_team_clients(tmp_path, monkeypatch)

    assert owner.get("/profile").json() == {}
    assert viewer.get("/profile").json() == {}

    assert analyst.put("/profile", json={"keywords": "pan"}, headers=WRITE).status_code == 403
    assert viewer.put("/profile", json={"keywords": "pan"}, headers=WRITE).status_code == 403

    assert manager.put("/profile", json=["not", "an", "object"], headers=WRITE).status_code == 422
    assert (
        manager.put(
            "/profile", content=b"{invalid", headers={**WRITE, "Content-Type": "application/json"}
        ).status_code
        == 422
    )
    big = json.dumps({"keywords": "x" * 21_000}).encode()
    assert (
        manager.put(
            "/profile", content=big, headers={**WRITE, "Content-Type": "application/json"}
        ).status_code
        == 413
    )

    payload = {
        "keywords": "pan, leche",
        "regions": [{"code": "13", "name": "RM"}],
        "minAmount": "500000",
    }
    assert manager.put("/profile", json=payload, headers=WRITE).status_code == 200
    assert owner.get("/profile").json() == payload
    assert analyst.get("/profile").json() == payload
    assert viewer.get("/profile").json() == payload

    created = owner.post("/organizations", json={"name": "Org B"}, headers=WRITE)
    assert created.status_code == 201
    assert owner.get("/profile").json() == {}
    assert owner.put("/profile", json={"keywords": "aseo"}, headers=WRITE).status_code == 200
    assert owner.get("/profile").json() == {"keywords": "aseo"}

    owner.post("/auth/organization", json={"organization_id": 1}, headers=WRITE)
    assert owner.get("/profile").json() == payload


def test_activity_records_user_actions_and_isolates_orgs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, manager, analyst, viewer = build_team_clients(tmp_path, monkeypatch)

    assert manager.put("/profile", json={"keywords": "pan"}, headers=WRITE).status_code == 200
    assert analyst.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 200
    assert (
        analyst.put(
            "/tenders/T-1/tracking",
            json={
                "note": "Revisar bases",
                "checklist": [{"label": "F30", "done": False}],
                "my_offer": 900000,
            },
            headers=WRITE,
        ).status_code
        == 200
    )
    assert (
        analyst.put("/follows/T-1/archive", json={"archived": True}, headers=WRITE).status_code
        == 204
    )
    assert (
        analyst.put("/follows/T-1/archive", json={"archived": False}, headers=WRITE).status_code
        == 204
    )
    assert (
        analyst.put(
            "/tenders/T-1/proposal", json={"note": "Buena oportunidad"}, headers=WRITE
        ).status_code
        == 200
    )
    assert (
        manager.post(
            "/tenders/T-1/proposal/approve", json={"note": "Adelante"}, headers=WRITE
        ).status_code
        == 200
    )
    assert analyst.delete("/follows/T-1", headers=WRITE).status_code == 204

    all_events = viewer.get("/activity?limit=20").json()
    actions = [(e["username"], e["action"], e["tender_code"], e["detail"]) for e in all_events]
    assert ("luis", "follow_removed", "T-1", "") in actions
    assert ("marta", "proposal_approved", "T-1", "Adelante") in actions
    assert ("luis", "proposal_created", "T-1", "Buena oportunidad") in actions
    assert ("luis", "follow_unarchived", "T-1", "") in actions
    assert ("luis", "follow_archived", "T-1", "") in actions
    assert ("luis", "tracking_updated", "T-1", "note, checklist, my_offer") in actions
    assert ("luis", "follow_set", "T-1", "saved") in actions
    assert ("marta", "profile_updated", "", "keywords") in actions

    tender_events = viewer.get("/tenders/T-1/activity").json()
    assert tender_events
    assert all(e["tender_code"] == "T-1" for e in tender_events)
    assert all(e["tender_name"] == "Colaciones escolares" for e in tender_events)
    assert viewer.get("/tenders/NOPE/activity").status_code == 404
    assert len(viewer.get("/activity?limit=2").json()) == 2

    owner.post("/organizations", json={"name": "Org B"}, headers=WRITE)
    assert owner.get("/activity").json() == []
    assert owner.get("/tenders/T-1/activity").json() == []


def test_proposal_lifecycle_self_approve_reject_and_org_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, manager, analyst, viewer = build_team_clients(tmp_path, monkeypatch)

    # Analyst proposes an unfollowed tender -> auto-followed as pending.
    created = analyst.put("/tenders/T-1/proposal", json={"note": "Buen margen"}, headers=WRITE)
    assert created.status_code == 200
    body = created.json()
    assert body["state"] == "pending"
    assert body["proposed_by"] == "luis"
    assert body["note"] == "Buen margen"
    follows = {f["tender_code"]: f["status"] for f in analyst.get("/follows").json()}
    assert follows["T-1"] == "pending"

    # Analyst and viewer cannot approve or reject.
    assert analyst.post("/tenders/T-1/proposal/approve", json={}, headers=WRITE).status_code == 403
    assert (
        analyst.post("/tenders/T-1/proposal/reject", json={"note": "no"}, headers=WRITE).status_code
        == 403
    )
    assert viewer.put("/tenders/T-2/proposal", json={"note": "x"}, headers=WRITE).status_code == 403
    assert viewer.post("/tenders/T-1/proposal/approve", json={}, headers=WRITE).status_code == 403

    # Pending list visible to all.
    pending = viewer.get("/proposals?state=pending").json()
    assert [p["tender_code"] for p in pending] == ["T-1"]
    assert viewer.get("/tenders/T-1/proposal").json()["state"] == "pending"
    assert viewer.get("/tenders/T-2/proposal").json() is None

    # Manager rejects -> follow stays pending, decision note stored.
    rejected = manager.post(
        "/tenders/T-1/proposal/reject", json={"note": "Falta stock"}, headers=WRITE
    )
    assert rejected.status_code == 200
    assert rejected.json()["state"] == "rejected"
    assert rejected.json()["decided_by"] == "marta"
    assert rejected.json()["decision_note"] == "Falta stock"
    follows = {f["tender_code"]: f["status"] for f in manager.get("/follows").json()}
    assert follows["T-1"] == "pending"
    assert manager.post("/tenders/T-1/proposal/approve", json={}, headers=WRITE).status_code == 409

    # Analyst re-proposes after rejection -> replaces as pending.
    replaced = analyst.put(
        "/tenders/T-1/proposal", json={"note": "Stock confirmado"}, headers=WRITE
    )
    assert replaced.status_code == 200
    assert replaced.json()["state"] == "pending"
    assert replaced.json()["decided_by"] is None
    assert replaced.json()["decision_note"] == ""

    # Manager approves -> follow becomes applied.
    approved = manager.post("/tenders/T-1/proposal/approve", json={}, headers=WRITE)
    assert approved.status_code == 200
    assert approved.json()["state"] == "approved"
    assert approved.json()["decided_by"] == "marta"
    follows = {f["tender_code"]: f["status"] for f in manager.get("/follows").json()}
    assert follows["T-1"] == "applied"
    assert manager.post("/tenders/T-1/proposal/reject", json={}, headers=WRITE).status_code == 409

    # Owner can propose and approve their own proposal.
    assert (
        owner.put("/tenders/T-2/proposal", json={"note": "Propia"}, headers=WRITE).status_code
        == 200
    )
    self_approved = owner.post("/tenders/T-2/proposal/approve", json={"note": "OK"}, headers=WRITE)
    assert self_approved.status_code == 200
    assert self_approved.json()["proposed_by"] == "ana"
    assert self_approved.json()["decided_by"] == "ana"

    # Org isolation.
    owner.post("/organizations", json={"name": "Org B"}, headers=WRITE)
    assert owner.get("/proposals").json() == []
    assert owner.get("/tenders/T-1/proposal").json() is None


def test_applied_status_requires_decide_bid_permission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, manager, analyst, _ = build_team_clients(tmp_path, monkeypatch)

    # Analyst cannot directly set follow to applied.
    denied = analyst.put("/follows/T-1", json={"status": "applied"}, headers=WRITE)
    assert denied.status_code == 403
    assert denied.json()["detail"] == "needs_approval"

    # Other statuses and tracking my_offer remain allowed for analyst.
    assert analyst.put("/follows/T-1", json={"status": "saved"}, headers=WRITE).status_code == 200
    assert analyst.put("/follows/T-1", json={"status": "pending"}, headers=WRITE).status_code == 200
    assert (
        analyst.put("/tenders/T-1/tracking", json={"my_offer": 500000}, headers=WRITE).status_code
        == 200
    )
    assert (
        analyst.put("/follows/T-1", json={"status": "discarded"}, headers=WRITE).status_code == 200
    )

    # Analyst cannot import applied rows when apply=true (preview still allowed).
    csv_bytes = io.BytesIO(b"code,status\nT-2,applied\n").getvalue()
    assert (
        analyst.post("/import/follows?apply=false", content=csv_bytes, headers=WRITE).status_code
        == 200
    )
    imp_denied = analyst.post("/import/follows?apply=true", content=csv_bytes, headers=WRITE)
    assert imp_denied.status_code == 403
    assert imp_denied.json()["detail"] == "needs_approval"
    auto_denied = analyst.post("/import/auto?apply=true", content=csv_bytes, headers=WRITE)
    assert auto_denied.status_code == 403
    assert auto_denied.json()["detail"] == "needs_approval"

    # Manager can set applied directly and import applied rows.
    assert manager.put("/follows/T-1", json={"status": "applied"}, headers=WRITE).status_code == 200
    assert (
        manager.post("/import/follows?apply=true", content=csv_bytes, headers=WRITE).status_code
        == 200
    )
    follows = {f["tender_code"]: f["status"] for f in manager.get("/follows").json()}
    assert follows["T-1"] == "applied"
    assert follows["T-2"] == "applied"


def test_local_mode_has_no_approval_enforcement_or_activity_side_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "open_secret_store", EncryptedFileStore)
    db_path = tmp_path / "scout.db"
    repository = SqliteTenderRepository(db_path)
    repository.save(make_tender("T-1", "Colaciones escolares"))
    app = cli.build_app(
        repository, db_path, Settings(database_path=db_path, ticket=None, smtp=None), team=False
    )
    client = TestClient(app)

    assert client.put("/follows/T-1", json={"status": "applied"}).status_code == 200
    assert client.put("/tenders/T-1/tracking", json={"note": "Local note"}).status_code == 200
    assert client.get("/activity").status_code == 404
    assert client.get("/proposals").status_code == 404
    assert client.get("/profile").status_code == 404


def test_index_html_i18n_keys_match_between_es_and_en() -> None:
    html = (
        Path(__file__).resolve().parents[3]
        / "src"
        / "scout"
        / "adapters"
        / "http"
        / "static"
        / "index.html"
    ).read_text(encoding="utf-8")
    match = re.search(
        r"const MESSAGES = \{\n  es: \{(.*?)\n  \},\n  en: \{(.*?)\n  \},\n\};", html, re.S
    )
    assert match is not None
    es_keys = set(re.findall(r'^    "([^"]+)":', match.group(1), re.M))
    en_keys = set(re.findall(r'^    "([^"]+)":', match.group(2), re.M))
    assert es_keys - en_keys == set()
    assert en_keys - es_keys == set()
