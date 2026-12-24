import csv
from collections.abc import Iterator, Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from scout.domain.award import Award, AwardLine
from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem
from scout.domain.text import normalize

ENCODING = "latin-1"
DELIMITER = ";"
MAX_FIELD_SIZE = 10_000_000

CURRENCIES = {
    "peso chileno": "CLP",
    "dolar": "USD",
    "unidad de fomento": "CLF",
    "utm": "UTM",
    "euro": "EUR",
}

REQUIRED_COLUMNS = frozenset(
    {
        "CodigoExterno", "Nombre", "Descripcion", "Estado", "CodigoOrganismo",
        "NombreOrganismo", "NombreUnidad", "ComunaUnidad", "RegionUnidad",
        "Moneda Adquisicion", "MontoEstimado", "FechaPublicacion", "FechaCierre",
        "Codigoitem", "CodigoProductoONU", "Rubro3", "Nombre linea Adquisicion",
        "Nombre producto genrico", "Cantidad",
    }
)  # fmt: skip

AWARD_COLUMNS = frozenset(
    {
        "CodigoExterno", "CodigoProveedor", "NombreProveedor", "Oferta seleccionada",
        "MontoLineaAdjudica", "Moneda de la Oferta", "CodigoOrganismo", "NombreOrganismo",
    }
)  # fmt: skip

LINE_COLUMNS = frozenset(
    {
        "CodigoExterno", "CodigoProveedor", "Oferta seleccionada", "CodigoProductoONU",
        "UnidadMedida", "CantidadAdjudicada", "MontoLineaAdjudica", "Moneda de la Oferta",
        "FechaAdjudicacion",
    }
)  # fmt: skip

Row = Mapping[str, str]


class BulkFileError(Exception):
    """The file is not a monthly tenders export this reader understands."""


def parse_amount(text: str) -> float | None:
    cleaned = text.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_date(text: str) -> datetime | None:
    cleaned = text.strip()
    if not cleaned:
        return None
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def parse_currency(text: str) -> str:
    cleaned = text.strip()
    return CURRENCIES.get(normalize(cleaned), cleaned)


def parse_item(row: Row) -> TenderItem | None:
    try:
        product_code = int(row["CodigoProductoONU"])
    except ValueError:
        return None
    name = row["Nombre linea Adquisicion"].strip() or row["Nombre producto genrico"].strip()
    return TenderItem(
        product_code=product_code,
        category=row["Rubro3"].strip(),
        name=name,
        quantity=parse_amount(row["Cantidad"]) or 0.0,
    )


def parse_tender(row: Row) -> TenderDetail:
    return TenderDetail(
        code=row["CodigoExterno"].strip(),
        name=row["Nombre"].strip(),
        description=row["Descripcion"].strip(),
        status=row["Estado"].strip(),
        buyer=Buyer(
            agency_code=row["CodigoOrganismo"].strip(),
            agency_name=" ".join(row["NombreOrganismo"].split()),
            unit_name=row["NombreUnidad"].strip(),
            region=row["RegionUnidad"].strip(),
            commune=row["ComunaUnidad"].strip(),
        ),
        currency=parse_currency(row["Moneda Adquisicion"]),
        estimated_amount=parse_amount(row["MontoEstimado"]),
        published_at=parse_date(row["FechaPublicacion"]),
        closes_at=parse_date(row["FechaCierre"]),
    )


def clean(raw: Mapping[str | None, str | list[str] | None]) -> dict[str, str]:
    """Short rows come back with None values and long rows with a None key."""
    return {
        key: value
        for key, value in ((k, v or "") for k, v in raw.items())
        if key is not None and isinstance(value, str)
    }


