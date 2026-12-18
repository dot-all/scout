from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from scout.application.find_matching_tenders import FindMatchingTenders
from scout.domain.matching import Match
from scout.domain.profile import Profile
from scout.ports.tender_repository import TenderRepository

STATIC_DIRECTORY = Path(__file__).parent / "static"


class TenderOut(BaseModel):
    code: str
    name: str
    description: str
    status: str
    agency: str
    region: str
    currency: str
    estimated_amount: float | None
    published_at: datetime | None
    closes_at: datetime | None
    item_count: int
    matched_keywords: list[str]


class TenderPage(BaseModel):
    total: int
    items: list[TenderOut]


def to_output(found: Match) -> TenderOut:
    tender = found.tender
    return TenderOut(
        code=tender.code,
        name=tender.name,
        description=tender.description,
        status=tender.status,
        agency=tender.buyer.agency_name,
        region=tender.buyer.region,
        currency=tender.currency,
        estimated_amount=tender.estimated_amount,
        published_at=tender.published_at,
        closes_at=tender.closes_at,
        item_count=len(tender.items),
        matched_keywords=list(found.keywords),
    )


def create_app(repository: TenderRepository, now: Callable[[], datetime] = datetime.now) -> FastAPI:
    app = FastAPI(title="Scout")
    finder = FindMatchingTenders(repository)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/tenders")
    def tenders(
        keyword: Annotated[list[str] | None, Query()] = None,
        region: Annotated[list[str] | None, Query()] = None,
        segment: Annotated[list[int] | None, Query()] = None,
        min_amount: Annotated[float | None, Query(ge=0)] = None,
        open_only: bool = True,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> TenderPage:
        profile = Profile(
            keywords=tuple(keyword or ()),
            regions=tuple(region or ()),
            segments=tuple(segment or ()),
            min_amount=min_amount,
        )
        found = finder.run(profile)
        if open_only:
            moment = now()
            found = [m for m in found if not m.tender.closes_at or m.tender.closes_at >= moment]
        page = found[offset : offset + limit]
        return TenderPage(total=len(found), items=[to_output(item) for item in page])

    app.mount("/", StaticFiles(directory=STATIC_DIRECTORY, html=True), name="radar")
    return app
