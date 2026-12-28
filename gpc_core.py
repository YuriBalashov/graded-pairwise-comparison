"""Core data and workbook helpers for the Graded Pairwise Comparison app.

The Streamlit UI imports this module so that workbook validation, randomization,
score mapping, and export can be tested independently of a running app.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from zipfile import ZipFile
from xml.etree import ElementTree
from hashlib import sha256
from io import BytesIO
import os
import random
from typing import Any, Iterable

from openpyxl import LXML, load_workbook
from openpyxl.styles import Alignment, Color, Font, PatternFill
from openpyxl.utils import get_column_letter


SCORE_HEADER = "T2–T1"
CANONICAL_COLUMNS = ["ID", "Source", "Translation 1", "Translation 2", SCORE_HEADER]

LIGHT_GREEN = "C6EFCE"
STRONG_GREEN = "A9D18E"
PEACH = "FCE4D6"


def _canonical_header(value: Any) -> str:
    """Normalize common variants of the five required headers."""

    text = "" if value is None else str(value).strip()
    compact = text.lower().replace(" ", "")
    aliases = {
        "id": "ID",
        "source": "Source",
        "translation1": "Translation 1",
        "translation2": "Translation 2",
        "t2–t1": SCORE_HEADER,
        "t2-t1": SCORE_HEADER,
        "t2−t1": SCORE_HEADER,
        "t2-t1score": SCORE_HEADER,
    }
    return aliases.get(compact, text)


# Bound work on the hosted service. The application accepts simple XLSX files.
MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 20_000


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _as_score(value: Any, points: int = 5) -> int | None:
    if _empty(value):
        return None
    try:
        number = Decimal(str(value))
    except (ValueError, InvalidOperation):
        number = None
    if (number is None or not number.is_finite() or number not in score_values(points)
            or isinstance(value, bool)):
        raise ValueError(f"Use a whole number from {-(points // 2)} to {points // 2} or leave blank.")
    return int(number)


def _id_key(value: Any) -> str:
    """Use a stable key without changing the stored Excel value."""

    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def validate_points(points: int) -> int:
    if type(points) is not int or points not in (3, 5, 7, 9):
        raise ValueError("The number of fixed points must be an odd integer from 3 through 9.")
    return points


def score_values(points: int = 5) -> list[int]:
    points = validate_points(points)
    half = points // 2
    return list(range(-half, half + 1))


def default_descriptions(points: int = 5) -> dict[int, str]:
    values = score_values(points)
    descriptions: dict[int, str] = {}
    for value in values:
        if value == 0:
            descriptions[value] = "No preference (tie)"
        elif value == -max(values):
            descriptions[value] = "much better: left"
        elif value == max(values):
            descriptions[value] = "much better: right"
        elif value < 0:
            descriptions[value] = "better: left"
        else:
            descriptions[value] = "better: right"
    return descriptions


def _open(data: bytes):
    if len(data) > MAX_BYTES:
        raise ValueError("Choose a workbook no larger than 10 MB.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            if (len(archive.infolist()) > 1000 or
                    sum(p.file_size for p in archive.infolist()) > 48 * 1024 * 1024):
                raise OverflowError
        book = load_workbook(BytesIO(data), rich_text=True)
        sheet = book.worksheets[0]
    except OverflowError:
        raise ValueError("Workbook is too large or complex. Use a simple XLSX.") from None
    except Exception:
        raise ValueError("Cannot read this file. Choose a valid, unprotected .xlsx workbook.") from None
    if sheet.max_row > MAX_ROWS + 1 or sheet.max_column > 256:
        raise ValueError("Use at most 20,000 rows of data and 256 columns on the first sheet.")
    if sheet.sheet_state != "visible":
        raise ValueError("The first worksheet must be visible.")
    return book, sheet


def _inspect(ws, points: int):
    validate_points(points)
    headers = [_canonical_header(c.value) for c in ws[1]]
    for column, name in enumerate(CANONICAL_COLUMNS, 1):
        if headers.count(name) != 1:
            raise ValueError(f"First sheet must have exactly one {name} column.")
        if headers[column - 1] != name:
            raise ValueError(f"First sheet, {get_column_letter(column)}1 must be {name}.")
    if any(area.min_col <= 5 for area in ws.merged_cells.ranges):
        raise ValueError("Unmerge cells in columns A–E of the first sheet before review.")

    records = []
    seen = set()
    gap = None
    for cells in ws.iter_rows(min_row=2, max_col=5):
        if all(_empty(c.value) for c in cells):
            gap = gap or cells[0].row
            continue
        if gap is not None:
            raise ValueError(f"First sheet, row {gap} is blank between segments.")
        for c in cells:
            if c.data_type in ("f", "e"):
                raise ValueError(f"First sheet, {c.coordinate} must contain a value, not a formula or error.")
            if c.column < 5 and _empty(c.value):
                raise ValueError(f"First sheet, {c.coordinate} is missing {CANONICAL_COLUMNS[c.column-1]}.")
        raw_id, source, t1, t2, raw_score = (c.value for c in cells)
        if type(raw_id) not in (str, int, float):
            raise ValueError(f"First sheet, {cells[0].coordinate} needs a numeric or text ID.")
        record_id = _id_key(raw_id)
        if record_id in seen:
            raise ValueError(f"First sheet, {cells[0].coordinate} repeats a segment ID.")
        seen.add(record_id)
        try:
            score = _as_score(raw_score, points)
        except ValueError as exc:
            raise ValueError(f"First sheet, {cells[4].coordinate}. {exc}") from None
        records.append(dict(id=record_id, id_value=raw_id, row=cells[0].row,
                            source=str(source), t1=str(t1), t2=str(t2), input_score=score))
    if not records:
        raise ValueError("The first worksheet contains no data rows.")
    return records, headers


def load_records(workbook_bytes: bytes, points: int = 5) -> tuple[list[dict[str, Any]], list[str]]:
    """Use the same reader and the same worksheet for inspection and output."""
    _, ws = _open(workbook_bytes)
    result = _inspect(ws, points)
    _require_free_column(ws)
    return result


def _require_free_column(sheet):
    if (any(area.min_col <= 6 <= area.max_col for area in sheet.merged_cells.ranges)
            or (sheet.max_column >= 6 and any(c.value is not None or c.comment or c.hyperlink
                                             or c.data_type == "inlineStr" for c in sheet["F"]))):
        raise ValueError("Column F must be empty for comments. Use the original five-column workbook and JSON to resume.")


def valid_comment(text):
    return (type(text) is str and len(text) <= 250 and
            all(c in "\t\n\r" or 32 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD
                or 0x10000 <= ord(c) <= 0x10FFFF for c in text))


def workbook_fingerprint(workbook_bytes: bytes) -> str:
    return sha256(workbook_bytes).hexdigest()


def build_display_orders(records: Iterable[dict[str, Any]], seed: str) -> dict[str, bool]:
    """Return ID -> left_is_t1. The decision is stable for a session and per segment."""

    orders: dict[str, bool] = {}
    for record in records:
        randomizer = random.Random(f"{seed}:{record['id']}")
        orders[record["id"]] = bool(randomizer.getrandbits(1))
    return orders


def display_score_from_output(output_score: int | None, left_is_t1: bool) -> int:
    if output_score is None:
        return 0
    return int(output_score) if left_is_t1 else -int(output_score)


def output_score_from_display(display_score: int, left_is_t1: bool) -> int:
    return int(display_score) if left_is_t1 else -int(display_score)


def _sample_palette(book):
    """Use the reference theme when its two accents match. Use fixed colors elsewhere."""
    try:
        scheme = ElementTree.fromstring(book.loaded_theme).find(".//{*}clrScheme")
        accents = {node.tag.split("}")[-1]: node[0].get("val") for node in scheme}
        return accents.get("accent6") == "4EA72E" and accents.get("accent2") == "E97132"
    except (ElementTree.ParseError, TypeError, IndexError):
        return False


THEME_FILLS = {STRONG_GREEN: (9, 0.3999755851924192), LIGHT_GREEN: (9, 0.7999816888943144),
               PEACH: (5, 0.7999816888943144)}


def _mark(cell, color, themed):
    if color is None:
        fill = cell.fill
        fg = getattr(fill, "fgColor", None)
        if fg is not None and fill.patternType == "solid" and (
            (fg.type == "rgb" and fg.rgb[-6:].upper() in THEME_FILLS)
            or (fg.type == "theme" and any(fg.theme == t and abs(fg.tint - tint) < .0001
                                           for t, tint in THEME_FILLS.values()))
        ):
            cell.fill = PatternFill()
        return
    if themed:
        theme, tint = THEME_FILLS[color]
        color = Color(theme=theme, tint=tint)
    cell.fill = PatternFill(fill_type="solid", fgColor=color)


def _write_rows(sheet, records, scores, themed):
    for r in records:
        score = scores[r["id"]]
        row = r["row"]
        sheet.cell(row, 5).value = score
        green = STRONG_GREEN if abs(score) > 1 else LIGHT_GREEN
        _mark(sheet.cell(row, 3), PEACH if score == 0 else green if score < 0 else None, themed)
        _mark(sheet.cell(row, 4), PEACH if score == 0 else green if score > 0 else None, themed)


def make_output_xlsx(workbook_bytes: bytes, records: list[dict[str, Any]],
                     scores: dict[str, int | None], points: int = 5,
                     comments: dict[str, str] | None = None) -> bytes:
    """Export a complete, verified review. Incomplete work belongs in a checkpoint."""
    book, sheet = _open(workbook_bytes)
    # A pre-scored workbook is a template. Its old scores never supply judgments.
    current, _ = _inspect(sheet, 9)
    if current != records or set(scores) != {r["id"] for r in current}:
        raise ValueError("Workbook and review rows do not match. No results were written.")
    allowed = score_values(points)
    if any(type(v) is not int or v not in allowed for v in scores.values()):
        raise ValueError("Every segment needs a recorded judgment within the active scale.")
    _require_free_column(sheet)
    if comments is None:
        comments = dict.fromkeys(scores, "")
    if set(comments) != set(scores) or not all(valid_comment(v) for v in comments.values()):
        raise ValueError("Check the segment IDs and comments.")
    _write_rows(sheet, current, scores, _sample_palette(book))
    sheet["F1"] = "Comment"
    sheet["F1"].font = Font(bold=True)
    sheet.column_dimensions["F"].width = 42
    sheet.column_dimensions["F"].hidden = False
    for item in current:
        cell = sheet.cell(item["row"], 6)
        text = comments[item["id"]]
        if text:
            cell.value = text
            cell.data_type = "s"  # Even =... and Excel error tokens are literal text.
            cell.number_format = "@"
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    buf = BytesIO()
    book.save(buf)
    data = buf.getvalue()
    if not LXML:
        # The standard writer expands LF to the platform newline. Undo that
        # expansion first, then protect literal CR from XML newline folding.
        # Leave unrelated parts and worksheets without literal CR untouched.
        with ZipFile(BytesIO(data)) as src:
            repairs = {}
            for part in src.infolist():
                if part.filename.startswith("xl/worksheets/") and part.filename.endswith(".xml"):
                    xml = src.read(part).replace(os.linesep.encode(), b"\n")
                    if b"\r" in xml:
                        repairs[part.filename] = xml.replace(b"\r", b"&#13;")
            if repairs:
                fixed = BytesIO()
                with ZipFile(fixed, "w") as dst:
                    for part in src.infolist():
                        dst.writestr(part, repairs.get(part.filename) or src.read(part))
                data = fixed.getvalue()
    _, result = _open(data)
    exported, _ = _inspect(result, points)
    for item in current:
        cell = result.cell(item["row"], 6)
        if cell.value != (comments[item["id"]] or None) or cell.data_type == "f":
            raise ValueError("A comment changed during export.")
    if exported != [dict(r, input_score=scores[r["id"]]) for r in current]:
        raise ValueError("A worksheet value changed during export. Please check the input workbook.")
    return data
