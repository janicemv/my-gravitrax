"""Reads a GraviSheet .xlsx into plain data, ready for ``loader.load``."""

import io
import re
from decimal import Decimal
from pathlib import Path

from django.utils.text import slugify
from django.utils.translation import gettext_noop

HEADER_ROW, NAME_ROW = 1, 2
SET_FIRST_ROW, SET_FIRST_PIECE_COL = 5, 5
SETS_COLUMNS_END = 156  # EZ
TRACK_FIRST_ROW, TRACK_LAST_ROW = 6, 599

# The sheet marks a set's product line with the row's background color.
LINE_BY_COLOR = {"FFFCE5CD": "pro", "FFCCC0A9": "power", "FFA9BBCC": "skytrax"}
# Saved in English and translated when shown.
CATEGORY_NAMES = {
    "platforms": gettext_noop("Platforms"),
    "marbles": gettext_noop("Marbles"),
    "height": gettext_noop("Height"),
    "track": gettext_noop("Rails"),
    "tiles-and-inserts": gettext_noop("Tiles and inserts"),
    "core-elements": gettext_noop("Core elements"),
    "pro-elements": gettext_noop("PRO elements"),
    "power-elements": gettext_noop("POWER elements"),
    "skytrax-elements": gettext_noop("Skytrax elements"),
    "accessories": gettext_noop("Accessories"),
}
SET_CATEGORY_NAMES = {
    "GRAVITRAX STARTER SETS": gettext_noop("Starter and Action Sets"),
    "GRAVITRAX EXTENSIONS": gettext_noop("Extensions"),
    "GRAVITRAX THE GAME": gettext_noop("The Game"),
    "GRAVITRAX GO": gettext_noop("GO"),
    "GRAVITRAX ELEMENTS": gettext_noop("Elements"),
    "GRAVITRAX ACCESSORIES": gettext_noop("Accessories"),
}
# Piece groups that make a track count as PRO or POWER beyond their own category
# (same ranges as the sheet's PRO and POWER columns).
PRO_HEIGHT = {
    "Stacker Tower Closed",
    "Stacker Tower Open",
    "Short Wall",
    "Medium Wall",
    "Long Wall",
    "Balcony",
    "Double Balcony",
}
POWER_HEIGHT = {"Light Stacker Small", "Light Stacker"}
HYPERLINK = re.compile(r'HYPERLINK\(\s*"+([^"]+)"+', re.IGNORECASE)


def clean(value) -> str:
    return re.sub(r"\s+", " ", str(value)).strip() if value is not None else ""


def quantity(value, where, warnings) -> int:
    if value is None or clean(value) == "":
        return 0
    if isinstance(value, (int, float)) and value >= 0:
        return int(value)
    warnings.append(f"{where}: ignored value {value!r}")
    return 0


def link(formula_cell, value) -> str:
    """URL of a cell: a real hyperlink, a HYPERLINK() formula or a URL typed as text."""
    if formula_cell.hyperlink and formula_cell.hyperlink.target:
        return formula_cell.hyperlink.target
    match = HYPERLINK.search(str(getattr(formula_cell.value, "text", formula_cell.value) or ""))
    if match:
        return match.group(1)
    text = clean(value)
    return text if text.startswith(("http://", "https://")) else ""


def parse_pieces(values):
    pieces, category = [], ""
    for col in range(SET_FIRST_PIECE_COL, SETS_COLUMNS_END + 1):
        heading = clean(values.cell(HEADER_ROW, col).value)
        if heading:
            # Wide headings repeat their text to stay visible while scrolling.
            text = re.split(r"\s{3,}", str(values.cell(HEADER_ROW, col).value).strip())[0]
            category = slugify(text)
        name = clean(values.cell(NAME_ROW, col).value)
        pieces.append(
            {
                "slug": slugify(f"{category} {name}"),
                "name": name,
                "category": category,
                "is_marble": category == "marbles",
                "has_image": False,
                "column": col,
            }
        )
    return pieces


def parse_cost(formulas, values, row):
    raw = values.cell(row, 2).value
    if raw in (None, "", 0):
        return None, "USD"
    if isinstance(raw, str):
        number = re.sub(r"[^\d.]", "", raw)
        return (number or None), ("EUR" if "€" in raw else "USD")
    euro = "€" in formulas.cell(row, 2).number_format
    return str(Decimal(str(raw))), ("EUR" if euro else "USD")


