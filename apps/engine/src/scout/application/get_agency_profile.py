from collections.abc import Sequence

from scout.domain.agency_profile import (
    AgencyProfile,
    build_agency_profile,
    rubro_product_ranges,
)
from scout.ports.award_repository import AwardRepository

DEFAULT_TOP_SUPPLIERS = 5


class GetAgencyProfile:
    def __init__(self, awards: AwardRepository) -> None:
        self._awards = awards

    def run(
        self,
        agency_code: str,
        rubro_codes: Sequence[str] = (),
        top_limit: int = DEFAULT_TOP_SUPPLIERS,
    ) -> AgencyProfile | None:
        if rubro_codes:
            rubro_product_ranges(rubro_codes)
        summary = self._awards.agency_summary(
            agency_code, rubro_codes=rubro_codes, top_limit=top_limit
        )
        if summary is None:
            return None
        return build_agency_profile(summary)
