"""Import a reviewed Canadian wage settlement edition separately from live alerts."""
import argparse
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import re
from urllib.request import urlopen

from calendar_import import BASE, DATE, MONTHS, SOURCES, Tables, compact, fetch, iso, save

DETAIL = ('File number', 'Employer', 'City and province', 'Jurisdiction', 'Union and affiliation',
          'Number of employees and bargaining unit', 'Settlement date', 'Expiry date',
          'Duration of agreements in months (average)', 'Annual percentage adjustment (average)',
          'First increase', 'Second increase', 'Third increase', 'COLA type')
SECTORS = ('', 'All sectors', 'Private sector', 'Public sector')
SUMMARY = ('Number of agreements', 'Number of employees', DETAIL[8],
           'First year percentage adjustment (average)', DETAIL[9]) * 3
MONTH, QUARTER, TOTALS = ('wages-listing-industry-month', 'wages-listing-industry-quarter', 'wages-industry-sector')
URLS = {key: BASE+'wages/'+key+'.html' for key in (MONTH, QUARTER, TOTALS)}
URLS.update(terms=SOURCES['settled'], expiry=SOURCES['expiry'],
            cpi='https://coolcode.ca/wagewindow/data/cpi.json')
ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


class WageTables(Tables):
    """Add period and industry headers to the calendar reader's cell parser."""
    def __init__(self, aggregate):
        super().__init__('settled')
        self.headers = [SECTORS, SUMMARY] if aggregate else [DETAIL]
        self.width = 16 if aggregate else 14
        self.period = self.summary = None
        self.periods = set()

    def handle_starttag(self, tag, attrs):
        if tag == 'summary':
            self.summary = []
        elif tag == 'table':
            require(self.period and self.period not in self.periods, 'Missing or duplicate period')
            self.periods.add(self.period)
            self.industry, self.index = '', 0
        super().handle_starttag(tag, attrs)

    def handle_data(self, text):
        if self.summary is not None:
            self.summary.append(text)
        super().handle_data(text)

    def handle_endtag(self, tag):
        if tag == 'summary':
            self.period = compact(''.join(self.summary))
            self.summary = None
        elif tag == 'tr' and self.row is not None:
            require(self.cell is None, 'Incomplete wage cell')
            if self.index < len(self.headers):
                require(tuple(self.row) == self.headers[self.index], 'ESDC wage columns changed')
                self.index += 1
                self.header = self.index == len(self.headers)
            elif len(self.row) == 1 and self.width == 14:
                self.industry = self.row[0]
            else:
                require(len(self.row) == self.width and all(self.row), 'Incomplete wage row')
                self.rows.append((self.period, self.industry, self.row))
            self.row = None
        super().handle_endtag(tag)


class Calendar(Tables):
    """The expiries page links an old file to the new settlement's exact file number."""
    def __init__(self, key):
        super().__init__(key)
        self.predecessors = {}

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        href = dict(attrs).get('href', '')
        if tag == 'a' and self.row == [] and '/settlements.html#' in href:
            target = href.split('#')[-1]
            require(target not in self.predecessors, 'Ambiguous predecessor '+target)
            self.predecessors[target] = len(self.rows)


def read(key, html):
    page = (Calendar('settled' if key == 'terms' else 'expiry') if key in ('terms','expiry')
            else WageTables(key == TOTALS))
    page.feed(html)
    page.close()
    stamp = re.search('Publication date: (' + DATE + ')', compact(' '.join(page.text)))
    require(stamp and page.rows and not page.in_table and '</html>' in html.lower(), 'Incomplete '+key)
    page.edition = iso(stamp[1])
    return page


def count(text):
    require(re.fullmatch(r'\d+|\d{1,3}(,\d{3})+', text), 'Invalid count '+text)
    return int(text.replace(',', ''))


def number(text):
    if text == '–':
        return None
    require(re.fullmatch(r'-?\d+(\.\d+)?', text), 'Invalid rate '+text)
    return float(text)


def period(day, key):
    d = date.fromisoformat(day)
    return f'{MONTHS[d.month-1]} {d.year}' if key == MONTH else f'Q{(d.month-1)//3+1} {d.year}'


def merge(pages):
    """Count every source independently before combining overlapping releases."""
    totals, years = {}, {}
    for label, _, row in pages[TOTALS].rows:
        sector = row[0]
        require((label, sector) not in totals, 'Duplicate aggregate')
        cells = [0 if x == '–' else count(x) for x in row[1:3]]
        totals[label, sector] = cells
        if re.fullmatch(r'\d{4}', label):
            years.setdefault(sector, {})[label] = dict(agreements=cells[0], employees=cells[1],
                                                      firstYear=number(row[4]), annual=number(row[5]))
    all_rows, coverage = {}, {}
    for source in (QUARTER, MONTH):
        page = pages[source]
        require(len(page.periods) == (4 if source == QUARTER else 12), 'Period coverage changed')
        seen, agreements, workers = set(), Counter(), Counter()
        for label, sector, row in page.rows:
            key = row[0]
            require(key not in seen and period(iso(row[6]), source) == label, 'Duplicate or misdated file '+key)
            require(sector != 'All industries' and sector in years, 'Unknown industry')
            seen.add(key)
            for group in [sector, 'All industries']:
                agreements[label, group] += 1
                workers[label, group] += count(row[5].split()[0])
            if key in all_rows:
                require(all_rows[key][:2] == (sector, row), 'Conflicting editions for '+key)
            all_rows[key] = sector, row, source
        for label in page.periods:
            for sector in years:
                require(totals.get((label, sector)) == [agreements[label,sector], workers[label,sector]],
                        'Summary disagreement in '+label+' / '+sector)
            coverage[label] = totals[label, 'All industries']
    return all_rows, years, coverage


