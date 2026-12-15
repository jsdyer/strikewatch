#!/usr/bin/env python3
"""Collect public Canadian contract milestones, never strike dates. Python 3.10+."""
import argparse
import concurrent.futures
from datetime import date, datetime
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BASE = "https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/"
SOURCES = {
    "expiry": BASE + "negotiations/expiries-sje.html",
    "first": BASE + "negotiations/first-major-fjs.html",
    "settled": BASE + "settlements.html",
}
# Employers or bargaining units with a direct connection to public-facing services.
# Trade classifications and customer impact are different. This is a selection,
# not a designation of essential services, a determination of rights, or an alert.
RULES = (
    ("Air travel", r"air canada|westjet|porter aviation|air transat|airlines?|airways?|airports?|propair|keewatin air|nav canada|canadian north|swissport|aviation|garda(world)? security screening|jazz aviation|samsic assistance|perimeter aviation|air inuit|air creebec"),
    ("Local transit", r"societe de transport|metrolinx|go transit|street railway|transit|translink|reseau de transport|oc transpo|coast mountain bus|skytrain|exo"),
    ("Rail", r"canadian national railway|via rail|canadian pacific|cpkc|railways?|ontario northland|alstom transport"),
    ("Ferries and ports", r"ferries|ferry|marine atlantic|marine transportation|seaway|port authority|maritime employers|administration portuaire|bc ferry|maritime terminal"),
    ("Mail and parcels", r"purolator|canada post|postes canada|ups canada|united parcel service|fedex|courier|tforce logistics|canpar|dhl express"),
    ("Utilities", r"hydro|energie nb|nb power|nova scotia power|fortisalberta|fortisbc|saskpower|manitoba hydro|epcor|enmax|utilities|power generation|electricity|toronto water|municipal water|water services|water commission|alectra|london hydro"),
    ("Phone and internet", r"videotron|bell canada|bell technical solutions|telus|rogers communications|cogeco|sasktel|eastlink|mts inc|northwestel"),
    ("Health and care", r"hospital|hospitals|health|healthcare|sante|carewest|capitalcare|ambulance|paramedic|community living|community services|children.s aid|hopital|seniors care|long.term care|home care|nursing home|residential care|blood services|hema.quebec|chsld"),
    ("Education", r"universit(y|e|ies)|ecoles?|college|schools?|scolaires?|education|institute of technology|cegep|child care|garderie|daycare|educational"),
    ("Local services", r"city of|municipality of|district of|ville de|municipalite|town of|hamlet of|regional district|public library|public works|waste collection|municipal services|board of parks"),
    ("Public services", r"government of|gouvernement du|revenue agency|service canada|passport canada|parks canada|canada border services agency|treasury board|public service commission|canadian food inspection agency|serviceontario|societe de l.assurance automobile|municipal property assessment"),
    ("Groceries", r"metro ontario|metro.richelieu|safeway|sobeys|westfair foods|superstore|loblaw(s)?|save.on.foods|calgary co.operative association|food basics|no frills|super c|provigo"),
)
PATTERNS = [(key, re.compile(r"\b(?:" + pattern + r")\b")) for key, pattern in RULES]
MONTHS = "January February March April May June July August September October November December".split()
DATE = r"([A-Za-z]+) (\d{1,2}), (\d{4})"
HEAD = ("file number", "employer", "city and province", "union and affiliation",
        "number of employees and bargaining unit")
EXPECTED = {"expiry": HEAD + ("jurisdiction", "expiry date"),
            "first": HEAD + ("jurisdiction",),
            "settled": (*HEAD[:2], "location", *HEAD[3:], "settlement date", "term of contract")}


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def category(employer, unit, union):
    name, jobs, bargaining = map(fold, (employer, unit, union))
    if re.search(r"\b(police|fire fighters?|firefighters?|dockyard)\b", " ".join((name, jobs, bargaining))):
        return None
    if "bus drivers, subway operators" in jobs or "amalgamated transit union" in bargaining:
        return "Local transit"
    if re.search(r"\b(air pilots|flight attendants|airline ticket|air transport ramp)\b", jobs):
        return "Air travel"
    return next((label for label, pattern in PATTERNS if pattern.search(name)), None)


def iso(text):
    match = re.fullmatch(DATE, text)
    if not match:
        raise ValueError("Unexpected ESDC date " + repr(text))
    month, day, year = match.groups()
    return date(int(year), MONTHS.index(month) + 1, int(day)).isoformat()


def compact(text):
    return " ".join(text.split())


