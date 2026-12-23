import zipfile
from pathlib import Path

import httpx
import pytest

from scout.adapters.sources.bulk_csv.open_data import (
    ChileCompraOpenData,
    open_uploaded,
)
from scout.ports.open_data import OpenDataCancelled, OpenDataError, OpenDataFormatError
from tests.unit.adapters.test_bulk_csv_reader import make_row, write_csv


def zipped_month(folder: Path) -> bytes:
    csv_path = write_csv(folder / "lic_2026-11.csv", [make_row()])
    archive = folder / "2026-11.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.write(csv_path, "lic_2026-11.csv")
    return archive.read_bytes()


def feed_serving(workdir: Path, handler: httpx.MockTransport) -> ChileCompraOpenData:
    return ChileCompraOpenData(workdir / "work", httpx.Client(transport=handler))


def test_a_month_is_downloaded_unzipped_read_and_removed(tmp_path: Path) -> None:
    body = zipped_month(tmp_path)
    seen: list[tuple[int, int]] = []
    feed = feed_serving(tmp_path, httpx.MockTransport(lambda r: httpx.Response(200, content=body)))

    month = feed.fetch("2026-11", lambda done, total: seen.append((done, total)), lambda: False)

    assert month is not None
    assert [tender.code for tender in month.tenders()] == ["2827-140-LR24"]
    assert [award.supplier_code for award in month.awards()] == ["55"]
    assert seen and seen[-1][0] == len(body)
    month.close()
    assert list((tmp_path / "work").iterdir()) == []


def test_a_month_that_is_not_published_is_none(tmp_path: Path) -> None:
    feed = feed_serving(tmp_path, httpx.MockTransport(lambda r: httpx.Response(404)))
    assert feed.fetch("2026-06", lambda done, total: None, lambda: False) is None
    assert list((tmp_path / "work").iterdir()) == []


def test_a_network_failure_is_an_open_data_error(tmp_path: Path) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    feed = feed_serving(tmp_path, httpx.MockTransport(broken))
    with pytest.raises(OpenDataError):
        feed.fetch("2026-11", lambda done, total: None, lambda: False)
    assert list((tmp_path / "work").iterdir()) == []


def test_a_cancelled_download_leaves_nothing_behind(tmp_path: Path) -> None:
    body = zipped_month(tmp_path)
    feed = feed_serving(tmp_path, httpx.MockTransport(lambda r: httpx.Response(200, content=body)))
    with pytest.raises(OpenDataCancelled):
        feed.fetch("2026-11", lambda done, total: None, lambda: True)
    assert not (tmp_path / "work").exists() or list((tmp_path / "work").iterdir()) == []


def test_an_uploaded_zip_or_csv_is_read(tmp_path: Path) -> None:
    folder = tmp_path / "up"
    folder.mkdir()
    (folder / "upload").write_bytes(zipped_month(tmp_path))
    from_zip = open_uploaded(folder / "upload")
    assert len(list(from_zip.tenders())) == 1
    from_zip.close()

    other = tmp_path / "up2"
    other.mkdir()
    write_csv(other / "upload", [make_row()])
    from_csv = open_uploaded(other / "upload")
    assert len(list(from_csv.tenders())) == 1
    from_csv.close()
    assert not other.exists()


def test_a_file_with_other_columns_is_a_format_error(tmp_path: Path) -> None:
    folder = tmp_path / "up"
    folder.mkdir()
    write_csv(folder / "upload", [{"a": "1"}], columns=["a"])
    with pytest.raises(OpenDataFormatError):
        list(open_uploaded(folder / "upload").tenders())


def test_a_zip_without_a_csv_is_a_format_error(tmp_path: Path) -> None:
    folder = tmp_path / "up"
    folder.mkdir()
    with zipfile.ZipFile(folder / "upload", "w") as handle:
        handle.writestr("readme.txt", "hola")
    with pytest.raises(OpenDataFormatError):
        open_uploaded(folder / "upload")