def parse_sets(formulas, values, pieces, warnings):
    categories, sets, category = [], [], None
    for row in range(SET_FIRST_ROW, values.max_row + 1):
        name = clean(values.cell(row, 1).value)
        if not name:
            continue
        if name.isupper():
            title = SET_CATEGORY_NAMES.get(name)
            if title is None:  # custom sets and the length notes below them
                break
            category = slugify(title)
            categories.append({"slug": category, "name": title})
            continue
        contents = {}
        for piece in pieces:
            count = quantity(values.cell(row, piece["column"]).value, f"Set Contents, row {row}", warnings)
            if count:
                contents[piece["slug"]] = count
        cost, currency = parse_cost(formulas, values, row)
        label = clean(name.replace("🚫", ""))
        sets.append(
            {
                "slug": slugify(f"{category} {label}"),
                "name": label,
                "category": category,
                "line": LINE_BY_COLOR.get(formulas.cell(row, 1).fill.fgColor.rgb, "core"),
                "discontinued": "🚫" in name,
                "cost": cost,
                "currency": currency,
                "video_url": link(formulas.cell(row, 1), None),
                "contents": contents,
            }
        )
    return categories, sets


def parse_tracks(formulas, values, pieces, warnings, first_col=2):
    """Read track rows. ``first_col`` is the column of the preview image."""
    any_marble, needed = first_col + 17, []
    others = [p for p in pieces if not p["is_marble"] and p["category"] != "accessories"]
    platforms = [p for p in others if p["category"] == "platforms"]
    columns = {first_col + 11 + i: p for i, p in enumerate(platforms)}
    columns |= {any_marble + 1 + i: p for i, p in enumerate(others[len(platforms) :])}

    for row in range(TRACK_FIRST_ROW, min(values.max_row, TRACK_LAST_ROW) + 1):

        def text(offset, row=row):
            value = clean(values.cell(row, first_col + offset).value)
            return "" if value.startswith("#") else value

        where = f"{values.title}, row {row}"
        contents = {}
        for col, piece in columns.items():
            count = quantity(values.cell(row, col).value, where, warnings)
            if count:
                contents[piece["slug"]] = count
        marbles = quantity(values.cell(row, any_marble).value, where, warnings)
        title, code = text(2), text(4)
        if not (contents or marbles or title or code):
            continue
        used = {p["slug"]: p for p in others if p["slug"] in contents}.values()
        needed.append(
            {
                "source_row": row,
                "contributor": text(1),
                "title": title,
                "video_url": link(formulas.cell(row, first_col + 3), text(3)),
                "app_code": code,
                "launch_url": link(formulas.cell(row, first_col + 5), text(5)),
                "image_url": link(formulas.cell(row, first_col), None),
                "notes": text(6),
                "notes_url": link(formulas.cell(row, first_col + 6), None),
                "marbles": marbles,
                "uses_pro": any(p["category"] == "pro-elements" or p["name"] in PRO_HEIGHT for p in used),
                "uses_power": any(p["category"] == "power-elements" or p["name"] in POWER_HEIGHT for p in used),
                "uses_skytrax": any(p["category"] == "skytrax-elements" for p in used),
                "contents": contents,
            }
        )
    return needed


def parse_owned(values, sets, warnings):
    """Quantities filled in on the 'Sets You Own' tab, by set slug."""
    by_name = {}
    for row in range(6, values.max_row + 1):
        name = clean(str(values.cell(row, 1).value or "").replace("🚫", ""))
        count = quantity(values.cell(row, 2).value, f"Sets You Own, row {row}", warnings) if name else 0
        if count:
            by_name[name] = count
    return {s["slug"]: by_name[s["name"]] for s in sets if s["name"] in by_name}


def save_images(formulas, pieces, folder: Path):
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)
    by_column = {p["column"]: p for p in pieces}
    for picture in formulas._images:
        start = picture.anchor._from
        piece = by_column.get(start.col + 1)
        if start.row != 2 or piece is None:
            continue
        with Image.open(io.BytesIO(picture._data())) as image:
            image = image.convert("RGBA")
            image.thumbnail((192, 192))
            image.save(folder / f"{piece['slug']}.webp", quality=80)
        piece["has_image"] = True


def parse(path, image_folder: Path | None = None) -> dict:
    from openpyxl import load_workbook

    warnings = []
    formulas, values = load_workbook(path), load_workbook(path, data_only=True)
    pieces = parse_pieces(values["Set Contents"])
    if image_folder:
        save_images(formulas["Set Contents"], pieces, image_folder)
    categories, sets = parse_sets(formulas["Set Contents"], values["Set Contents"], pieces, warnings)
    tracks = parse_tracks(formulas["Tracks to Build"], values["Tracks to Build"], pieces, warnings)
    owned = parse_owned(values["Sets You Own"], sets, warnings)
    used = list(dict.fromkeys(p["category"] for p in pieces))
    return {
        "piece_categories": [{"slug": s, "name": CATEGORY_NAMES.get(s, s)} for s in used],
        "pieces": [{k: v for k, v in p.items() if k != "column"} for p in pieces],
        "set_categories": categories,
        "sets": sets,
        "tracks": tracks,
        "owned": owned,
        "warnings": warnings,
    }
