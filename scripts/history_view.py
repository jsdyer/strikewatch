"""Independent, reviewed histories. No inference from the live watch or its refresh time."""
from collections import Counter
from datetime import date, timedelta
from html import escape as esc
import re
from urllib.parse import urlsplit


FIELDS = ('name', 'category', 'place', 'label', 'milestone', 'title', 'disruption',
          'return', 'outcome', 'takeaway')


def validate(archive):
    reviewed = date.fromisoformat(archive['reviewed'])
    seen = set()
    if not archive['cases']:
        raise ValueError('An archive needs at least one case')
    for row in archive['cases']:
        slug = row['id']
        if slug in seen or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*-\d{4}', slug):
            raise ValueError('Invalid or duplicate history ID ' + slug)
        seen.add(slug)
        if not all(isinstance(row.get(k), str) and row[k].strip() for k in FIELDS):
            raise ValueError('Missing history text for ' + slug)
        start, end = map(date.fromisoformat, (row['start'], row['end']))
        if not start <= end <= reviewed or not slug.endswith(str(start.year)):
            raise ValueError('Check event dates for ' + slug)
        sources = set()
        for label, url in row['sources']:
            address = urlsplit(url)
            if (not label.strip() or address.scheme != 'https' or not address.hostname
                    or address.username is not None or re.search(r'[\s<>\\]', url)):
                raise ValueError('Invalid history source ' + slug)
            sources.add(url)
        if len(sources) < 2:
            raise ValueError('Cite two distinct sources for ' + slug)
        if 'chart' in row:
            plot = row['chart']
            counts = plot['counts']
            first = date.fromisoformat(plot['first'])
            if (plot['source'] not in sources or not all(type(n) is int and n >= 0 for n in counts)
                    or sum(counts) != plot['total'] or not counts or not max(counts)
                    or not first <= start <= end < first + timedelta(days=len(counts)-1)
                    or not end <= date.fromisoformat(plot['asOf']) <= reviewed):
                raise ValueError('Check original cancellation table for ' + slug)


def fmt(iso):
    return f'<time datetime="{iso}">{date.fromisoformat(iso).strftime("%b %-d, %Y")}</time>'


def chart(case, link):
    data = case['chart']
    first = date.fromisoformat(data['first'])
    end = date.fromisoformat(case['end'])
    rows = [(first + timedelta(days=i), count) for i, count in enumerate(data['counts'])]
    later = sum(count for when, count in rows if when > end)
    bars = []
    for when, count in rows:
        style = 'later' if when > end else 'prior'
        bars.append(f'<li class="{style}"><div><span style="height:{count/max(data["counts"]):.2%}"><b>{count}</b></span></div>'
                    f'<time datetime="{when}">{when.strftime("%b")} <span>{when.day}</span></time></li>')
    return f'''<section class="recovery" aria-labelledby="recovery-title">
    <p class="label">WestJet · Canada Day weekend {end.year}</p>
    <h2 id="recovery-title">The strike ended. Cancellations continued.</h2>
    <p>Mechanics ended their strike late on {end.strftime("%B %-d")}. Of the {data['total']:,} flights WestJet listed as cancelled, <strong>{later:,} were due to fly on later dates.</strong></p>
    <figure><figcaption>Cancelled flights by scheduled departure date</figcaption>
    <ol class="bars">{''.join(bars)}</ol>
    <div class="key"><span>Through {end.strftime("%B %-d")}</span><span>After the strike</span></div></figure>
    <div class="row"><a href="#{case['id']}">How WestJet recovered →</a>
    {link('WestJet’s '+date.fromisoformat(data['asOf']).strftime('%B %-d')+' figures',data['source'])}</div>
    </section>'''


def examples(by_id, link):
    # These are three specific sourced findings, not estimates applied to other strikes.
    return f'''<div class="history-lead">
      {chart(by_id['westjet-2024'], link)}
      <section class="card restarts"><h2>When did service return?</h2>
        <a href="#fraser-valley-2023"><span class="label">Fraser Valley buses · 2023</span>
        <strong>16 days after the vote</strong>
        <span>Workers voted July&nbsp;21. Crews checked over 100 buses before service resumed August&nbsp;6.</span>
        <b>Read the bus story →</b></a>
        <a href="#canada-post-2024"><span class="label">Canada Post · 2024</span>
        <strong>Mail moved before Christmas</strong>
        <span>Operations restarted December 17. On-time guarantees for new domestic parcels only returned January 6.</span>
        <b>Read the postal story →</b></a>
      </section>
    </div>'''


