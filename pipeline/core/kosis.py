"""KOSIS tables without an API key, through the endpoints the public table page itself uses.

One table download is three requests on one session cookie:

1. GET  statHtmlContent.do   sets JSESSIONID; the page embeds the table's metadata (`g_jsonStatInfo`:
                             periods, items, classification members) and the `ParamInfo` form.
2. POST downGrid.do          the form plus the wanted periods, items and members; answers {"file": name}.
                             `isFirst=Y` is required (with N the server answers HTTP 500).
3. POST downNormal.do        the same form plus that file name; answers the CSV (CP949).

The endpoints are unofficial, so requests are paced (PAUSE seconds apart, one at a time) and every
table is cached through core.fetch, which records the table's page URL in the manifest.

By default the CSV carries names only, no codes. `parse_csv` turns it into a `Grid`; `match_names` joins
names to codes one 시도 at a time and reports every name it could not place.

Two options remove that name join, for any table (the sources written before them still join by name):

* `TableRequest(codes=True)` sends the page's own `dataOpt=cdko`: every label cell then reads
  "<member id> <name>" ("11110 종로구"), and `split_code` takes it apart.
* `download_tree` asks treeInfo.do, the request the page makes to draw its classification tree, for
  every member of every classification at every level (`Member`). A table page embeds only the top
  level, so this is how a source learns the ids of the lower members instead of guessing them.

`download_note` keeps the table's footnote (cmmtInfo.do), which is where an agency writes its definitions.
"""

from __future__ import annotations

import csv
import http.cookiejar
import io
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from . import fetch

BASE = "https://kosis.kr/statHtml/"
PAUSE = 1.5  # seconds between requests to kosis.kr
TIMEOUT = 120
ENCODING = "cp949"
ANY_CLASS = "*"
NOTHING = "-"
CODES_AND_NAMES = "cdko"  # the page's dataOpt value for "코드 + 한글명" label cells
TABLE_NOTE = "1210610"    # cmmtInfo.do's cmmtSe value for the footnote of the table as a whole
_STAT_INFO = re.compile(r"var g_jsonStatInfo\s*=\s*'(.*?)';\s*\n", re.S)
_TREE_SOURCE = re.compile(r"var source = (\[.*?\]);\s*\n")
_last_request = 0.0


# 행정안전부 시도 code → the Statistics Korea (KOSTAT) 시도 code that KOSIS member ids are built on.
KOSTAT_SIDO = {
    "11": "11", "26": "21", "27": "22", "28": "23", "29": "24", "30": "25", "31": "26", "36": "29", "41": "31",
    "51": "32", "43": "33", "44": "34", "52": "35", "46": "36", "47": "37", "48": "38", "50": "39",
}


def unit_code_candidates(fips: str) -> tuple[str, ...]:
    """Every KOSTAT code a 시군구 unit of one 시도 could have: the 시도's two digits, then 010 to 990 in tens.

    A table page lists only the top level of its region classification, and lower members must be asked
    for by id. Offering every possible code needs no code list from another source (a fetch must not
    depend on an interim), and the server ignores the ids it does not know. Codes ending in a non-zero
    digit are 일반구 (31011 수원시 장안구), which are not units, so they are not offered."""
    return tuple(f"{KOSTAT_SIDO[fips]}{n:02d}0" for n in range(1, 100))


def page_url(org: str, tbl: str) -> str:
    """The table's public page: what a reader opens, and what the manifest cites."""
    return f"{BASE}statHtml.do?orgId={org}&tblId={tbl}"


