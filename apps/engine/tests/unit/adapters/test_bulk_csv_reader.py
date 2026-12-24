import csv
from pathlib import Path

import pytest

from scout.adapters.sources.bulk_csv.reader import (
    AWARD_COLUMNS,
    LINE_COLUMNS,
    REQUIRED_COLUMNS,
    BulkFileError,
    parse_amount,
    parse_currency,
    read_award_lines,
    read_awards,
    read_tenders,
)

COLUMNS = sorted(REQUIRED_COLUMNS | AWARD_COLUMNS | LINE_COLUMNS) + [
    "RutProveedor",
    "RazonSocialProveedor",
]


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
        "RazonSocialProveedor": "JUAN PEREZ SOTO",
        "CodigoProveedor": "55",
        "NombreProveedor": "Panadería Don Juan",
        "Oferta seleccionada": "Seleccionada",
        "MontoLineaAdjudica": "1000",
        "Moneda de la Oferta": "Peso Chileno",
        "UnidadMedida": "Unidad",
        "CantidadAdjudicada": "1",
        "FechaAdjudicacion": "2025-12-01",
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


def test_awards_sum_the_selected_lines_per_tender_and_supplier(tmp_path: Path) -> None:
    rows = [
        make_row(Codigoitem="1", MontoLineaAdjudica="1000"),
        make_row(Codigoitem="2", MontoLineaAdjudica="500,5"),
        make_row(Codigoitem="1", CodigoProveedor="56", NombreProveedor="Otra"),
        make_row(**{"Oferta seleccionada": "No Seleccionada", "CodigoProveedor": "57"}),
    ]

    awards = list(read_awards(write_csv(tmp_path / "lic.csv", rows)))

    assert {(a.supplier_code, a.amount) for a in awards} == {("55", 1500.5), ("56", 1000.0)}
    first = next(a for a in awards if a.supplier_code == "55")
    assert (first.agency_code, first.currency) == ("102316", "CLP")


def test_awards_keep_the_trade_name_and_never_the_legal_name_or_tax_id(tmp_path: Path) -> None:
    [award] = read_awards(write_csv(tmp_path / "lic.csv", [make_row()]))

    assert award.supplier_name == "Panadería Don Juan"
    assert "PEREZ" not in repr(award)
    assert "99.538" not in repr(award)


def test_awards_need_the_expected_columns(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "lic.csv", [{"Otro": "x"}], columns=["Otro"])

    with pytest.raises(BulkFileError, match="missing columns"):
        list(read_awards(path))


def test_implausible_amounts_are_zeroed_but_the_award_is_kept(tmp_path: Path) -> None:
    rows = [make_row(MontoLineaAdjudica="7779240000000000")]

    [award] = read_awards(write_csv(tmp_path / "lic.csv", rows))

    assert award.supplier_code == "55"
    assert award.amount == 0.0


def test_rows_with_missing_or_extra_fields_do_not_break_the_import(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "lic.csv", [make_row(), make_row(CodigoExterno="9-9-LE25")])
    lines = path.read_text(encoding="latin-1").splitlines()
    lines[1] = ";".join(lines[1].split(";")[:10])
    lines[2] = lines[2] + ";extra;fields"
    path.write_text("\n".join(lines) + "\n", encoding="latin-1")

    tenders = list(read_tenders(path))
    awards = list(read_awards(path))

    assert [tender.code for tender in tenders] == ["2827-140-LR24", "9-9-LE25"]
    assert tenders[0].buyer.region == ""
    assert [award.tender_code for award in awards] == ["9-9-LE25"]


def test_a_line_awarded_in_part_is_priced_per_unit_awarded(tmp_path: Path) -> None:
    rows = [
        make_row(Codigoitem="1", Cantidad="10", CantidadAdjudicada="3", MontoLineaAdjudica="1200"),
        make_row(Codigoitem="2", CodigoProductoONU="50202301", MontoLineaAdjudica="800"),
    ]

    lines = list(read_award_lines(write_csv(tmp_path / "lic.csv", rows)))

    assert [(line.product_code, line.quantity, line.unit_price) for line in lines] == [
        (76121501, 3.0, 400.0),
        (50202301, 1.0, 800.0),
    ]
    assert (lines[0].unit, lines[0].currency, lines[0].awarded_on.isoformat()) == (
        "unidad",
        "CLP",
        "2025-12-01",
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"Oferta seleccionada": "No Seleccionada"},
        {"CantidadAdjudicada": ""},
        {"CantidadAdjudicada": "0"},
        {"MontoLineaAdjudica": ""},
        {"MontoLineaAdjudica": "0"},
        {"MontoLineaAdjudica": "7779240000000000"},
        {"FechaAdjudicacion": ""},
        {"CodigoProductoONU": "x"},
    ],
)
def test_lines_that_say_nothing_about_a_unit_price_are_skipped(
    tmp_path: Path, overrides: dict[str, str]
) -> None:
    path = write_csv(tmp_path / "lic.csv", [make_row(**overrides)])

    assert list(read_award_lines(path)) == []


def test_a_file_without_the_line_columns_still_imports_without_lines(tmp_path: Path) -> None:
    columns = [c for c in COLUMNS if c not in LINE_COLUMNS - AWARD_COLUMNS]
    row = {k: v for k, v in make_row().items() if k in columns}
    path = write_csv(tmp_path / "lic.csv", [row], columns=columns)

    assert list(read_award_lines(path)) == []
    assert len(list(read_awards(path))) == 1
