"""Local coverage of monitoring, deliberately independent of the network."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import refresh as r

NOW = datetime(2026, 12, 15, 7, tzinfo=timezone.utc)
NOTICE = "Porter pilots have served a 72-hour strike notice."
TAT = """<html><title>Tribunal administratif du travail</title>
<h2>Décisions en services essentiels</h2>
<ul><li>1509382 : Syndicat c. Commission de Montréal. Avis de grève à durée déterminée
du 16 décembre 2026 à 0 h 01 au 8 janvier 2027 à 0 h. Le TAT juge suffisants les services essentiels.</li>
<li>1494871 : Union c. Organisation. Avis de grève à durée déterminée du 22 septembre à 6 h au 28 septembre à 6 h.</li>
<li>1111111 : Union c. Fermée. Avis de grève à durée déterminée du 20 novembre 2026 à 0 h 01 au 30 novembre 2026 à 23 h 59.</li>
</ul></html>"""
PORTER = "Global News"
TA1 = """<h5>Welcome to ALPA,<br>Porter Pilots!</h5>
<h1>Tentative Agreement Reached!&nbsp;</h1>
<p>Your negotiators have delivered. Watch the video and access TA resources below.</p>
<a href="/contract-2026">TA1 Information</a>"""
CPAA = """<h2>Member update</h2><p>December 17<sup>th</sup> 2026</p>
<p>CPAA members ratify new two-year collective agreement</p>
<p>Canadian Postmasters and Assistants Association reports 92% of votes received
have voted in favour of ratifying a collective agreement with Canada Post Corporation.</p>
<p>The term runs January 1, 2027, to December 31, 2028.</p>"""


def page(text):
    return "<html><body>" + text + "</body></html>"


def item(title="Porter pilots issue strike notice", slug="new", day=14, publisher="globalnews.ca"):
    return f"""<item><title>{title}</title><link>https://{publisher}/{slug}</link>
    <pubDate>Mon, {day} Dec 2026 20:14:34 -0500</pubDate></item>"""


def feed(*items):
    return "<rss><channel>" + "".join(items) + "</channel></rss>"


def fixture(url):
    if url == r.CHECKS["quebec"]:
        return TAT
    if url == r.CHECKS["porter"]:
        return page(NOTICE)
    if url == r.CHECKS["postmasters"]:
        return page(CPAA)
    if url == r.CHECKS["westjet"]:
        return page("WestJet negotiations Current Stage Stage 3: Direct Bargaining")
    return feed(item())


class Monitor(unittest.TestCase):
    def test_only_explicit_union_confirmation(self):
        self.assertEqual(r.marker("porter", page(NOTICE.replace("-", "‑"))), "notice")
        for body in ("Porter pilots may strike.", NOTICE + " A tentative agreement is in place.",
                     NOTICE + " The strike was averted.", "Porter pilots <script>" + NOTICE + "</script>"):
            self.assertEqual(r.marker("porter", page(body)), "changed")
        for raw in (page("Just a moment"), "<html>" + NOTICE):
            with self.assertRaises(ValueError):
                r.marker("porter", raw)

    def test_ratification_requires_the_dated_result_and_term_in_one_update(self):
        header = 'Canadian Postmasters and Assistants Association. ' + 'Magazine correction. ' * 160
        old = 'Member update. Ratification voting deadline has been extended to December 16, 2026.'
        self.assertEqual(r.marker('postmasters', page(header + CPAA + old)), 'ratified')
        for update in (old, old + CPAA, 'Strike notice. ' + CPAA, 'Agreement signed. ' + CPAA,
                       'New voting results. ' + CPAA, 'Member update December 20. ' + CPAA,
                       CPAA.replace('December 17', 'December 19'), CPAA.replace('92%', '82%'),
                       CPAA.replace('voted', 'not voted'), CPAA.replace('favour', 'opposition'), CPAA.replace('2028', '2029'),
                       CPAA.replace('92%', 'Member update 92%'), CPAA + ' Recount requested.'):
            with self.subTest(update=update):
                self.assertEqual(r.marker('postmasters', page(header + update)), 'changed')
        with self.assertRaises(ValueError):
            r.marker('postmasters', page('Just a moment...'))

    def test_regressed_ballot_page_preserves_last_verified_time(self):
        now = datetime(2026, 12, 17, 22, tzinfo=timezone.utc)
        current = r.live(now, {}, fixture)
        old = page('Postmasters and Assistants Association. Voting deadline December 16.')
        next_run = r.live(now + timedelta(hours=1), current,
                          lambda url: old if url == r.CHECKS['postmasters'] else fixture(url))
        self.assertEqual(next_run['postmasters']['state'], 'changed')
        self.assertEqual(next_run['postmasters']['lastVerifiedAt'], current['checkedAt'])

    def test_pilot_deal_language_requires_reviewed_agreement_and_a_pending_vote(self):
        deal = 'Porter pilots reach a tentative agreement. Vote on the agreement.'
        self.assertEqual(r.marker('porter', page(deal)), 'tentative')
        for words in ['Porter pilots hope to reach a tentative agreement. Ratification expected.',
                      deal + ' Agreement rejected.', deal + ' Pilots ratified the contract.',
                      deal + ' New strike notice.', 'Porter pilots reach a tentative agreement.']:
            self.assertEqual(r.marker('porter',page(words)), 'changed')

    def test_tat_local_dates(self):
        rows = r.tribunal(TAT, NOW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["case"], "1509382")
        self.assertEqual(rows[0]["organization"], "Commission de Montréal")
        self.assertEqual(rows[0]["startAt"], "2026-12-16T05:01:00Z")
        self.assertEqual(rows[0]["endAt"], "2027-01-08T05:00:00Z")
        self.assertEqual(r.tribunal(TAT, r.utc(rows[0]["endAt"])), [])
        self.assertEqual(r.tribunal(TAT.replace("Le TAT", "Avis retiré. Le TAT"), NOW), [])
        with self.assertRaises(ValueError):
            r.tribunal(TAT.replace("16 décembre", "32 décembre"), NOW)
        with self.assertRaises(ValueError):
            r.tribunal(page("Notices"), NOW)

    def test_pilot_homepage_requires_the_specific_ta1_banner(self):
        self.assertEqual(r.CHECKS["porter"], "https://poe.alpa.org/")
        self.assertEqual(r.marker("porter", page(TA1)), "tentative")
        for body in (TA1.replace("Tentative", "No tentative"), TA1.replace("TA1", "TA2"),
                     TA1.replace("Welcome to ALPA,", "Welcome to another council,"),
                     TA1.replace("Tentative Agreement Reached!", "Previous agreement"),
                     TA1 + " Ratification results", TA1 + " Pilots rejected TA1",
                     TA1 + " New strike notice", TA1 + " Contract ratified",
                     "Porter pilots <script>" + TA1 + "</script>"):
            with self.subTest(body=body):
                self.assertEqual(r.marker("porter", page(body)), "changed")

    def test_source_denial_is_explicit_and_never_carries_a_different_urls_check(self):
        def denied(url):
            if url == r.CHECKS["porter"]:
                raise HTTPError(url, 403, "private response", {}, None)
            return fixture(url)
        old = {"porter": {"url":"https://poe.alpa.org/conciliation", "lastVerifiedAt":r.iso(NOW)}}
        with patch("sys.stderr") as stderr:
            blocked = r.live(NOW + timedelta(hours=1), old, denied)
            self.assertIn("HTTP 403", str(stderr.mock_calls))
            self.assertNotIn("private response", str(stderr.mock_calls))
        self.assertEqual(blocked["porter"]["state"], "unavailable")
        self.assertEqual(blocked["porter"]["httpStatus"], 403)
        self.assertIsNone(blocked["porter"]["lastVerifiedAt"])
        self.assertNotIn("private response", str(blocked))
        self.assertNotIn("httpStatus", blocked["westjet"])
        fresh = r.live(NOW + timedelta(hours=2), blocked,
                       lambda url: page(TA1) if url == r.CHECKS["porter"] else fixture(url))
        self.assertEqual(fresh["porter"]["state"], "tentative")
        self.assertNotIn("httpStatus", fresh["porter"])
        with patch("sys.stderr"):
            failed = r.live(NOW + timedelta(hours=3), fresh, denied)
        self.assertEqual(failed["porter"]["lastVerifiedAt"], fresh["checkedAt"])

    def test_rss_current_matching_publisher_only(self):
        raw = feed(item(), item("Porter pilots still in talks", "old", 12),
                   item(day=18), item(day=2), item(publisher="globalnews.ca.invalid"),
                   item("Porter introduces new summer route"), item("Reporter suspended during strike"))
        rows = r.latest(r.rss(PORTER, raw, NOW))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["topic"], "porter")
        self.assertEqual(rows[0]["url"], "https://globalnews.ca/new")
        self.assertEqual(rows[0]["publishedAt"], "2026-12-15T01:14:34Z")
        with self.assertRaises(ValueError):
            r.rss(PORTER, '<!DOCTYPE html><html></html>', NOW)
        with self.assertRaises(ValueError):
            r.rss(PORTER, feed(item().replace("pubDate", "missing")), NOW)

    def test_distinct_check_and_confirmation_times(self):
        saved = r.live(NOW, {}, fixture)
        self.assertEqual(saved["postmasters"]["state"], "ratified")
        self.assertEqual(saved["westjet"]["state"], "direct")
        self.assertEqual(saved["porter"]["state"], "notice")
        self.assertEqual(len(saved["headlines"]), 1)
        self.assertNotIn("reviewedAt", saved)
        quick_roll = r.live(NOW + timedelta(hours=1), saved, lambda u:
                            feed(item("News about other events")) if u in r.FEEDS.values() else fixture(u))
        self.assertEqual(quick_roll["headlines"], saved["headlines"])
        with patch("sys.stderr"):
            missed = r.live(NOW + timedelta(hours=1), saved, Mock(side_effect=OSError()))
            old = r.live(NOW + timedelta(days=27), missed, Mock(side_effect=OSError()))
        self.assertEqual(missed["porter"]["state"], "unavailable")
        self.assertNotEqual(saved["checkedAt"], missed["checkedAt"])
        self.assertEqual(saved["checkedAt"], missed["porter"]["lastVerifiedAt"])
        self.assertEqual(missed["quebec"]["state"], "unavailable")
        self.assertEqual(missed["quebec"]["notices"], saved["quebec"]["notices"])
        self.assertEqual(saved["headlines"], missed["headlines"])
        self.assertEqual(old["quebec"]["notices"], [])
        self.assertEqual(old["headlines"], [])
        changed = r.live(NOW + timedelta(hours=2), saved,
                         lambda url: fixture(url).replace(NOTICE, "Porter pilots reach tentative agreement"))
        self.assertEqual(changed["porter"]["state"], "changed")
        self.assertEqual(changed["porter"]["lastVerifiedAt"], saved["checkedAt"])

    def test_only_daily_esdc_with_verified_backup(self):
        ed = "2026-10-31"
        saved = dict(sources=r.calendar_import.SOURCES, asOf=ed,
                     records=[dict(employer="Airport", employees=100, union="Example", unit="Staff",
                                   category="Air travel", file="12345-01", place="BC",
                                   source="expiry", edition=ed, expires="2026-12-31")])
        bad = dict(saved, sources={"expiry": "https://unknown.invalid/"})
        old = dict(asOf=ed, state="ok", lastVerifiedAt=r.iso(NOW - timedelta(hours=2)))
        collect = Mock(side_effect=OSError())
        self.assertEqual(r.calendar(NOW, [bad, saved], old, collect), (saved, old))
        collect.assert_not_called()
        with patch("sys.stderr"):
            data, status = r.calendar(NOW + timedelta(days=1), [bad, saved], old, collect)
            self.assertEqual(data, saved)
            self.assertEqual(status["state"], "unavailable")
            self.assertEqual(status["lastVerifiedAt"], old["lastVerifiedAt"])
            with self.assertRaises(ValueError):
                r.calendar(NOW, [bad], old, collect)
        self.assertEqual(collect.call_count, 2)
        corrected = dict(saved, records=[dict(saved["records"][0], employer="Updated")])
        self.assertEqual(r.calendar(NOW, [saved, corrected], old, collect), (corrected, old))


if __name__ == "__main__":
    unittest.main()