def story(row, link, related):
    slug = row['id']
    route = {
        'Canada Post':('Canada Post','canada-post'),
        'WestJet':('WestJet','westjet'),
        'Porter ground services':('Porter Airlines','porter-airlines'),
        'Federal public service':('Federal workers','federal-public-service'),
    }.get(row['name'])
    current = f'<a href="../{route[1]}/">{route[0]} today →</a>' if route else ''
    if slug == 'air-canada-2025':
        current += '<a href="#deal-13008-10">See the flight attendants’ wage settlement →</a>'
    follow = ''
    if related:
        follow = (f'<a class="compare" href="#{related["id"]}">Compare with {esc(related["name"])} '
                  f'({related["start"][:4]}) →<span>{esc(related["title"])}</span></a>')
    ref = ''.join(f'<li>{link(label, url)}</li>' for label, url in row['sources'])
    x = {k: esc(row[k]) for k in FIELDS}
    return f'''<details class="past-case" id="{slug}" data-category="{x['category']}">
      <summary><span class="case-year">{row['start'][:4]}</span>
        <span class="case-name"><strong>{x['name']}</strong><small>{x['label']}</small></span>
        <span class="case-result">{x['title']}</span><span class="toggle" aria-hidden="true"></span>
      </summary>
      <div class="case-body">
        <div class="facts">
          <p class="label">{x['category']} · {x['place']}</p>
          <dl class="decisions">
            <dt>Main walkout began {fmt(row['start'])}</dt><dd>{x['disruption']}</dd>
            <dt>{x['milestone']} {fmt(row['end'])}</dt><dd>{x['return']}</dd>
            <dt>What changed</dt><dd>{x['outcome']}</dd>
          </dl>
          {follow}
        </div>
        <aside><p class="lesson">{x['takeaway']}</p>
          <h3>Sources</h3><ul>{ref}</ul>
          <div class="row"><a class="story-link" href="#{slug}">Link to this case</a>{current}</div>
        </aside>
      </div></details>'''


def render_history(archive, link, base):
    validate(archive)
    rows = sorted(archive['cases'], key=lambda row: row['start'], reverse=True)
    categories = Counter(r['category'] for r in rows)
    chips = ''.join(f'<button type="button" data-group="{esc(name)}" aria-pressed="false">{esc(name)} <span>{categories[name]}</span></button>'
                    for name in sorted(categories))
    n = len(rows)
    by_id = {r['id']:r for r in rows}
    related = archive.get('related', {})
    for origin, target in related.items():
        if origin not in by_id or target not in by_id or target == origin:
            raise ValueError('Broken case comparison for ' + origin)
    for key in ('westjet-2024','fraser-valley-2023','canada-post-2024'):
        if key not in by_id:
            raise ValueError('Update featured cases when removing ' + key)
    content = examples(by_id, link)
    content += f'''<section class="card archive" id="archive" aria-labelledby="archive-heading">
      <div class="between"><h2 id="archive-heading">Explore {n} strikes</h2>
      <span class="note">Selected cases · {rows[-1]['start'][:4]}–{rows[0]['start'][:4]}</span></div>
      <p>Open a case for the events, the outcome and the sources. You can keep several open.</p>
      <div id="history-tools" hidden>
        <div class="controls">
          <label>Service, city, year or keyword<input type="search" id="past-search" placeholder="Try Canada Post, Vancouver or 2024" autocomplete="off"></label>
          <label>Order<select id="past-order"><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
        </div>
        <div class="groups" role="group" aria-label="Filter by service">
         <button type="button" data-group="" aria-pressed="true">All <span>{n}</span></button>{chips}
        </div>
        <div class="between"><span id="past-count" class="note" role="status"></span>
        <button type="button" class="plain" id="past-reset">Clear filters</button></div>
      </div>
      <p id="past-empty" hidden>No cases match. Try a broader search or clear the filters.</p>
      <div id="past-list">{''.join(story(r, link, by_id.get(related.get(r['id']))) for r in rows)}</div>
      <div class="between"><a href="#archive">Back to the list ↑</a><a href="../">Current strike watch →</a></div>
    </section>
    <section class="card archive-notes"><h2>How we chose these cases</h2>
      <p>This Canadian selection covers large public disruptions and turning points in working conditions. We include strikes that affected only part of a service. We leave out threatened walkouts that never began.</p>
      <p>The year marks the main walkout. Each case labels the next milestone separately. Rotating action, phased restarts and school holidays make the gap between dates a poor measure of days without service.</p>
      <p class="note">Reviewed {fmt(archive['reviewed'])} · <a href="../data/history.json" download>Download the cases and sources (JSON)</a></p>
    </section>'''
    dataset = {'@type':'Dataset', '@id':base+'history/#cases', 'name':'Selected Canadian strikes and their outcomes',
               'description':f'{n} reviewed accounts of Canadian strikes with service milestones, agreements and sources.',
               'url':base+'history/', 'dateModified':archive['reviewed'], 'spatialCoverage':'Canada',
               'creator':{'@type':'Organization','name':'CoolCode.ca'},
               'distribution':{'@type':'DataDownload','contentUrl':base+'data/history.json','encodingFormat':'application/json'}}
    return content, dataset