class Tables(HTMLParser):
    """Read scalar cells and lists. Reject truncated documents and shifted columns."""
    def __init__(self, source):
        super().__init__()
        self.expected = EXPECTED[source]
        self.rows, self.text = [], []
        self.in_table = self.header = False
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.in_table:
                raise ValueError("Unexpected nested table")
            self.in_table, self.header = True, False
        elif tag == "tr" and self.in_table:
            if self.row is not None:
                raise ValueError("Unfinished row")
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            if self.cell is not None:
                raise ValueError("Unfinished cell")
            self.cell = []
        elif tag in ("br", "li") and self.cell is not None:
            self.cell.append(" | " if tag == "li" else " ")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        elif not self.in_table:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(compact("".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.cell is not None:
                raise ValueError("Incomplete table row")
            if len(self.row) > 1:
                if not self.header:
                    if tuple(x.casefold() for x in self.row) != self.expected:
                        raise ValueError("ESDC columns changed")
                    self.header = True
                elif len(self.row) != len(self.expected) or not all(self.row):
                    raise ValueError("Missing data in ESDC row")
                else:
                    self.rows.append(self.row)
            elif self.row and re.match(r"\d{5}-", self.row[0]):
                raise ValueError("Truncated file row")
            self.row = None
        elif tag == "table" and self.in_table:
            if not self.header or self.row is not None:
                raise ValueError("Incomplete ESDC table")
            self.in_table = False


def parse(source, html):
    parser = Tables(source)
    parser.feed(html)
    parser.close()
    if parser.in_table or not parser.rows or "</html>" not in html.casefold():
        raise ValueError("Empty or incomplete ESDC page: " + source)
    match = re.search("Publication date: (" + DATE + ")", compact(" ".join(parser.text)))
    if not match:
        raise ValueError("Missing ESDC publication date")
    edition = iso(match[1])
    seen, records = set(), []
    for key, employer, place, union, work, *term in parser.rows:
        identifier = key.split()[0]
        if not re.fullmatch(r"\d{5}-\d{2}", identifier) or identifier in seen:
            raise ValueError("Invalid or duplicate file number: " + identifier)
        seen.add(identifier)
        if source != "settled" and re.search(r"ratified|now less than", key, re.I):
            continue
        counts = re.fullmatch(r"([\d,]+) employees? \| ?(.*)", work)
        if not counts:
            raise ValueError("Unexpected bargaining unit for " + identifier)
        employees = int(counts[1].replace(",", ""))
        unit = counts[2].replace(" | ", " · ") or "Occupation not listed"
        expires = None
        if source == "expiry":
            expires = iso(term[-1])
        elif source == "settled":
            parts = re.split(r"\s*[-–—]\s*", term[-1])
            if len(parts) != 2 or iso(parts[0]) > iso(parts[1]):
                raise ValueError("Invalid term for " + identifier)
            expires = iso(parts[1])
        group = category(employer, unit, union)
        if group:
            records.append(dict(file=identifier, employer=employer, place=place, union=union,
                                unit=unit, employees=employees, category=group, source=source,
                                edition=edition, expires=expires))
    return edition, records


def build(pages, today, previous=None):
    # Read every source before writing, including unselected occupations. Do not
    # accept a partial download as a change to the bargaining calendar.
    reports = {name: parse(name, pages[name]) for name in SOURCES}
    editions = {e for e, rows in reports.values()}
    if len(editions) != 1:
        raise ValueError("ESDC editions differ. Retain prior file until all tables catch up.")
    edition = editions.pop()
    if edition > today or (previous and previous["asOf"] > edition):
        raise ValueError("Future or regressing ESDC edition")
    # Settlements are a year-to-date register. Keep still-valid dates after its
    # January reset, but do not revive entries corrected within the current year.
    rows = {}
    for old in (previous or {}).get("records", []):
        if (old["source"] == "settled" and old["edition"][:4] < edition[:4]
                and old["expires"] >= today):
            rows[old["file"][:5]] = old
    # Prefer the current register to historical entries. Expiries describe the
    # listed year. Settlements may supply the later term for the same file family.
    for name in ("first", "expiry", "settled"):
        for row in reports[name][1]:
            family = row["file"][:5]
            if family in rows and int(rows[family]["file"][-2:]) > int(row["file"][-2:]):
                continue
            if row["expires"] and row["expires"] < today:
                rows.pop(family, None)
            else:
                rows[family] = row
    if not rows or not any(r["expires"] for r in rows.values()):
        raise ValueError("No future Canadian service terms matched")
    return {"asOf": edition, "sources": SOURCES,
            "records": sorted(rows.values(), key=lambda r: (r["expires"] or "9999", r["employer"], r["file"]))}


def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "CoolCode.ca Strike Watch calendar (+https://coolcode.ca/strikewatch/)"})
            with urlopen(req, timeout=40) as response:
                origin = urlsplit(response.geturl())
                if origin.scheme != "https" or origin.netloc != "www.canada.ca" or response.status != 200:
                    raise ValueError("Unexpected response origin or status")
                limit = 6_000_000
                content = response.read(limit + 1)
                if len(content) > limit:
                    raise ValueError("Unexpectedly large calendar")
                return content.decode("utf-8-sig")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def save(path, result):
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
    if path.exists() and path.read_text("utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(tmp.name)
    try:
        with tmp as f:
            f.write(text)
        temporary.chmod(0o644)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--output", type=Path, default=Path("data/calendar.json"))
    cmd.add_argument("--today", type=date.fromisoformat, default=datetime.now(ZoneInfo("America/Toronto")).date())
    cmd.add_argument("--from-dir", type=Path, help="Read downloaded Canada.ca HTML by URL filename")
    options = cmd.parse_args()
    path = options.output
    previous = json.loads(path.read_text("utf-8")) if path.exists() else None
    if options.from_dir:
        pages = {name: (options.from_dir / url.rsplit("/", 1)[1]).read_text("utf-8-sig")
                 for name, url in SOURCES.items()}
    else:
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            pages = dict(zip(SOURCES, pool.map(fetch, SOURCES.values())))
    result = build(pages, options.today.isoformat(), previous)
    save(path, result)
    print(f"ESDC {result['asOf']} · {len(result['records'])} service records")


if __name__ == "__main__":
    main()