@dataclass(frozen=True)
class TableRequest:
    """What to take from one KOSIS table.

    periods  period labels as KOSIS writes them ("2023", "202512"); empty = the newest one.
    items    item ids to keep; empty = all items.
    keep     classification id → member ids to keep, of the members the page lists by default.
    add      classification id → extra member ids to ask for. The page lists only the top level of a
             hierarchical classification; lower members must be named, and unknown ids are ignored.
             The key ANY_CLASS offers the ids to every classification (for tables whose class ids differ).
    ptype    period letter (Y year, Q quarter, M month) for a table published at several; empty = the
             table's first.
    codes    True puts each member's id in front of its name in the label cells (see `split_code`).
    """

    org: str
    tbl: str
    periods: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    keep: dict[str, tuple[str, ...]] = field(default_factory=dict)
    add: dict[str, tuple[str, ...]] = field(default_factory=dict)
    ptype: str = ""
    codes: bool = False

    @property
    def url(self) -> str:
        return page_url(self.org, self.tbl)


class _FormFields(HTMLParser):
    """Name/value pairs a browser would submit for one <form>."""

    def __init__(self):
        super().__init__()
        self.fields: list[tuple[str, str]] = []
        self._select: str | None = None
        self._chosen: list[str] = []
        self._first: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        name = a.get("name")
        if tag == "input" and name and "disabled" not in a:
            kind = (a.get("type") or "text").lower()
            if kind in ("checkbox", "radio"):
                if "checked" in a:
                    self.fields.append((name, a.get("value", "on")))
            elif kind not in ("button", "submit", "image", "file"):
                self.fields.append((name, a.get("value") or ""))
        elif tag == "select":
            self._select, self._chosen, self._first = name, [], None
        elif tag == "option" and self._select is not None:
            value = a.get("value", "")
            self._first = value if self._first is None else self._first
            if "selected" in a:
                self._chosen.append(value)
        elif tag == "textarea" and name:
            self.fields.append((name, ""))

    def handle_endtag(self, tag):
        if tag == "select" and self._select:
            for v in self._chosen or ([self._first] if self._first is not None else []):
                self.fields.append((self._select, v))
            self._select = None


def form_fields(html: str, form_id: str = "ParamInfo") -> dict[str, str]:
    start = html.find(f'<form id="{form_id}"')
    if start < 0:
        raise ValueError(f"KOSIS page has no <form id={form_id!r}> (page layout changed?)")
    parser = _FormFields()
    parser.feed(html[start : html.find("</form>", start)])
    return dict(parser.fields)


def stat_info(html: str) -> dict:
    """The table metadata embedded in the page: name, unit, periods, items, classification members."""
    m = _STAT_INFO.search(html)
    if not m:
        raise ValueError("KOSIS page has no g_jsonStatInfo (table missing, or the page layout changed)")
    return json.loads(m.group(1).replace("\\'", "'"))


def period_type(info: dict) -> str:
    return (info.get("periodStr") or "Y").split(",")[0][:1]


def periods_of(info: dict, ptype: str = "") -> list[str]:
    return sorted(str(p) for p in info["periodInfo"].get("list" + (ptype or period_type(info)), []))


