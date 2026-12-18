import re
from dataclasses import dataclass

from scout.domain.text import normalize


@dataclass(frozen=True)
class Region:
    code: str
    name: str
    aliases: tuple[str, ...] = ()


REGIONS: tuple[Region, ...] = (
    Region("15", "Arica y Parinacota"),
    Region("01", "Tarapacá"),
    Region("02", "Antofagasta"),
    Region("03", "Atacama"),
    Region("04", "Coquimbo"),
    Region("05", "Valparaíso"),
    Region("13", "Metropolitana de Santiago", ("Metropolitana", "Santiago")),
    Region(
        "06",
        "Libertador General Bernardo O'Higgins",
        ("Lib. Gral. Bdo. O'Higgins", "O'Higgins"),
    ),
    Region("07", "Maule"),
    Region("16", "Ñuble"),
    Region("08", "Biobío", ("Bío-Bío",)),
    Region("09", "La Araucanía", ("Araucanía",)),
    Region("14", "Los Ríos"),
    Region("10", "Los Lagos"),
    Region("11", "Aysén del General Carlos Ibáñez del Campo", ("Aysén",)),
    Region(
        "12",
        "Magallanes y de la Antártica Chilena",
        ("Magallanes y de la Antártica", "Magallanes y Antártica", "Magallanes"),
    ),
)

_PREFIX = re.compile(r"^region (de la |del |de )?")


def _key(text: str) -> str:
    plain = re.sub(r"[^a-z0-9 ]", "", normalize(text.replace("´", "")))
    return _PREFIX.sub("", plain).strip()


def _build_index() -> dict[str, Region]:
    index: dict[str, Region] = {}
    for region in REGIONS:
        for label in (region.name, *region.aliases):
            index[_key(label)] = region
    return index


_INDEX = _build_index()


def find_region(text: str | None) -> Region | None:
    if not text:
        return None
    return _INDEX.get(_key(text))