def agreement(row, sector, source, terms, predecessors):
    key, employer, place, jurisdiction, union, work, settled, end, duration, annual, *rates, cola = row
    n, unit = work.split(' employees | ', 1)
    require(cola in ('With COLA', 'Without COLA'), 'Unknown COLA type')
    record = dict(id=key, employer=employer, location=place, jurisdiction=jurisdiction, union=union,
                  employees=count(n), unit=unit.replace(' | ', ' · '), industry=sector, settled=iso(settled),
                  expires=iso(end), months=number(duration), annual=number(annual),
                  increases=list(map(number, rates)), cola=cola=='With COLA', source=source)
    if key in terms:
        _, name, _, labour, jobs, when, term = terms[key]
        start, expiry = re.split(r'\s*[-–—]\s*', term)
        require((employer, union, work, settled, end) == (name, labour, jobs, when, expiry),
                'Mismatched settlement file '+key)
        record['start'] = iso(start)
        if key in predecessors:
            old, name, city, labour, jobs, region, expired = predecessors[key]
            # A federal link alone is insufficient if the occupations have changed.
            if ((employer, place, union, jurisdiction, unit) ==
                    (name, city, labour, region, jobs.partition(' | ')[2])):
                record['previous'] = dict(id=old.split()[0], expires=iso(expired))
    return record


def months(agreement):
    month = agreement['settled'][:7]
    return (str(int(month[:4])-1)+month[4:], month)


def validate(data):
    require(data['sources'] == URLS, 'Unexpected source')
    edition = date.fromisoformat(data['asOf'])
    seen, previous, coverage = set(), set(), {}
    year = str(edition.year)
    for row in data['records']:
        key = row['id']
        require(re.fullmatch(r'\d{5}-\d{2}',key) and key not in seen, 'Bad or duplicate ID')
        seen.add(key)
        require(row['employees'] >= 500 and row['months'] > 0 and row['industry'] in data['industries']
                and row['source'] in (MONTH, QUARTER) and date.fromisoformat(row['settled']) <= edition,
                'Invalid scope for '+key)
        require(len(row['increases']) == 3 and row['increases'][0] is not None
                and all(v is None or -100 <= v <= 100 for v in row['increases']+[row['annual']]),
                'Invalid wage data for '+key)
        expiry = date.fromisoformat(row['expires'])
        if 'start' in row:
            require(date.fromisoformat(row['start']) <= expiry, 'Reversed term')
        if 'previous' in row:
            old = row['previous']
            require(old['id'] not in previous and old['id'] != key
                    and date.fromisoformat(old['expires'])+timedelta(days=1) == date.fromisoformat(row['start']),
                    'Conflicting predecessor')
            previous.add(old['id'])
        require(all(0 < data['cpi'][m] < 1000 for m in months(row)), 'Invalid CPI')
        require(period(row['settled'], row['source']) in data['coverage'], 'Missing period')
        for source in (MONTH,QUARTER):
            label = period(row['settled'], source)
            if label in data['coverage']:
                sums = coverage.setdefault(label,[0,0])
                sums[0] += 1
                sums[1] += row['employees']
    require(coverage == data['coverage'] and len(coverage)==16, 'Snapshot disagrees with period totals')
    expected = {str(i) for i in range(edition.year-9, edition.year+1)}
    for sector, years in data['industries'].items():
        require(set(years) == expected, 'Industry coverage changed')
        rows = [r for r in data['records'] if r['settled'].startswith(year) and
                (sector=='All industries' or r['industry']==sector)]
        require((len(rows),sum(r['employees'] for r in rows)) ==
                (years[year]['agreements'], years[year]['employees']), 'Annual summary mismatch in '+sector)


def collect(inputs):
    pages = {key: read(key, inputs[key]) for key in URLS if key!='cpi'}
    require(len({p.edition for p in pages.values()}) == 1, 'Mixed publication dates')
    raw, industries, coverage = merge(pages)
    terms = {row[0].split()[0]:row for row in pages['terms'].rows}
    require(len(terms)==len(pages['terms'].rows), 'Duplicate term file')
    expiry = pages['expiry']
    prior = {key:expiry.rows[index] for key,index in expiry.predecessors.items()}
    rows = [agreement(row, sector, source, terms, prior) for sector,row,source in raw.values()]
    cpi = json.loads(inputs['cpi'])
    require((cpi['table'],cpi['unit'],cpi['adjustment'])==('18100004','2002=100','Not seasonally adjusted'),
            'Unexpected CPI definition')
    selected = {m:cpi['series']['Canada'][m]['value'] for r in rows for m in months(r)}
    data = dict(asOf=expiry.edition, sources=URLS, coverage=coverage, cpi=selected,
                industries=industries, records=sorted(rows, key=lambda r:(r['settled'],r['id']), reverse=True))
    validate(data)
    return data


def download(key, url):
    if key != 'cpi':
        return fetch(url)
    with urlopen(url, timeout=40) as response:
        text = response.read(6000001)
        require(response.geturl()==url and len(text)<=6000000, 'Unexpected CPI response')
        return text.decode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='Read saved pages named after their source keys')
    parser.add_argument('--publish', action='store_true', help='Replace the dated ledger after review')
    args = parser.parse_args()
    result = collect({k:(args.input/k).read_text('utf-8') if args.input else download(k,u)
                      for k,u in URLS.items()})
    rows = result['records']
    print(result['asOf'], len(rows), 'files,', sum('start' in r for r in rows), 'terms,',
          sum('previous' in r for r in rows), 'linked expiries')
    if args.publish:
        path = ROOT/'web/data/settlements.json'
        require(not path.exists() or json.loads(path.read_text())['asOf'] <= result['asOf'], 'Edition regressed')
        save(path, result)