def grid_form(html: str, req: TableRequest) -> tuple[dict[str, str], dict]:
    """(form to POST to downGrid.do, the page's table metadata)."""
    info = stat_info(html)
    ptype = req.ptype or period_type(info)
    have = periods_of(info, ptype)
    periods = list(req.periods) or have[-1:]
    missing = [p for p in periods if p not in have]
    if missing:
        raise ValueError(f"KOSIS {req.org}/{req.tbl} has no period {missing} (has {have[-5:]})")
    items = [x["itmId"] for x in info["itemInfo"]["itmList"] if not req.items or x["itmId"] in req.items]
    if req.items and len(items) != len(req.items):
        have = [x["itmId"] for x in info["itemInfo"]["itmList"]]
        raise ValueError(f"KOSIS {req.org}/{req.tbl}: items {sorted(set(req.items) - set(have))} not in {have}")
    classes = info["classInfoList"]
    fields = [{"targetId": "PRD", "targetValue": "", "prdValue": ptype + "," + "".join(p + "," for p in periods) + "@"}]
    fields += [{"targetId": "ITM_ID", "targetValue": i, "prdValue": ""} for i in items]
    for n, c in enumerate(classes, 1):
        keep = req.keep.get(c["classId"])
        members = [x["itmId"] for x in c["itmList"] if keep is None or x["itmId"] in keep]
        members += [m for m in (*req.add.get(c["classId"], ()), *req.add.get(ANY_CLASS, ())) if m not in members]
        fields += [{"targetId": f"OV_L{n}_ID", "targetValue": m, "prdValue": ""} for m in members]
    form = form_fields(html)
    form.update(
        fieldList=json.dumps(fields, ensure_ascii=False),
        colAxis="TIME,ITEM",
        rowAxis=",".join(c["classId"] for c in classes),
        isFirst="Y", view="csv", viewKind="2", viewSubKind="2_3",
        downGridFileType="csv", downGridCsvType="ANSI", downGridCellMerge="N", downGridMeta="N",
        orderStr=",".join([f"OV_L{n}_ID" for n in range(1, len(classes) + 1)] + ["TIME", "CHAR_ITM_ID"]),
        classAllArr=json.dumps([{"objVarId": c["classId"], "ovlSn": str(n)} for n, c in enumerate(classes, 1)]),
        reqCellCnt=str(len(fields)), endNum="20000",
        itemMultiply=str(len(items) * len(periods)), dimCo=str(info.get("dimCo", "")),
        periodStr=ptype, smblYn="", file="",
    )
    if req.codes:
        form["dataOpt"] = CODES_AND_NAMES
    return form, info


@dataclass(frozen=True)
class Member:
    """One member of one classification of a table, as treeInfo.do lists it."""

    class_id: str
    level: int
    id: str
    parent: str  # id of the member one level up; "" at the top
    name: str


def tree_form(html: str) -> dict[str, str]:
    """The form to POST to treeInfo.do: the page's form as it stands after its first grid query, asking for
    the newest period, every item and the default members. `isFirst=N` is required here (downGrid.do needs Y)."""
    info = stat_info(html)
    ptype = period_type(info)
    last = periods_of(info)[-1]
    items = [x["itmId"] for x in info["itemInfo"]["itmList"]]
    classes = [c["classId"] for c in info["classInfoList"]]
    fields = [{"targetId": "PRD", "targetValue": "", "prdValue": f"{ptype},{last},@"}]
    fields += [{"targetId": "ITM_ID", "targetValue": i, "prdValue": ""} for i in items]
    defaults = []
    for n, c in enumerate(info["classInfoList"], 1):
        by_level: dict[int, list[str]] = {}
        for entry in c["defaultItmList"]:  # "order^level#id"
            level, member = entry.split("^", 1)[1].split("#", 1)
            by_level.setdefault(int(level), []).append(member)
        for level in sorted(by_level):
            defaults.append({"objVarId": c["classId"], "data": by_level[level], "classType": level,
                             "classLvlCnt": len(by_level[level])})
            fields += [{"targetId": f"OV_L{n}_ID", "targetValue": m, "prdValue": ""} for m in by_level[level]]
    form = form_fields(html)
    form.update(
        defaultItmArr=json.dumps([{"data": items}]), defaultClassArr=json.dumps(defaults),
        defaulPeriodArr=json.dumps({ptype: [int(last)]}),  # "defaul": the page's own spelling
        fieldList=json.dumps(fields, ensure_ascii=False), colAxis="TIME", rowAxis=",".join(classes),
        isFirst="N", viewKind="1", view="table", periodStr=ptype, funcPrdSe=ptype, selectAllFlag="N",
        classAllArr=json.dumps([{"objVarId": c, "ovlSn": str(n)} for n, c in enumerate(classes, 1)]),
        classSet=json.dumps([{"objVarId": c, "ovlSn": str(n), "visible": "true"} for n, c in enumerate(classes, 1)]),
        orderStr=",".join([f"OV_L{n}_ID" for n in range(1, len(classes) + 1)] + ["TIME"]),
        startNum="1", endNum="5000",
    )
    return form


