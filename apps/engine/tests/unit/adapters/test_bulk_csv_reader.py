import csv
from pathlib import Path

import pytest

from scout.adapters.sources.bulk_csv.reader import (
    REQUIRED_COLUMNS,
    BulkFileError,
    parse_amount,
    parse_currency,
    read_tenders,
)

COLUMNS = sorted(REQUIRED_COLUMNS) + ["RutProveedor"]


def make_row(**overrides: str) -> dict[str, str]:
    row = {
        "CodigoExterno": "2827-140-LR24",
        "Nombre": "Servicio de barrido",
        "Descripcion": "Limpieza de calles",
        "Estado": "Adjudicada",
        "CodigoOrganismo": "102316",
        "NombreOrganismo": "I MUNICIPALIDAD  DE CONSTITUCION",
        "NombreUnidad": "MUNICIPAL",
        "ComunaUnidad": "Constitución",
        "RegionUnidad": "Región del Maule ",
        "Moneda Adquisicion": "Peso Chileno",
        "MontoEstimado": "2600000",
        "FechaPublicacion": "2025-10-10",
        "FechaCierre": "2025-11-25",
        "Codigoitem": "1",
        "CodigoProductoONU": "76121501",
        "Rubro3": "RECOLECCIÓN",
        "Nombre linea Adquisicion": "Recolección",
        "Nombre producto genrico": "RECOLECCIÓN GENERICA",
        "Cantidad": "1",
        "RutProveedor": "99.538.350-0",
    }
    return {**row, **overrides}


def write_csv(path: Path, rows: list[dict[str, str]], columns: list[str] = COLUMNS) -> Path:
    with path.open("w", encoding="latin-1", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_rows_of_the_same_tender_are_folded_into_one(tmp_path: Path) -> None:
    rows = [
        make_row(RutProveedor="1-9"),
        make_row(RutProveedor="2-7"),
        make_row(Codigoitem="2", CodigoProductoONU="76121502", RutProveedor="1-9"),
        make_row(CodigoExterno="9-9-LE25", Codigoitem="1"),
    ]

    tenders = list(read_tenders(write_csv(tmp_path / "lic.csv", rows)))

    assert [tender.code for tender in tenders] == ["2827-140-LR24", "9-9-LE25"]
    assert [item.product_code for item in tenders[0].items] == [76121501, 76121502]


def test_tender_fields_are_cleaned_and_decoded(tmp_path: Path) -> None:
    [tender] = read_tenders(write_csv(tmp_path / "lic.csv", [make_row()]))

    assert tender.buyer.agency_name == "I MUNICIPALIDAD DE CONSTITUCION"
    assert tender.buyer.commune == "Constitución"
    assert tender.buyer.region == "Región del Maule"
    assert tender.buyer.region_code == "07"
    assert tender.currency == "CLP"
    assert tender.estimated_amount == 2_600_000.0
    assert tender.closes_at is not None and tender.closes_at.isoformat() == "2025-11-25T00:00:00"
    assert tender.items[0].name == "Recolección"


def test_item_name_falls_back_to_the_generic_product_name(tmp_path: Path) -> None:
    row = make_row(**{"Nombre linea Adquisicion": ""})

    [tender] = read_tenders(write_csv(tmp_path / "lic.csv", [row]))

    assert tender.items[0].name == "RECOLECCIÓN GENERICA"


def test_rows_without_code_and_items_without_product_are_skipped(tmp_path: Path) -> None:
    rows = [make_row(CodigoExterno=""), make_row(CodigoProductoONU="")]

    [tender] = read_tenders(write_csv(tmp_path / "lic.csv", rows))

    assert tender.items == ()


def test_a_file_with_unexpected_columns_is_rejected(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "lic.csv", [{"Otro": "x"}], columns=["Otro"])

    with pytest.raises(BulkFileError, match="missing columns"):
        list(read_tenders(path))


@pytest.mark.parametrize(
    ("text", "expected"),
    [("2600000", 2_600_000.0), ("6,4e+09", 6.4e9), ("12,5", 12.5), ("", None), ("abc", None)],
)
def test_parse_amount(text: str, expected: float | None) -> None:
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Peso Chileno", "CLP"), ("Dolar", "USD"), ("Unidad de Fomento", "CLF"), ("Yen", "Yen")],
)
def test_parse_currency(text: str, expected: str) -> None:
    assert parse_currency(text) == expected
