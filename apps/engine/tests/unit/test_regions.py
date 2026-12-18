import pytest

from scout.domain.regions import REGIONS, find_region

OBSERVED_LABELS = {
    "Región Metropolitana de Santiago": "13",
    "Metropolitana": "13",
    "Región del Biobío ": "08",
    "Bío-Bío": "08",
    "Región de Valparaíso ": "05",
    "Región de la Araucanía": "09",
    "Araucanía": "09",
    "Región del Libertador General Bernardo O´Higgins": "06",
    "Lib. Gral. Bdo. O'Higgins": "06",
    "Región de los Lagos": "10",
    "Los Lagos": "10",
    "Región de Los Ríos": "14",
    "Región del Ñuble": "16",
    "Región Aysén del General Carlos Ibáñez del Campo": "11",
    "Aysén": "11",
    "Región de Magallanes y de la Antártica": "12",
    "Magallanes y Antártica": "12",
    "Región de Arica y Parinacota": "15",
    "Región de Tarapacá  ": "01",
    "Región de Antofagasta": "02",
    "Región de Atacama": "03",
    "Región de Coquimbo": "04",
    "Región del Maule": "07",
}


def test_there_are_sixteen_regions_with_unique_codes() -> None:
    assert len(REGIONS) == 16
    assert len({region.code for region in REGIONS}) == 16


@pytest.mark.parametrize(("label", "code"), OBSERVED_LABELS.items())
def test_finds_every_label_seen_in_the_open_data(label: str, code: str) -> None:
    region = find_region(label)

    assert region is not None
    assert region.code == code


@pytest.mark.parametrize("label", [None, "", "NA", "Región Inventada"])
def test_unknown_labels_return_none(label: str | None) -> None:
    assert find_region(label) is None
