"""Derive the small reference catalogs bundled with the engine.

Reads aggregate CSV exports of public purchase orders and keeps only codes and
names: no amounts, counts or tax ids.

    python scripts/build_catalogs.py CATEGORIES.csv AGENCIES.csv
"""

import csv
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "apps/engine/src/scout/domain/reference"


def build_segments(path: Path) -> list[tuple[str, str]]:
    names: dict[str, set[str]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            code = row["codigo_categoria"].strip()
            if len(code) != 8 or not code.isdigit():
                continue
            names.setdefault(code[:2], set()).add(row["categoria"].split(" / ")[0].strip())
    clashes = {code: found for code, found in names.items() if len(found) > 1}
    if clashes:
        raise SystemExit(f"segments with several names: {clashes}")
    return sorted((code, next(iter(found))) for code, found in names.items())


def build_rubros(path: Path) -> list[tuple[str, str, str, str]]:
    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            code = row["codigo_categoria"].strip()
            parts = [" ".join(part.split()) for part in row["categoria"].split(" / ")]
            if len(code) == 8 and code.isdigit() and len(parts) == 3 and all(parts):
                rows.append((code, parts[0], parts[1], parts[2]))
    return sorted(rows)


def build_agencies(path: Path) -> list[tuple[str, str, str]]:
    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            code = row["codigo_organismo"].strip()
            name = " ".join(row["nombre"].split())
            if code.isdigit() and name and name != "NA":
                rows.append((code, name, row["sector"].strip()))
    return sorted(rows, key=lambda item: int(item[0]))


def write(name: str, header: list[str], rows: list[tuple[str, ...]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def main() -> None:
    categories, agencies = Path(sys.argv[1]), Path(sys.argv[2])
    write("segments.csv", ["code", "name"], build_segments(categories))
    write("rubros.csv", ["code", "segment", "family", "name"], build_rubros(categories))
    write("agencies.csv", ["code", "name", "sector"], build_agencies(agencies))


if __name__ == "__main__":
    main()
