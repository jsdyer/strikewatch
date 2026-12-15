# Contract calendar

## What a record means

Employment and Social Development Canada publishes three lists used here. These are bargaining records. The calendar alone never establishes a disruption, the legality of a strike, or the operational effect of a negotiation.

| Source key | Federal publication | Meaning of the date |
| --- | --- | --- |
| `expiry` | [Expiries by industry](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/negotiations/expiries-sje.html) | A listed bargaining agreement ends on this date. |
| `first` | [First major agreements](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/negotiations/first-major-fjs.html) | No expiry is given. Check the individual group for later news. |
| `settled` | [Ratified settlements](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/settlements.html) | The date is the end of the new term. The agreement may run for years. |

[ESDC's calendar](https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/negotiations.html) covers units with at least 100 employees under federal jurisdiction or 500 under provincial jurisdiction. CoolCode selects services such as transport, delivery, utilities, health care and education using employer, occupation and union names. These labels are editorial groupings. They do not determine essential-service status. Smaller groups and unmatched employers are absent. For example, the October 2026 first-agreement list has two Porter files, 15389-01 for pilots and 15400-01 for cabin crew. A pilot update cannot be applied to both.

## Refresh

Use Python 3.10 or later with the system time zone database. No API key or third-party packages are needed. The three public English HTML tables are monthly publications. A scheduled run once a week can pick up each edition and remove dates already past. Keep the output between builds.

```sh
python3 scripts/calendar_import.py --output web/data/calendar.json
python3 -m unittest discover -s tests -p test_calendar_import.py
```

The default cutoff is today in Toronto, inclusive. To reproduce a build offline, store the three downloaded HTML pages in one directory with their URL basenames, then add `--from-dir DIRECTORY --today 2026-12-15`. Run on a copy of the previous output to reproduce the same history. Failures leave the previous file untouched. Check the source edition and page layout before retrying. A failed run should flag the check for review. Do not turn it into a public disruption alert.

## Fields and selection

- `asOf` is ESDC's publication date, not the page modification date or collector run time. The three input editions must match. `sources` maps each source key to a Canada.ca URL. `records` contains one row per selected ESDC file family.
- `file` is a string including any leading zero. The first five digits identify the series. Higher sequential agreement numbers take precedence. `source` and `edition` identify the published list. The current settlements table also supports `#` followed by the full file number. Older editions can roll off the linked page.
- `expires` is YYYY-MM-DD, or null for a first agreement. Dates earlier than the cutoff, already-ratified old terms and entries marked below the size threshold are omitted. Active terms from the year-to-date settlements list survive a calendar-year rollover until expiry or replacement. Within a year the new edition supersedes the previous list. First agreements disappear when removed from the source.
- `employer`, `union`, `unit` and `place` describe a bargaining group. The location is the one on file and may differ from where customers use a service. `employees` is the reported headcount for that group. Do not add headcounts to infer unique workers or passengers. `category` is the service grouping.
- For the initial December 15, 2026 build the October 31 federal edition yielded 37 upcoming expiry rows, 12 first-agreement rows and 90 future term ends from ratified settlements. Publication dates can lag live events. Review service-specific operator and union announcements separately.

Source data come from Employment and Social Development Canada, collective bargaining calendar and ratified settlements, adapted by CoolCode. This is an independent selection. The Government of Canada does not endorse it.