def read_tenders(path: Path) -> Iterator[TenderDetail]:
    """Yield one tender per code from a monthly open-data file.

    The file has one row per offer and line item, so rows are folded by tender
    code and line items are deduplicated by their item id.
    """
    csv.field_size_limit(MAX_FIELD_SIZE)
    tenders: dict[str, TenderDetail] = {}
    items: dict[str, dict[str, TenderItem]] = {}
    with path.open(encoding=ENCODING, newline="") as handle:
        reader = csv.DictReader(handle, delimiter=DELIMITER)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise BulkFileError(f"missing columns: {', '.join(sorted(missing))}")
        for raw in reader:
            row = clean(raw)
            code = row["CodigoExterno"].strip()
            if not code:
                continue
            if code not in tenders:
                tenders[code] = parse_tender(row)
                items[code] = {}
            item = parse_item(row)
            if item is not None:
                items[code].setdefault(row["Codigoitem"], item)
    for code, tender in tenders.items():
        yield replace(tender, items=tuple(items[code].values()))


SELECTED = "Seleccionada"
# Typing mistakes in the source reach 10^15 pesos. Anything above this is not a
# real award amount, so it is kept as a win but excluded from money totals.
MAX_PLAUSIBLE_AMOUNT = 500_000_000_000.0


def read_awards(path: Path) -> Iterator[Award]:
    """Yield what each supplier won per tender, summing the awarded lines.

    Only the supplier's trade name is kept: the legal name can be a person's
    name, and tax ids are never read.
    """
    csv.field_size_limit(MAX_FIELD_SIZE)
    totals: dict[tuple[str, str], Award] = {}
    with path.open(encoding=ENCODING, newline="") as handle:
        reader = csv.DictReader(handle, delimiter=DELIMITER)
        missing = AWARD_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise BulkFileError(f"missing columns: {', '.join(sorted(missing))}")
        for raw in reader:
            row = clean(raw)
            code = row["CodigoExterno"].strip()
            supplier = row["CodigoProveedor"].strip()
            if row["Oferta seleccionada"].strip() != SELECTED or not code or not supplier:
                continue
            amount = parse_amount(row["MontoLineaAdjudica"]) or 0.0
            key = (code, supplier)
            previous = totals.get(key)
            if previous is None:
                totals[key] = Award(
                    tender_code=code,
                    supplier_code=supplier,
                    supplier_name=row["NombreProveedor"].strip() or f"Proveedor {supplier}",
                    agency_code=row["CodigoOrganismo"].strip(),
                    agency_name=" ".join(row["NombreOrganismo"].split()),
                    amount=amount,
                    currency=parse_currency(row["Moneda de la Oferta"]),
                )
            else:
                totals[key] = replace(previous, amount=previous.amount + amount)
    for award in totals.values():
        if award.amount > MAX_PLAUSIBLE_AMOUNT:
            award = replace(award, amount=0.0)
        yield award


def read_award_lines(path: Path) -> Iterator[AwardLine]:
    """Yield each awarded line with what was paid per unit, as the amount over the quantity.

    Lines without a positive quantity or amount, a product code or an award date say
    nothing about a unit price and are skipped. A file without the line columns yields
    nothing, so the rest of the import still works.
    """
    csv.field_size_limit(MAX_FIELD_SIZE)
    with path.open(encoding=ENCODING, newline="") as handle:
        reader = csv.DictReader(handle, delimiter=DELIMITER)
        if LINE_COLUMNS - set(reader.fieldnames or ()):
            return
        for raw in reader:
            line = parse_award_line(clean(raw))
            if line is not None:
                yield line


def parse_award_line(row: Row) -> AwardLine | None:
    code = row["CodigoExterno"].strip()
    supplier = row["CodigoProveedor"].strip()
    if row["Oferta seleccionada"].strip() != SELECTED or not code or not supplier:
        return None
    quantity = parse_amount(row["CantidadAdjudicada"])
    amount = parse_amount(row["MontoLineaAdjudica"])
    awarded = parse_date(row["FechaAdjudicacion"])
    if not quantity or quantity <= 0 or not amount or not 0 < amount <= MAX_PLAUSIBLE_AMOUNT:
        return None
    if awarded is None:
        return None
    try:
        product_code = int(row["CodigoProductoONU"])
    except ValueError:
        return None
    return AwardLine(
        tender_code=code,
        supplier_code=supplier,
        product_code=product_code,
        unit=normalize(row["UnidadMedida"]),
        quantity=quantity,
        unit_price=amount / quantity,
        currency=parse_currency(row["Moneda de la Oferta"]),
        awarded_on=awarded.date(),
    )