def parse_tree(html: str, classes: set[str]) -> list[Member]:
    """Every member of the classifications `classes` in a treeInfo.do answer. The answer holds one
    `var source = [...]` tree per classification, and also the item tree and the period list, which are
    left out."""
    out: list[Member] = []

    def walk(nodes: list, parent: str) -> None:
        for n in nodes:
            if n.get("objVarId") in classes:
                out.append(Member(n["objVarId"], int(n.get("lvl") or 0), str(n["itmId"]), parent, n.get("title") or ""))
            walk(n.get("children") or [], str(n.get("itmId") or ""))

    for m in _TREE_SOURCE.finditer(html):
        walk(json.loads(m.group(1)), "")
    if not out:
        raise ValueError("KOSIS treeInfo.do answer lists no classification member (the page's request changed?)")
    return out


class Session:
    """One cookie jar and one request at a time, PAUSE seconds apart."""

    def __init__(self):
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def _open(self, url: str, referer: str, form: dict | None = None, xhr: bool = False) -> bytes:
        global _last_request
        wait = _last_request + PAUSE - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        headers = {"User-Agent": fetch.USER_AGENT, "Referer": referer}
        if xhr:
            headers["X-Requested-With"] = "XMLHttpRequest"
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        try:
            with self._opener.open(urllib.request.Request(url, data=data, headers=headers), timeout=TIMEOUT) as r:
                return r.read()
        finally:
            _last_request = time.monotonic()

    def page(self, org: str, tbl: str) -> str:
        url = f"{BASE}statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
        return self._open(url, url).decode("utf-8", "ignore")

    def table(self, req: TableRequest) -> tuple[bytes, dict]:
        """(the CSV bytes, the table metadata)."""
        referer = f"{BASE}statHtmlContent.do?orgId={req.org}&tblId={req.tbl}&conn_path=I2"
        form, info = grid_form(self.page(req.org, req.tbl), req)
        answer = json.loads(self._open(BASE + "downGrid.do", referer, form, xhr=True))
        if not answer.get("file"):
            raise fetch.UnexpectedContentError(f"KOSIS {req.org}/{req.tbl}: downGrid.do named no file ({answer})")
        body = self._open(BASE + "downNormal.do", referer, {**form, "file": answer["file"]})
        if body.lstrip()[:1] == b"<":
            raise fetch.UnexpectedContentError(f"KOSIS {req.org}/{req.tbl}: got an HTML page, not a CSV")
        return body, info

    def note(self, org: str, tbl: str) -> str:
        """The table's own footnote (통계표 주석), where the agency states its definitions; "" when it has none."""
        referer = f"{BASE}statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
        self.page(org, tbl)
        form = {"orgId": org, "tblId": tbl, "cmmtSe": TABLE_NOTE, "objVarId": "", "itmId": "", "itmRcgnSn": "",
                "dataOpt": "ko", "language": "ko", "pub": "", "dbUser": "NSI.", "st": "", "inheritYn": "N",
                "originOrgId": "", "originTblId": ""}
        answer = json.loads(self._open(BASE + "cmmtInfo.do", referer, form, xhr=True))
        return unescape(re.sub(r"<[^>]+>", "", answer.get("result") or "")).strip()

    def tree(self, org: str, tbl: str) -> list[Member]:
        referer = f"{BASE}statHtmlContent.do?orgId={org}&tblId={tbl}&conn_path=I2"
        html = self.page(org, tbl)
        answer = self._open(BASE + "treeInfo.do", referer, tree_form(html), xhr=True)
        return parse_tree(answer.decode("utf-8", "ignore"), {c["classId"] for c in stat_info(html)["classInfoList"]})


