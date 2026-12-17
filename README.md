# Strike Watch Canada

[Find a Canadian service](https://coolcode.ca/strikewatch/) · [Check a Porter trip](https://coolcode.ca/strikewatch/porter-airlines/#dates) · [Follow dated updates](https://coolcode.ca/strikewatch/updates.xml)

<!-- coolcode:guide -->
See what the Porter Airlines pilots’ tentative agreement means for your trip, choose departure and return dates and check each flight with the airline. Look up Canada Post, transit and public services by name or region. The impact label describes what could change for customers. The separate labour stage tells you whether a vote, notice, service change or settlement has been announced. Use the contract calendar to look further ahead. Expiry alone does not schedule a strike. Open Strike history to see which services stopped during past Canadian strikes, how they resumed and what changed afterward.
<!-- /coolcode:guide -->

## Expand or customize

- Edit `web/data/watch.json` for reviewed cases. Keep distinct groups separate, use stable IDs, date and link every event, and explain the practical consequence. A major seasonal impact is independent of how likely a walkout is. Add dated milestones separately. Set `recheckAfter` to a date (YYYY-MM-DD) for a dated case that must move to earlier updates once the day ends in Eastern time. Use a record’s own `reviewedAt` (UTC) for a targeted update. Advance the general `reviewedAt` only after reviewing the whole list.
- Check `scripts/publish.py` for permanent routes, special briefings, the dated agreement, travel checklist and FAQ. When a notice is withdrawn, replaced or settled, update both the case and its briefing, the state markers in `scripts/refresh.py`, time data, browser guards and tests together. The December 16 agreement moved Porter into the deals filter. Keep the old notice time in the historical timeline only. Changes, earlier notices, new reports or a failed read of the pilot page never undo the dated agreement or certify a flight. The CPAA check looks for its December ballot deadline in context and flags new voting or bargaining announcements. No flight manifest or reservation API is used.
- Scheduled GitHub Actions try the sources in `CHECKS` and `FEEDS` hourly, recheck the federal calendar daily and publish the generated site. See [the calendar notes](CALENDAR.md). Automatic matches can draw attention to a change. They never declare that a service stopped or that a dispute was resolved. The source check time and editorial review time are independent.
- `web/data/status.json` and `web/data/calendar.json` are fallback snapshots. The publisher also checks for newer published snapshots. Inspect unavailable checks, the source dates and the public links before interpreting any missing records. A failed fetch is not an all-clear.
- The static build includes permanent service pages, JSON-LD, RSS and a sitemap. Dates, search filters and calendar downloads work in the browser. Link to a case using its fragment or prefill the federal search using `?contract=Porter#calendar`.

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
