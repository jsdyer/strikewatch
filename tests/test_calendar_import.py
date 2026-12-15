"""Run from project root with python3 -m unittest discover -s tests."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import calendar_import as cal


def row(file, employer, *, union="Teamsters Canada", unit="Drivers", expires="", marker=""):
    cells = [f"<strong>{file}</strong>{marker}", employer, "Halifax, Nova Scotia",
             union, f"1,200 employees<ul><li>{unit}</li></ul>"]
    if " - " in expires:
        cells.extend(["March 21, 2026", expires.replace(" - ", " -<br>")])
    else:
        cells.append("Federal jurisdiction")
        if expires:
            cells.append(expires)
    return "<tr>" + "".join("<td>" + v + "</td>" for v in cells) + "</tr>"


def page(source, *rows, edition="October 31, 2026"):
    headers = list(cal.EXPECTED[source])
    start = f"<html><p>Publication date: <strong>{edition}</strong></p><table>"
    cols = "<tr>" + "".join(f"<th>{x}</th>" for x in headers) + "</tr>"
    return start + cols + "<tr><th>December</th></tr>" + "".join(rows) + "</table></html>"


def sample():
    return {
        "first": page("first", row("15389-01", "Porter Aviation", union="ALPA", unit="Pilots"),
                      row("15400-01", "Porter Aviation", union="CUPE", unit="Pursers and flight attendants"),
                      row("15449-01", "Air Transat", marker="<br>Settlement has been ratified.")),
        "expiry": page("expiry", row("10344-07", "Purolator", expires="December 31, 2026"),
                       row("00001-05", "Vidéotron", expires="December 15, 2026"),
                       row("00002-09", "Overland Freight", expires="December 19, 2026"),
                       row("00003-02", "General Hospital", expires="December 13, 2026")),
        "settled": page("settled", row("15449-01", "Air Transat", expires="June 9, 2026 - June 8, 2029")),
    }


class CalendarTests(unittest.TestCase):
    def test_edition_and_untimed_first_contracts(self):
        table = cal.build(sample(), "2026-12-15")
        self.assertEqual(table["asOf"], "2026-10-31")
        self.assertEqual(table["sources"], cal.SOURCES)
        rows = table["records"]
        self.assertEqual([r["file"] for r in rows], ["00001-05", "10344-07", "15449-01", "15389-01", "15400-01"])
        self.assertEqual(rows[0]["category"], "Phone and internet")
        self.assertEqual(rows[2]["expires"], "2029-06-08")
        self.assertEqual(rows[2]["source"], "settled")
        self.assertEqual([r["union"] for r in rows[-2:]], ["ALPA", "CUPE"])
        self.assertEqual([r["expires"] for r in rows[-2:]], [None, None])
        self.assertEqual(rows[-1]["employees"], 1200)
        self.assertNotIn("strike", str(rows).lower())

    def test_multiple_occupations_and_french_names(self):
        doc = page("expiry", row("00003-04", "Société de transport de Montréal",
                       expires="June 30, 2028", unit="Agents</li><li>Mechanics"))
        record = cal.parse("expiry", doc)[1][0]
        self.assertEqual(record["unit"], "Agents · Mechanics")
        self.assertEqual(record["category"], "Local transit")

    def test_exclusions(self):
        for name, union in (("Mining Co", "USW"), ("City of Calgary", "Police Association"),
                            ("City of Toronto", "Local Fire Fighters")):
            self.assertIsNone(cal.category(name, "Staff", union))
        first = page("first", row("15899-01", "Example Airport", marker="<br>Settlement has been ratified."))
        self.assertEqual(cal.parse("first", first)[1], [])

    def test_original_file_family_superseded(self):
        pages = sample()
        pages["settled"] = page("settled", row("10344-08", "Purolator", expires="January 1, 2027 - December 31, 2031"))
        rows = cal.build(pages, "2026-12-15")["records"]
        matches = [r["expires"] for r in rows if r["employer"] == "Purolator"]
        self.assertEqual(matches, ["2031-12-31"])

    def test_rollover(self):
        prior = cal.build(sample(), "2026-12-15")
        pages = sample()
        pages["settled"] = page("settled", row("20299-01", "Canada Post", expires="January 1, 2027 - December 31, 2031"))
        # A same-year change supersedes the previous edition.
        current = cal.build(pages, "2026-12-18", prior)
        self.assertNotIn("15449-01", str(current))
        pages = {k: v.replace("October 31, 2026", "January 31, 2027") for k, v in pages.items()}
        future = cal.build(pages, "2027-02-14", prior)
        rows = {r["file"]: r for r in future["records"]}
        self.assertEqual(rows["15449-01"]["edition"], "2026-10-31")
        self.assertNotIn("10344-07", rows)
        after = cal.build(pages, "2029-06-09", future)
        self.assertNotIn("15449-01", str(after))

    def test_schema_date_and_edition_errors(self):
        pages = sample()
        for old, new in [("</html>", ""), ("October 31", "October 30"), ("December 15", "February 31"),
                         ("expiry date", "something else"), ("10344-07", "00001-05"), ("<tr>", "")]:
            changed = dict(pages, expiry=pages["expiry"].replace(old, new))
            with self.subTest(old=old), self.assertRaises(ValueError):
                cal.build(changed, "2026-12-15")
        with self.assertRaises(ValueError):
            cal.build(pages, "2026-10-01")
        with self.assertRaises(ValueError):
            cal.build(pages, "2026-12-15", {"asOf": "2026-11-01"})

    def test_failed_input_preserves_prior_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "calendar.json"
            cal.save(dest, cal.build(sample(), "2026-12-15"))
            original = dest.read_bytes()
            with patch("sys.argv", ["calendar", "--output", str(dest)]), \
                 patch.object(cal, "fetch", return_value="<html>unavailable</html>"), \
                 self.assertRaises(ValueError):
                cal.main()
            self.assertEqual(dest.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
