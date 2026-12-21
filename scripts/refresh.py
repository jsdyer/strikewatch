#!/usr/bin/env python3
"""Collect public signals, never rewrite the editorial status or infer cancellations."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo
import json
import re
import subprocess
import sys
import tempfile

import calendar_import

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/data"
SITE = "https://coolcode.ca/strikewatch/data/"
EASTERN = ZoneInfo("America/Toronto")
CHECKS = {
    "porter": "https://poe.alpa.org/",
    "westjet": "https://westjetpilots.com/",
    "postmasters": "https://cpaa-acmpa.ca/wp/",
    "quebec": "https://www.tat.gouv.qc.ca/services-essentiels/dossiers-en-cours-danalyse",
}
# RSS publisher and topic URLs are fixed. The reported URLs never drive fetches.
FEEDS = {
    "Global News": "https://globalnews.ca/tag/porter-airlines/feed/",
    "CityNews Toronto": "https://toronto.citynews.ca/feed/",
    "PSAC": "https://psacunion.ca/rss.xml",
    "Teamsters Canada": "https://teamsters.ca/feed/",
    "Unifor": "https://www.unifor.org/news/rss.xml",
    "Global News Canada": "https://globalnews.ca/canada/feed/",
}
MAX_NEWS_AGE = timedelta(days=10)
RECHECK_CALENDAR = timedelta(hours=24)
MAX_BYTES = 2_000_000


def iso(when):
    return when.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc(text):
    when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("Expected time zone")
    return when.astimezone(timezone.utc)


def fetch(url):
    req = Request(url, headers={
        "User-Agent": "CoolCode Strike Watch Canada (+https://coolcode.ca/strikewatch/)",
        "Cache-Control": "no-cache",
    })
    with urlopen(req, timeout=18) as resp:
        final = urlsplit(resp.geturl())
        if resp.status != 200 or final.scheme != "https" or final.netloc != urlsplit(url).netloc:
            raise ValueError("Unexpected status or host")
        payload = resp.read(MAX_BYTES + 1)
        if not payload or len(payload) > MAX_BYTES:
            raise ValueError("Empty or oversized response")
        return payload.decode("utf-8-sig")


def attempt(label, fn, *args, http_errors=None):
    """A source failure must be explicit without masking other publishers."""
    try:
        return fn(*args)
    except (ValueError, HTTPException, OSError, TypeError, KeyError, AttributeError, ET.ParseError,
            subprocess.SubprocessError, OverflowError, IndexError) as exc:
        # Keep only the numeric HTTP code. A response body, reason or
        # redirect URL can include provider text that must not be published.
        reason = type(exc).__name__
        if isinstance(exc, HTTPError) and type(exc.code) is int and 400 <= exc.code <= 599:
            reason = f"HTTP {exc.code}"
            if http_errors is not None:
                http_errors[label] = exc.code
        print(f"{label} unavailable ({reason})", file=sys.stderr)
        return None


def read_previous(name, folder):
    # A GitHub Actions run starts with the tracked baseline, not yesterday's site.
    # Consider both and retain the most recent valid edition.
    values = []
    path = folder / name
    if path.is_file():
        values.append(attempt(name, json.loads, path.read_text("utf-8")))
    values.append(attempt("published " + name, lambda: json.loads(fetch(SITE + name))))
    return [v for v in values if isinstance(v, dict)]


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template", "noscript"):
            self.hidden += 1
        elif not self.hidden and tag in ("li", "p", "h1", "h2", "br", "hr"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "noscript"):
            self.hidden = max(0, self.hidden - 1)
        elif not self.hidden and tag in ("li", "p"):
            self.text.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(" ".join(data.split()))


def visible(raw):
    if "</html>" not in raw.lower():
        raise ValueError("Incomplete document")
    parser = Visible()
    parser.feed(raw)
    parser.close()
    return " ".join(parser.text)


def marker(key, raw):
    """Only positively identify the specific reviewed statement. Never guess replacements."""
    body = visible(raw).lower()
    text = " ".join(body.split())
    if key == "porter":
        if "porter" not in text or "pilot" not in text:
            raise ValueError("Unexpected pilot page")
        text = re.sub(r"[‐‑–—]", "-", text)
        # Recognize only a positive, pending deal announcement. Keep the
        # source alert active for new or conflicting reports.
        agreed = re.search(r"\bporter(?: airlines)? pilots (?:have )?(?:reach(?:ed)?|announced?) a tentative (?:first )?(?:collective )?agreement\b", text)
        pending = agreed and re.search(r"\b(?:ratification|vote on the (?:tentative )?agreement)\b", text)
        # The public council page now posts the TA1 banner. A link to old
        # TA1 materials alone cannot confirm that the announcement is current.
        banner = ("welcome to alpa, porter pilots" in text and
                  re.search(r"^\s*tentative\s+agreement\s+reached\s*!\s*your\s+negotiators\s+have\s+delivered\."
                            r"\s*watch\s+the\s+video\s+and\s+access\s+ta\s+resources\s+below\.\s*ta1\s+information\b",
                            body, re.MULTILINE))
        conflict = re.search(r"\b(?:ratified|rejected|voted|strike notice|on strike|strike begins|withdrawn|"
                             r"vote results?|ratification results?|ta2|rescinded|voting closed)\b", text)
        if (pending or banner) and not conflict:
            return "tentative"
        known = re.search(r"porter pilots have served a 72[- ]hour strike notice\b", text)
        changed = re.search(
            r"tentative (?:agreement|deal)|agreement (?:reached|ratified)|"
            r"(?:called off|averted|withdrawn|rescinded|paused|suspended|cancelled|canceled)|"
            r"on strike|strike (?:begins|has begun|is over)|return to work|"
            r"\b(?:new deal|new contract|binding arbitration)\b", text)
        return "notice" if known and not changed else "changed"
    if key == "westjet":
        if "westjet" not in text or "negotiations" not in text:
            raise ValueError("Unexpected union page")
        return "direct" if "current stage stage 3: direct bargaining" in text else "changed"
    if key == "postmasters":
        if "postmasters and assistants association" not in text:
            raise ValueError("Unexpected postmasters page")
        # CPAA keeps old notices on the same page. Confirm the reviewed
        # result in one update only. A new result must trigger review even
        # when the old article is still present further down the page.
        before, found, rest = text.partition("member update")
        if not found or re.search(
            r"\b(?:ratifi\w+|reject\w+|voted?|results?|strike notice|agreement signed|"
            r"correction to the vote|voting deadline)\b|\d+\s*%", before
        ):
            return "changed"
        update = rest.partition("member update")[0].strip()
        result = re.match(
            r"december 17(?:\s*th)?,? 2026 cpaa members ratify new two-year collective agreement "
            r"[^.%]{0,180}\b92% of (?:the )?votes received\b[^.%]{0,45}\bvoted in favour "
            r"of ratifying\b[^.%]{0,50}\bcollective agreement with canada post corporation\. "
            r"[^.%]{0,85}\bjanuary 1, 2027,? to december 31, 2028\b",
            update,
        )
        conflict = re.search(
            r"\b(?:not|incorrect|correction|rejected|rescinded|withdrawn|strike notice|"
            r"agreement signed|recount)\b", update)
        if not result or conflict:
            return "changed"
        return "ratified"
    raise ValueError("Unknown source")


MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
LOCAL = r"(\d{1,2})(?:er)? ([a-zéû]+) (20\d\d) à (\d{1,2}) h(?: (\d\d))?"
CASE = re.compile(
    r"^(\d{6,10})\s*:\s*.+?\s+c\. (.{2,160}?)\. Avis de grève à durée déterminée du "
    + LOCAL + " au " + LOCAL + r"\.", re.I)


def provincial_time(fields):
    day, month, year, hour, minute = fields
    return datetime(int(year), MONTHS.index(month.lower()) + 1, int(day), int(hour),
                    int(minute or 0), tzinfo=EASTERN)


def tribunal(raw, now):
    """Only explicitly dated fixed periods. A notice is not proof of actual action."""
    body = visible(raw)
    if "Tribunal administratif du travail" not in body or "services essentiels" not in body.lower():
        raise ValueError("Unexpected tribunal page")
    records = {}
    for item in body.splitlines():
        line = " ".join(item.split())
        if "avis de grève à durée déterminée" not in line.lower():
            continue
        match = CASE.match(line)
        if not match:
            # The same page has historical rows with no years, and separate one-day formats.
            # Do not infer their year from today's date.
            if len(re.findall(r"\b20\d\d\b", line)) >= 2:
                raise ValueError("Review changed fixed-period format")
            continue
        if re.search(r"annul|retir|suspend|insuffisant|révoqu|reporté|désistement", line, re.I):
            continue
        fields = match.groups()
        number, organization = fields[:2]
        start, end = provincial_time(fields[2:7]), provincial_time(fields[7:12])
        if start >= end:
            raise ValueError("Invalid notice period")
        if end <= now:
            continue
        # Preserve the exact endpoints as well as calendar labels. Midnight ends
        # the previous service day, not the whole next date.
        records[number] = dict(case=number, organization=organization, start=str(start.date()),
                               end=str(end.date()), startAt=iso(start), endAt=iso(end),
                               url=CHECKS["quebec"])
    if "décisions en services essentiels" not in body.lower():
        raise ValueError("Incomplete tribunal list")
    return sorted(records.values(), key=lambda row: row["startAt"])


TOPICS = {
    "porter": r"\bporter\b",
    "canada-post": r"\b(canada post|cupw|cpaa|postes canada|postal workers)\b",
    "westjet": r"\bwestjet\b",
    "public-services": r"\b(rail|cn|cpkc|transit|airport|ferries|treasury board|cra|"
                       r"public service|psac|air canada|purolator|flight attendants|"
                       r"teachers|nurses|paramedics|tc bargaining|pa bargaining|eb bargaining)\b",
}
SIGNAL = re.compile(r"\b(strikes?|walkout|talks|stoppage|contract|conciliation|bargaining|"
                    r"negotiati\w+|lockout|labour|job action|labour dispute|"
                    r"union|deal|agree\w+|vote\w*|pilot\w*|mediation|cancel\w+|"
                    r"disrupt\w+|strikebound|ratif\w+)\b", re.I)


def headline(source, title, link, published, now):
    parts = urlsplit(link)
    if (parts.scheme != "https" or parts.netloc != urlsplit(FEEDS[source]).netloc
            or re.search(r"[\s<>\\]", link) or len(link) > 600):
        return None
    title = " ".join(unescape(title).split())
    if not 10 <= len(title) <= 200 or "<" in title or ">" in title or not SIGNAL.search(title):
        return None
    if not now - MAX_NEWS_AGE <= published <= now:
        return None
    for topic, regex in TOPICS.items():
        if re.search(regex, title, re.I):
            return dict(topic=topic, source=source, title=title, url=link, publishedAt=iso(published))
    return None


def rss(source, raw, now):
    if re.search(r"<!DOCTYPE|<!ENTITY", raw, re.I):
        raise ValueError("Unsupported feed")
    root = ET.fromstring(raw)
    items = root.findall("./channel/item")
    if not items:
        raise ValueError("No RSS items")
    results, dated = [], False
    for item in items:
        stamp = item.findtext("pubDate")
        if not stamp:
            continue
        published = parsedate_to_datetime(stamp)
        if not published.tzinfo:
            continue
        dated = True
        row = headline(source, item.findtext("title", ""), item.findtext("link", "").strip(),
                       published, now)
        if row:
            results.append(row)
    if not dated:
        raise ValueError("Feed has no publication dates")
    return results


def latest(rows):
    seen, output = set(), []
    # Keep the latest per publisher/topic, never stack conflicting same-feed
    # stories (e.g. yesterday's "no notice" below today's notice).
    for row in sorted(rows, key=lambda row: row["publishedAt"], reverse=True):
        key = (urlsplit(row["url"]).netloc, row["topic"])
        if key not in seen:
            output.append(row)
            seen.add(key)
    return output


def prior_notices(old, now):
    # If the tribunal is unreachable, label the last good edition separately.
    # Never let an expired period or a URL from the retained file re-enter.
    rows = []
    for row in old.get("notices", []):
        if (row.get("url") == CHECKS["quebec"] and re.fullmatch(r"\d{6,10}", row["case"])
                and utc(row["startAt"]) < utc(row["endAt"]) and utc(row["endAt"]) > now):
            rows.append(row)
    return rows


def live(now, previous, fetcher=fetch):
    stamp = iso(now)
    result = {"checkedAt": stamp, "feeds": [], "headlines": []}
    inputs = {**CHECKS, **FEEDS}
    http_errors = {}

    def check(key):
        raw = fetcher(inputs[key])
        if key == "quebec":
            return tribunal(raw, now)
        if key in CHECKS:
            return marker(key, raw)
        return rss(key, raw, now)

    with ThreadPoolExecutor(max_workers=5) as pool:
        signals = dict(zip(inputs, pool.map(lambda k: attempt(k, check, k, http_errors=http_errors), inputs)))
    for key, url in CHECKS.items():
        signal = signals[key]
        old = previous.get(key, {})
        if key == "quebec":
            result[key] = dict(url=url, state="ok" if signal is not None else "unavailable",
                               asOf=stamp if signal is not None else old.get("asOf"),
                               notices=signal if signal is not None else prior_notices(old, now))
        else:
            # A previous URL's verification cannot vouch for a new source.
            last = old.get("lastVerifiedAt") if old.get("url") == url else None
            result[key] = dict(url=url, checkedAt=stamp, state=signal or "unavailable",
                               lastVerifiedAt=stamp if signal and signal != "changed" else last)
            if key in http_errors:
                result[key]["httpStatus"] = http_errors[key]

    for source, url in FEEDS.items():
        signal = signals[source]
        prev = next((r for r in previous.get("feeds", []) if r["url"] == url), {})
        result["feeds"].append(dict(source=source, url=url, state="ok" if signal is not None else "unavailable",
                                    lastVerifiedAt=stamp if signal is not None else prev.get("lastVerifiedAt")))
        # A fast-moving RSS feed can drop an item before a traveller returns.
        # Keep the latest qualifying item, always with its original publication
        # time, until a more recent match arrives or the item ages out.
        result["headlines"].extend(signal or [])
        for row in previous.get("headlines", []):
            if row["source"] == source:
                valid = headline(source, row["title"], row["url"], utc(row["publishedAt"]), now)
                if valid:
                    result["headlines"].append(valid)
    result["headlines"] = latest(result["headlines"])
    return result


def valid_calendar(data, today):
    try:
        return (data["sources"] == calendar_import.SOURCES and
                date.fromisoformat(data["asOf"]) <= today and bool(data["records"]) and
                all(r["source"] in data["sources"] and re.fullmatch(r"\d{5}-\d{2}", r["file"])
                    and date.fromisoformat(r["edition"]) <= today
                    and (r["expires"] is None or date.fromisoformat(r["expires"]))
                    and all(isinstance(r[k], str) for k in ("employer", "place", "union", "category", "unit"))
                    and isinstance(r["employees"], int) for r in data["records"]))
    except (ValueError, TypeError, KeyError):
        return False


def collect_calendar(previous, today):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "calendar.json"
        if previous:
            calendar_import.save(path, previous)
        subprocess.run([sys.executable, str(ROOT / "scripts/calendar_import.py"),
                        "--output", str(path), "--today", str(today)], check=True, timeout=145)
        data = json.loads(path.read_text("utf-8"))
        if not valid_calendar(data, today) or (previous and data["asOf"] < previous["asOf"]):
            raise ValueError("Invalid or regressing federal calendar")
        return data


def calendar(now, versions, previous, collect=collect_calendar):
    today = now.astimezone(EASTERN).date()
    # On equal publication dates the live copy may carry corrections from a
    # later poll. Do not roll those back to the baseline on an hourly rebuild.
    saved = max((v for v in reversed(versions) if valid_calendar(v, today)),
                key=lambda v: v["asOf"], default=None)
    if saved:
        current_rows = [row for row in saved["records"]
                        if not row["expires"] or row["expires"] >= str(today)]
        if current_rows:
            saved = dict(saved, records=current_rows)
    last = previous.get("lastVerifiedAt") if saved and saved["asOf"] == previous.get("asOf") else None
    if last and timedelta() <= now - utc(last) < RECHECK_CALENDAR:
        return saved, previous
    updated = attempt("calendar", collect, saved, today)
    if not updated and not saved:
        raise ValueError("No validated federal calendar to publish")
    current = updated or saved
    return current, dict(asOf=current["asOf"], state="ok" if updated else "unavailable",
                         lastVerifiedAt=iso(now) if updated else last)


def main():
    now = datetime.now(timezone.utc)
    known = read_previous("status.json", DATA)
    previous = max((v for v in known if v.get("checkedAt") and utc(v["checkedAt"]) <= now),
                   key=lambda v: v["checkedAt"], default={})
    status = live(now, previous)
    records, status["calendar"] = calendar(now, read_previous("calendar.json", DATA),
                                          previous.get("calendar", {}))
    if (all(status[key]["state"] == "unavailable" for key in CHECKS)
            and not any(feed["state"] == "ok" for feed in status["feeds"])):
        raise ValueError("No working public update sources. Keep the existing deployment.")
    calendar_import.save(DATA / "calendar.json", records)
    calendar_import.save(DATA / "status.json", status)
    print(f"Hourly check began {status['checkedAt']} · " +
          ", ".join(f"{key} {status[key]['state']}" for key in CHECKS) +
          f" · {len(status['headlines'])} headlines · ESDC edition {records['asOf']}")


if __name__ == "__main__":
    main()
