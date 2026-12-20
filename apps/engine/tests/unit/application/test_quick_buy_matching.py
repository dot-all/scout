from datetime import datetime

from scout.application.build_digest import BuildDigest
from scout.application.find_matching_tenders import FindMatchingTenders
from scout.application.send_alerts import SendAlerts
from scout.domain.profile import Profile
from scout.domain.tender_detail import QUICK_BUY, Buyer, TenderDetail
from tests.unit.fakes import FakeAlertLog, FakeFollowRepository, FakeNotifier, FakeRepository

NOW = datetime(2026, 12, 19, 12, 0)
PROFILE = Profile(keywords=("buses",), segments=(78,), communes=("Maipú",))


def repository_with_a_quick_buy(region: str = "Metropolitana") -> FakeRepository:
    repository = FakeRepository()
    repository.save(
        TenderDetail(
            code="9-1-COT26",
            name="Arriendo de buses",
            description="",
            status="Publicada",
            buyer=Buyer("61.602.242-3", "Hospital", "U", region),
            currency="CLP",
            published_at=datetime(2026, 12, 17),
            closes_at=datetime(2027, 1, 5),
            kind=QUICK_BUY,
        )
    )
    return repository


def test_alerts_include_a_quick_buy_despite_rubro_and_commune_filters() -> None:
    finder = FindMatchingTenders(repository_with_a_quick_buy())
    alerts = SendAlerts(finder, FakeAlertLog(), FakeNotifier(), now=lambda: NOW)

    result = alerts.run("a@b.cl", PROFILE)

    assert [m.tender.code for m in result.batch] == ["9-1-COT26"]


def test_the_digest_includes_a_quick_buy_despite_rubro_and_commune_filters() -> None:
    repository = repository_with_a_quick_buy()
    builder = BuildDigest(FindMatchingTenders(repository), repository, FakeFollowRepository())

    digest = builder.run(PROFILE, NOW)

    assert [m.tender.code for m in digest.new_matches] == ["9-1-COT26"]


def test_a_quick_buy_without_region_passes_the_region_filter() -> None:
    finder = FindMatchingTenders(repository_with_a_quick_buy(region=""))
    profile = Profile(keywords=("buses",), regions=("Biobío",))

    assert [m.tender.code for m in finder.run(profile)] == ["9-1-COT26"]
