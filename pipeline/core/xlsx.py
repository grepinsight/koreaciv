"""Reading .xlsx workbooks with the standard library: a workbook is a zip of XML sheets.

Only cell values are read (shared strings, inline strings, numbers as their text); styles, dates and
formulas are ignored. Enough for the statistics workbooks publishers post as attachments.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
_COLUMN = re.compile(r"[A-Z]+")


def _column_index(ref: str) -> int:
    n = 0
    for ch in _COLUMN.match(ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _sheet_files(z: zipfile.ZipFile) -> list[tuple[str, str]]:
    """(sheet name, path inside the zip) in workbook order, through the workbook's relationship table."""
    targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(_PKG_REL)}
    out = []
    for s in ET.fromstring(z.read("xl/workbook.xml")).find(f"{_NS}sheets"):
        target = targets[s.get(_REL)].lstrip("/")
        out.append((s.get("name"), target if target.startswith("xl/") else f"xl/{target}"))
    return out


def sheet_names(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        return [name for name, _ in _sheet_files(z)]


def rows(path: Path, sheet: int | str = 0) -> list[list[str]]:
    """The rows of one sheet (by position or by name) as lists of strings; an empty cell is ''."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(f"{_NS}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_NS}t")))
        files = _sheet_files(z)
        if isinstance(sheet, str):
            hits = [f for name, f in files if name == sheet]
            if not hits:
                raise ValueError(f"{Path(path).name} has no sheet {sheet!r} (has {[n for n, _ in files]})")
            file = hits[0]
        else:
            file = files[sheet][1]
        out = []
        for r in ET.fromstring(z.read(file)).iter(f"{_NS}row"):
            row: list[str] = []
            for c in r.findall(f"{_NS}c"):
                i = _column_index(c.get("r")) if c.get("r") else len(row)
                row.extend("" for _ in range(i + 1 - len(row)))
                v, kind = c.find(f"{_NS}v"), c.get("t")
                if kind == "s" and v is not None:
                    row[i] = shared[int(v.text)]
                elif kind == "inlineStr":
                    row[i] = "".join(t.text or "" for t in c.iter(f"{_NS}t"))
                elif v is not None:
                    row[i] = v.text or ""
            out.append(row)
        return out
