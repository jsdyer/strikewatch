# Strike Watch Canada

[Find a Canadian service](https://coolcode.ca/strikewatch/) · [Check a Porter trip](https://coolcode.ca/strikewatch/porter-airlines/#dates) · [Follow dated updates](https://coolcode.ca/strikewatch/updates.xml)

<!-- coolcode:guide -->
See what the Porter Airlines pilots’ tentative agreement means for your trip, choose departure and return dates and check each flight with the airline. Look up Canada Post, transit and public services by name or region. The impact label describes what could change for customers. The separate labour stage tells you whether a vote, notice, service change or settlement has been announced. Use the contract calendar to look further ahead. Expiry alone does not schedule a strike. Open Strike history to see which services stopped during past Canadian strikes, how they resumed and what changed afterward. In the Bargaining Ledger, look up a wage settlement by employer or job. Compare the previous expiry when verified and open Wage Window with the same inflation dates.
<!-- /coolcode:guide -->

The service directory opens when you search, change a filter, or select the update count. [All services](https://coolcode.ca/strikewatch/#services) opens it directly. Expand all opens only the displayed matches. A link to a specific update reveals that entry even when a previous filter would hide it.

## Expand or customize

- Edit `web/data/watch.json` for reviewed cases. Keep distinct groups separate, use stable IDs, date and link every event, and explain the practical consequence. A major seasonal impact is independent of how likely a walkout is. Add dated milestones separately. Set `recheckAfter` to a date (YYYY-MM-DD) for a dated case that must move to earlier updates once the day ends in Eastern time. Use a record’s own `reviewedAt` (UTC) for a targeted update. Advance the general `reviewedAt` only after reviewing the whole list.
- Check `scripts/publish.py` for permanent routes, special briefings, the dated agreement, travel checklist and FAQ. When a notice is withdrawn, replaced or settled, update both the case and its briefing, the state markers in `scripts/refresh.py`, time data, browser guards and tests together. The December 16 agreement moved Porter into the deals filter. Keep the old notice time in the historical timeline only. Changes, earlier notices, new reports or a failed read of the pilot page never undo the dated agreement or certify a flight. The [CPAA member update](https://cpaa-acmpa.ca/wp/) of December 17, 2026 reported 92% approval among votes received for the 2027–28 agreement. The check requires the date, result and term together in the latest member update. A prior ballot deadline or a different result triggers review. No flight manifest or reservation API is used.
- The live Porter check follows the [pilots’ council](https://poe.alpa.org/). It recognizes the specific TA1 announcement on the public page. An old link to the materials alone cannot confirm it. The [December 16 union release](https://www.alpa.org/press-room/2026/12/porter-pilots-reach-tentative-agreement-on-first-collective-agreement) explains the member vote. Neither the banner nor the release establishes a vote result. The former conciliation page remains a historical citation only.
- The Porter timeline links to the airline and union statements of December 16, 2026. They document the proposal only. If the council refuses the live check, the page shows that gap even when the previous review is overdue. Confirm any later ballot outcome before revising the status.
- Scheduled GitHub Actions try the sources in `CHECKS` and `FEEDS` hourly, recheck the federal calendar daily and publish the generated site. See [the calendar notes](CALENDAR.md). Automatic matches can draw attention to a change. They never declare that a service stopped or that a dispute was resolved. The source check time and editorial review time are independent. For failed pilot and postmaster requests, `httpStatus` records an HTTP error code when available. Inspect the public source before changing any reviewed status.
- `web/data/status.json` and `web/data/calendar.json` are fallback snapshots. The publisher also checks for newer published snapshots. Inspect unavailable checks, the source dates and the public links before interpreting any missing records. A failed fetch is not an all-clear.
- The static build includes permanent service pages, JSON-LD, RSS and a sitemap. Dates, search filters and calendar downloads work in the browser. Link to a case using its fragment or prefill the federal search using `?contract=Porter#calendar`.

### Bargaining Ledger

[Look up an agreement](https://coolcode.ca/strikewatch/history/#bargaining) or [follow Metro Ontario’s expiry to settlement](https://coolcode.ca/strikewatch/history/#deal-00506-15). The reviewed October 31, 2026 edition covers 113 distinct files from October 2025 through October 2026. Neither contract expiry nor the length of a negotiation establishes a strike or a service interruption.

The Labour Program publishes major settlements for units of 500+ employees. We combine its [monthly](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/wages/wages-listing-industry-month.html) and [quarterly](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/wages/wages-listing-industry-quarter.html) tables by full file number. All 80 overlapping records agree. Every period and industry must match independently published agreement and employee totals. The annual industry chart shows ten settlement years including the partial current year. First-year rates are available in industry summaries. Individual files report a sequence of up to three increases without effective dates. A zero stays zero and an unreported increase stays blank. [Federal definitions](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/wages/technical-notes.html) explain base rates, weighting and cost-of-living assumptions.

Of those files, 71 match a published contract term by file, employer, employee count, jobs, union and dates. A further 15 have a verified previous expiry. We require the expiry table’s explicit link to the current settlement, matching unit, employer, jurisdiction and location, and consecutive terms. We omit a linked PepsiCo expiry because the listed occupations changed. We never derive a previous expiry by subtracting the contract duration. The Air Canada link from the 2025 flight attendant strike covers that specific unit.

Statistics Canada table 18-10-0004-01 via Wage Window supplies Canadian all-items CPI, unadjusted. We compare the settlement month to the same month a year earlier. Wage Window receives the geography and two months only. Neither the measure nor these dates establish a worker’s real wage change.

This is a dated review separate from hourly service checks. Run `python3 scripts/settlements.py` to check the five federal pages and Wage Window without writing. Review the source edition, the linked records, coverage and featured case links, then run `python3 scripts/settlements.py --publish` to replace `web/data/settlements.json` atomically. For offline reproduction add `--input DIRECTORY` containing the UTF-8 pages named by their source keys in the snapshot. Recheck the expected counts in the tests, refresh this guide and run the offline build, tests and browser checks below before committing. An edition change may require revising featured examples as the published windows roll.

### Strike history

[The archive](https://coolcode.ca/strikewatch/history/) is a separate, manually reviewed selection. The hourly collector never promotes an alert to history or advances its review date. The downloadable data and the page come from `web/data/history.json`. To add a case, copy a case object, choose a unique slug ending in its start year and update all text, service, location and source fields. Include two or more distinct, direct HTTPS sources. Use ISO calendar dates for the main walkout (`start`) and the explicitly named `milestone` (`end`). The latter may be a deal, a vote or the first return of service. Subtracting the two will not reliably give days lost. Use the optional `related` mapping to link each case slug to a comparable second case. Advance `reviewed` after checking the sources.

The WestJet daily figures are transcribed from its July 3, 2024 cancellation table by scheduled departure date. The chart checks the total and sums departures after June 30. Update the examples in `scripts/history_view.py` and their tests if replacing a featured case. The default offline build regenerates the full archive, filters and sitemap. Test the page and a case fragment before publishing to main through the same workflow as the current watch.

## Test and build

Use Python 3.12 with time zone data and Node 24. The refresh step needs public internet access. Skip it to build with the repository snapshots.

```sh
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/refresh.py
python3 scripts/build.py
python3 -m pip install -r tests/browser-requirements.txt
python3 -m playwright install chromium
python3 tests/browser_smoke.py
```

The Pages workflow publishes `dist/` only after the build and browser tests pass. The snapshots used in production can be inspected under [data/status.json](https://coolcode.ca/strikewatch/data/status.json).