def describe(info: dict) -> dict:
    """The part of the table metadata worth keeping beside the CSV: it names what the columns are."""
    return {
        "name": info.get("tblNm"), "unit": info.get("unitNm"), "periods": info.get("containPeriod"),
        "updated": info.get("renewalDate"),
        "items": {x["itmId"]: x["scrKor"] for x in info["itemInfo"]["itmList"]},
        "classes": [
            {"id": c["classId"], "name": c["classNm"], "members": {x["itmId"]: x["scrKor"] for x in c["itmList"]}}
            for c in info["classInfoList"]
        ],
    }


def download(source_id: str, req: TableRequest, rel_path: str, *, force: bool = False) -> Path:
    """Fetch one table to data/raw/<source_id>/<rel_path> (cached). Its metadata lands beside it as
    <rel_path>.meta.json, and the manifest entry cites the table's page and carries its id and name."""
    extra: dict = {"kosis_table": f"{req.org}/{req.tbl}", "periods": list(req.periods)}

    def produce() -> bytes:
        body, info = Session().table(req)
        meta = describe(info)
        extra["table_name"] = meta["name"]
        dest = fetch.RAW / source_id / (rel_path + ".meta.json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        fetch.atomic_write_text(dest, json.dumps(meta, ensure_ascii=False, indent=1))
        return body

    return fetch.download_bytes(source_id, req.url, rel_path, produce, force=force, extra=extra)


def load_meta(path: Path) -> dict:
    return json.loads(Path(str(path) + ".meta.json").read_text())


def download_tree(source_id: str, org: str, tbl: str, rel_path: str, *, force: bool = False) -> Path:
    """Fetch every classification member of one table to data/raw/<source_id>/<rel_path> (cached), as a JSON
    list of [class id, level, member id, parent id, name]. A source reads it with `load_tree` to name the
    members its TableRequest adds."""
    def produce() -> bytes:
        rows = [[m.class_id, m.level, m.id, m.parent, m.name] for m in Session().tree(org, tbl)]
        return json.dumps(rows, ensure_ascii=False, indent=0).encode()

    extra = {"kosis_table": f"{org}/{tbl}", "what": "classification members (treeInfo.do)"}
    return fetch.download_bytes(source_id, page_url(org, tbl), rel_path, produce, force=force, extra=extra)


def download_note(source_id: str, org: str, tbl: str, rel_path: str, *, force: bool = False) -> Path:
    """Fetch the table's footnote to data/raw/<source_id>/<rel_path> (cached, UTF-8 text)."""
    extra = {"kosis_table": f"{org}/{tbl}", "what": "table footnote (cmmtInfo.do)"}
    return fetch.download_bytes(source_id, page_url(org, tbl), rel_path, lambda: Session().note(org, tbl).encode(),
                                force=force, extra=extra)


def load_tree(path: Path) -> list[Member]:
    return [Member(*row) for row in json.loads(Path(path).read_text())]


def split_code(label: str) -> tuple[str, str]:
    """A label cell of a `codes=True` download → (member id, name): "11110 종로구" → ("11110", "종로구")."""
    code, _, name = label.strip().partition(" ")
    return code, name.strip()


# ---------------------------------------------------------------- reading the CSV


@dataclass(frozen=True)
class Grid:
    """A KOSIS CSV: `classes` are the header names of the label columns, `columns` the (period, item)
    of each value column, `rows` the (labels, values) of each line. A value is None where the cell
    holds no number ("X", "...", blank); "-" is zero."""

    classes: tuple[str, ...]
    columns: tuple[tuple[str, str], ...]
    rows: tuple[tuple[tuple[str, ...], tuple[float | None, ...]], ...]

    def column(self, period: str | None = None, item: str | None = None) -> int:
        """Index of the one value column matching `period` and an item label containing `item`."""
        hits = [
            k for k, (p, i) in enumerate(self.columns)
            if (period is None or p == period) and (item is None or item in i)
        ]
        if len(hits) != 1:
            raise ValueError(f"KOSIS grid: {len(hits)} columns match period={period!r} item={item!r} in {self.columns}")
        return hits[0]


def _number(cell: str) -> float | None:
    """KOSIS marks a cell with nothing to count as "-" (해당 숫자 없음): that is a real zero. A withheld cell
    ("X"), an unknown one ("...") and a blank are not numbers."""
    cell = cell.strip().replace(",", "")
    if cell == NOTHING:
        return 0.0
    try:
        return float(cell)
    except ValueError:
        return None


def parse_csv(raw: bytes) -> Grid:
    """Two header rows (period, then item), label columns first. The label columns are the leading
    cells that read the same in both header rows."""
    lines = list(csv.reader(io.StringIO(raw.decode(ENCODING))))
    lines = [ln for ln in lines if ln]
    if len(lines) < 3:
        raise ValueError(f"KOSIS CSV has {len(lines)} lines: no data")
    top, second = lines[0], lines[1]
    n = 0
    while n < len(top) and n < len(second) and top[n] == second[n] and _number(top[n]) is None:
        n += 1
    if n == 0 or n == len(top):
        raise ValueError(f"KOSIS CSV: cannot tell label columns from value columns in {top} / {second}")
    columns = tuple((p.strip(), i.strip()) for p, i in zip(top[n:], second[n:]))
    rows = tuple((tuple(c.strip() for c in ln[:n]), tuple(_number(c) for c in ln[n:])) for ln in lines[2:])
    return Grid(tuple(c.strip() for c in top[:n]), columns, rows)


# ---------------------------------------------------------------- joining names to codes


@dataclass
class Match:
    """Result of one name join: `codes` maps each matched name to its code; the rest is reported."""

    what: str
    codes: dict[str, str] = field(default_factory=dict)
    unmatched: list[str] = field(default_factory=list)  # names in the table that are no known unit
    missing: list[str] = field(default_factory=list)    # known units the table does not have

    def report(self) -> str:
        total = len(self.codes) + len(self.missing)
        line = f"{self.what}: {len(self.codes)} of {total} units matched"
        if self.unmatched:
            line += f"; rows not matched: {', '.join(self.unmatched)}"
        if self.missing:
            line += f"; units without a row: {', '.join(self.missing)}"
        return line


def squash(name: str) -> str:
    return re.sub(r"\s+", "", name)


def match_names(what: str, names: list[str], units: dict[str, str], ignore: tuple[str, ...] = ()) -> Match:
    """Join the table's unit names to codes inside ONE 시도. `units` is name → code for that 시도 only:
    names such as 중구 repeat across 시도, so a join over the whole country would be ambiguous.
    `ignore` are row names that are not units (the 시도 total, 소계)."""
    by_name = {squash(n): code for n, code in units.items()}
    out = Match(what)
    for name in dict.fromkeys(names):
        key = squash(name)
        if key in by_name:
            out.codes[name] = by_name[key]
        elif name not in ignore and key not in {squash(i) for i in ignore}:
            out.unmatched.append(name)
    found = set(out.codes.values())
    out.missing = [n for n, code in units.items() if code not in found]
    return out


def split_by_parent(rows: list, name_of, parents: set[str]) -> dict[str, list]:
    """Group the rows of a table that lists each 시도 followed by its 시군구 in one name column.

    The CSV has no codes and 중구, 동구, 서구 repeat across 시도, so a row can only be placed by the 시도 row
    above it. Returns {시도 name: rows below it}; the 시도 rows themselves, and rows above the first one
    (전국), are under "".
    """
    out: dict[str, list] = {"": []}
    current = ""
    for row in rows:
        name = name_of(row)
        if name in parents:
            current = name
            out.setdefault(current, [])
            out[""].append(row)
        else:
            out[current].append(row)
    return out
