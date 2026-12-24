import shutil
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx

from scout.adapters.sources.bulk_csv.reader import (
    BulkFileError,
    read_award_lines,
    read_awards,
    read_tenders,
)
from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import TenderDetail
from scout.ports.open_data import (
    ByteProgress,
    MonthFile,
    OpenDataCancelled,
    OpenDataError,
    OpenDataFormatError,
)

MONTH_URL = "https://transparenciachc.blob.core.windows.net/lic-da/{month}.zip"
CHUNK = 256 * 1024
MAX_CSV_BYTES = 1_500_000_000
CONNECT_TIMEOUT = 20.0


class CsvMonthFile:
    """A monthly CSV on disk; closing removes the folder it lives in."""

    def __init__(self, csv_path: Path, folder: Path) -> None:
        self._csv_path = csv_path
        self._folder = folder

    def tenders(self) -> Iterator[TenderDetail]:
        try:
            yield from read_tenders(self._csv_path)
        except BulkFileError as error:
            raise OpenDataFormatError(str(error)) from error

    def awards(self) -> Iterator[Award]:
        try:
            yield from read_awards(self._csv_path)
        except BulkFileError as error:
            raise OpenDataFormatError(str(error)) from error

    def award_lines(self) -> Iterator[AwardLine]:
        try:
            yield from read_award_lines(self._csv_path)
        except BulkFileError as error:
            raise OpenDataFormatError(str(error)) from error

    def close(self) -> None:
        shutil.rmtree(self._folder, ignore_errors=True)


def open_archive(path: Path, folder: Path) -> MonthFile:
    """A downloaded or uploaded file, either the zip of a month or its CSV, as a MonthFile."""
    if not zipfile.is_zipfile(path):
        return CsvMonthFile(path, folder)
    csv_path = folder / "month.csv"
    try:
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if m.filename.lower().endswith(".csv")]
            if len(members) != 1 or members[0].file_size > MAX_CSV_BYTES:
                raise OpenDataFormatError("the zip does not hold one monthly csv")
            with archive.open(members[0]) as source, csv_path.open("wb") as target:
                shutil.copyfileobj(source, target)
    except (zipfile.BadZipFile, OSError) as error:
        shutil.rmtree(folder, ignore_errors=True)
        raise OpenDataFormatError("the zip cannot be read") from error
    except OpenDataFormatError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    path.unlink(missing_ok=True)
    return CsvMonthFile(csv_path, folder)


def open_uploaded(path: Path) -> MonthFile:
    return open_archive(path, path.parent)


class ChileCompraOpenData:
    def __init__(self, workdir: Path, client: httpx.Client | None = None) -> None:
        self._workdir = workdir
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(60.0, connect=CONNECT_TIMEOUT), follow_redirects=True
        )

    def fetch(
        self, month: str, on_progress: ByteProgress, cancelled: Callable[[], bool]
    ) -> MonthFile | None:
        if cancelled():
            raise OpenDataCancelled
        self._workdir.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="open-data-", dir=self._workdir))
        archive = folder / f"{month}.zip"
        try:
            with self._client.stream("GET", MONTH_URL.format(month=month)) as response:
                if response.status_code in (403, 404):
                    shutil.rmtree(folder, ignore_errors=True)
                    return None
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                done = 0
                with archive.open("wb") as target:
                    for chunk in response.iter_bytes(CHUNK):
                        if cancelled():
                            raise OpenDataCancelled
                        target.write(chunk)
                        done += len(chunk)
                        on_progress(done, total)
            return open_archive(archive, folder)
        except httpx.HTTPError as error:
            shutil.rmtree(folder, ignore_errors=True)
            raise OpenDataError(str(error)) from error
        except OSError as error:
            shutil.rmtree(folder, ignore_errors=True)
            raise OpenDataError(str(error)) from error
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
