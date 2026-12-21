from datetime import datetime

from fastapi.testclient import TestClient

from scout.adapters.http.app import create_app
from scout.domain.follow import FollowStatus
from scout.domain.tender_detail import Buyer, TenderDetail
from tests.unit.fakes import (
    FakeAwardRepository,
    FakeDocumentRepository,
    FakeFileStore,
    FakeFollowRepository,
    FakeRepository,
    FakeTrackingRepository,
)

NOW = datetime(2026, 12, 19, 12, 0)


def build_client() -> tuple[TestClient, FakeFileStore]:
    repository = FakeRepository()
    repository.save(
        TenderDetail(
            code="t1",
            name="Buses",
            description="",
            status="Publicada",
            buyer=Buyer("1", "Municipalidad", "U", "RM"),
            currency="CLP",
            closes_at=datetime(2027, 2, 1, 12, 0),
        )
    )
    follows = FakeFollowRepository()
    follows.set_status("t1", FollowStatus.SAVED, NOW)
    files = FakeFileStore()
    app = create_app(
        repository,
        FakeAwardRepository(),
        follows,
        FakeTrackingRepository(),
        now=lambda: NOW,
        documents=FakeDocumentRepository(),
        files=files,
        insecure_no_auth=True,
    )
    return TestClient(app), files


def create(client: TestClient, **extra: object) -> dict[str, object]:
    body = {"name": "F30-1", "category": "tax", "channels": ["tender"], **extra}
    response = client.post("/documents", json=body)
    assert response.status_code == 201
    return response.json()  # type: ignore[no-any-return]


def test_a_document_is_created_listed_with_its_expiry_state_and_updated() -> None:
    client, _ = build_client()

    made = create(client, expires_on="2027-01-10")

    assert made["state"] == "soon"
    assert made["days_left"] == 22
    listed = client.get("/documents").json()
    assert [d["name"] for d in listed] == ["F30-1"]
    renamed = client.put(f"/documents/{made['id']}", json={"name": "F30", "category": "tax"})
    assert renamed.json()["name"] == "F30"
    assert renamed.json()["state"] == "none"


def test_a_file_can_be_uploaded_downloaded_and_is_removed_with_the_document() -> None:
    client, files = build_client()
    made = create(client)
    url = f"/documents/{made['id']}/file"

    uploaded = client.put(url, params={"filename": "Certificado ñ.pdf"}, content=b"%PDF-1")

    assert uploaded.json()["filename"] == "Certificado ñ.pdf"
    downloaded = client.get(url)
    assert downloaded.content == b"%PDF-1"
    assert "attachment" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert client.delete(f"/documents/{made['id']}").status_code == 204
    assert files.files == {}
    assert client.get(url).status_code == 404


def test_unsafe_empty_and_oversized_files_are_refused() -> None:
    client, _ = build_client()
    made = create(client)
    url = f"/documents/{made['id']}/file"

    assert client.put(url, params={"filename": "a.exe"}, content=b"x").status_code == 415
    assert client.put(url, params={"filename": "a.pdf"}, content=b"").status_code == 422
    big = b"x" * (10 * 1024 * 1024 + 1)
    assert client.put(url, params={"filename": "a.pdf"}, content=big).status_code == 413
    assert (
        client.put("/documents/zzz/file", params={"filename": "a.pdf"}, content=b"x").status_code
        == 404
    )


def test_alerts_list_documents_that_expire_before_a_followed_tender_closes() -> None:
    client, _ = build_client()
    expiring = create(client, expires_on="2027-01-10")
    create(client, name="Vigente", expires_on="2027-06-01")

    alerts = client.get("/documents-alerts").json()

    assert alerts == [
        {
            "document_id": expiring["id"],
            "name": "F30-1",
            "expires_on": "2027-01-10",
            "tender_codes": ["t1"],
        }
    ]


def test_documents_can_only_be_used_from_this_computer() -> None:
    client, _ = build_client()

    response = client.get("/documents", headers={"host": "scout.example.com"})

    assert response.status_code == 403


def test_a_pack_downloads_as_a_zip_and_is_404_when_nothing_is_ready() -> None:
    client, _ = build_client()
    made = create(client, channels=["agile"])
    assert client.get("/documents-pack/agile").status_code == 404
    client.put(f"/documents/{made['id']}/file", params={"filename": "f30.pdf"}, content=b"%PDF-1")

    response = client.get("/documents-pack/agile")

    assert response.headers["content-type"] == "application/zip"
    assert "scout-agile.zip" in response.headers["content-disposition"]
    assert response.content[:2] == b"PK"
    assert client.get("/documents-pack/tender").status_code == 404
    assert client.get("/documents-pack/other").status_code == 422
