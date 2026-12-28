"""Render crawlable service information from the same inputs as the date checker."""
from datetime import datetime, timezone, date, timedelta
from email.utils import format_datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/Toronto")
from html import escape as e
import json
from history_view import render_history
from bargaining import render_ledger
from refresh import CHECKS
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

BASE = 'https://coolcode.ca/strikewatch/'
PAGES = {
    'history': ('history','Canadian strike history','Past Canadian strikes | Canada Post, airline and transit outcomes',
                'Explore past Canadian strikes from Canada Post and Air Canada to local buses. See what stopped, when service returned and what changed for workers.'),
    'porter': ('porter-airlines','Porter Airlines strike update','Porter Airlines pilot strike update, dates and flight status',
               'Porter and its pilots reached a tentative agreement on December 16. See what happens next and check your outbound and return flights.'),
    'canada-post': ('canada-post','Canada Post strike updates','Canada Post strike updates and mail delivery alerts',
                    'Check Canada Post union votes, rural post office updates and delivery alerts. See which agreements apply to CUPW mail carriers and CPAA postmasters.'),
    'westjet': ('westjet','WestJet labour updates','WestJet strike watch | Pilots and Encore flight attendants',
                'Follow separate WestJet pilot and WestJet Encore cabin crew negotiations. Check the operating airline on your ticket and see the latest dated notices.'),
    'federal-public-service': ('federal-public-service','Federal public service strike votes','Federal strike vote dates | PSAC, Treasury Board and CRA',
                'See the federal public service strike vote timeline, technical group mediation and separate CRA negotiations. Check who is involved and what changes for Canadians.')
}
GROUPS={'canada-post':['canada-post','cupw'],'westjet':['westjet','westjet-encore'],'federal-public-service':['federal-public-service','cra']}
STAGES={'notice':'Formal notice','vote':'Strike votes','talk':'Negotiations','renewal':'Contract dates','deal':'Deals & settlements'}

def stamp(s):
    return datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(timezone.utc)

def day(s):
    return date.fromisoformat(s).strftime('%b %-d, %Y')

def instant(s):
    return stamp(s).strftime('%b %-d, %Y at %H:%M UTC')

def link(label,url,css=''):
    parts=urlsplit(url)
    if parts.scheme!='https' or not parts.hostname or parts.username or any(ch.isspace() for ch in url):
        raise ValueError('Invalid source URL '+url)
    return f'<a class="{css}" href="{e(url)}" rel="noreferrer">{e(label)} <span aria-hidden="true">↗︎</span></a>'

def local(k):
    return './'+PAGES[k][0]+'/' if k in PAGES else '#'+k

def options(values, selected=None):
    return ''.join(f'<option value="{e(k)}"{" selected" if k==selected else ""}>{e(v)}</option>' for k,v in values)

def source_list(r):
    rows=[]
    for d,h,f,p,u in r['events']:
        rows.append(f'<li><time datetime="{d}">{day(d)}</time><div><strong>{e(h)}</strong><p>{e(f)}</p>{link(p,u)}</div></li>')
    return '<ol class="timeline">'+''.join(rows)+'</ol>'

def field(r,full=False):
    k=r['id']
    extra=f'<a class="more" href="{local(k)}">Full update →</a>' if k in PAGES and not full else ''
    reviewed=f'<p class="small">Reviewed {instant(r["reviewedAt"])}</p>' if r.get('reviewedAt') else ''
    info=f'''{reviewed}<p class="case-summary">{e(r["summary"])}</p><p class="action">{e(r["advice"])}</p>
    <div class="row">{link(*r["link"],"more")}{extra}</div>'''
    if full:
        return f'''<section class="card entry" id="{k}"><div class="row"><span class="badge {r['kind']}">{e(r['stage'])}</span><span>{e(r['unit'])}</span></div>
        <h2>{e(r['headline'])}</h2>{info}{source_list(r)}</section>'''
    title=r['name']
    return f'''<details class="entry" data-item data-stage="{r["kind"]}" data-sector="{e(r['category'])}" id="{k}">
      <summary><span class="who">{e(title)}<small>{e(r["region"])}</small></span>
      <span class="what"><span class="badge {r["kind"]}">{e(r["stage"])}</span><span class="itemhead">{e(r["headline"])}</span></span>
      <span class="toggle" aria-hidden="true"></span></summary>
      <div class="inside"><p class="label">{e(r["unit"])}</p><p class="impact"><strong>{e(r["impact"])}</strong></p>{info}
      <details class="evidence"><summary>Dates and sources</summary>{source_list(r)}</details><a class="small" href="#{k}">Link to this update</a></div>
    </details>'''

def verify(data):
    ids=set()
    for r in data['records']:
        ident=r['id']
        if ident in ids or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*',ident) or not r['events'] or r['kind'] not in STAGES:
            raise ValueError('Invalid record '+ident)
        ids.add(ident)
        for event in r['events']:
            if date.fromisoformat(event[0])>stamp(r.get('reviewedAt',data['reviewedAt'])).date():
                raise ValueError('Source date after review '+ident)
    pilot=next(item for item in data['records'] if item['id']=='porter')
    if pilot['kind']!='deal' or 'porterStart' in data or any(k=='porter' for _,k,_ in data['milestones']):
        raise ValueError('Review the Porter agreement briefing before adding a new action date')
    for d,k,txt in data['milestones']:
        if k not in ids or not txt: raise ValueError('Milestone needs a service and description')
        day(d)

def news(status,topic,review):
    rows=[]
    for head in status.get('headlines',[]):
        if topic and head['topic']!=topic:continue
        if head['url'] in [x[0] for x in rows]:continue
        when=stamp(head['publishedAt'])
        rows.append((head['url'],f'<li>{link(head["title"],head["url"])}<small>{e(head["source"])} · {instant(head["publishedAt"])}</small></li>'))
    if not rows:return ''
    return f'''<section class="card reports"><h2>Recent reports</h2><p class="note">Automatic headline matches from available feeds. Check the publication date and source. These links do not establish a cancellation or change the reviewed status.</p><ul>{''.join(x[1] for x in rows[:6])}</ul></section>'''

def pilot_review(data):
    pilot=next(item for item in data['records'] if item['id']=='porter')
    return pilot.get('reviewedAt',data['reviewedAt'])

def situation(data,status,now):
    review=stamp(pilot_review(data))
    porter=status.get("porter",{})
    state=porter.get('state')
    recent=any(h['topic']=='porter' and stamp(h['publishedAt'])>review for h in status.get('headlines',[]))
    checked=porter.get('checkedAt')
    fresh=checked and timedelta(0)<=now-stamp(checked)<timedelta(hours=3)
    if recent or state in ('changed','notice'):
        return 'review','A report or the union page needs review. Check the latest airline and union updates.'
    if now-review>timedelta(days=3):
        return 'review','Check for an update on the pilots’ vote before relying on this earlier report.'
    if state=='tentative' and fresh:
        return 'tentative','Union announcement checked '+instant(checked)+'.'
    return 'unavailable','The automatic check could not confirm the union page. See the dated reports.'

def spotlight(data,status,now,detail=False):
    state,msg=situation(data,status,now)
    probe=status.get('porter',{})
    if probe.get('state')=='unavailable' and probe.get('httpStatus')==403:
        blocked='The union site declined the automated check. The December 16 statements do not confirm a vote result.'
        msg=blocked if state=='unavailable' else blocked+' '+msg
    item=next(r for r in data['records'] if r['id']=='porter')
    review=pilot_review(data)
    fresh=next((h for h in sorted(status.get('headlines',[]),key=lambda r:r['publishedAt'],reverse=True)
        if h['topic']=='porter' and stamp(h['publishedAt'])>stamp(review)),None)
    report=''
    if fresh:
        report=f'<p class="checked"><strong>New since our review</strong> · {e(fresh["source"])} · {instant(fresh["publishedAt"])}<br>{link(fresh["title"],fresh["url"])}</p>'
    action=f'<a class="cta" href="{"#dates" if detail else "./porter-airlines/#dates"}">Check my dates →</a>'
    more=f'<a href="{"#timeline" if detail else "./porter-airlines/"}">{"Timeline and sources" if detail else "Full Porter update"} →</a>'
    badge='Walkout averted' if state=='tentative' else 'Check for changes'
    references=' · '.join(link(row[3],row[4]) for row in item['events'][:2])
    return f'''<section class="spotlight" data-review="{review}" data-state="{state}">
      <div class="topline"><span class="priority">{badge}</span> <span>Porter Airlines · Pilots</span></div>
      <h2>{e(item['headline'])}</h2><p>{e(item['summary'])}</p>{report}
      <div class="row actions">{action}{link(*item['link'])}{more}</div>
      <details><summary>What should I check before travelling?</summary>
      <p>{e(item['advice'])} Check your fare conditions before changing a ticket.</p></details>
      <p class="checked" id="porter-check">Reviewed {instant(review)} · {references}<br>{e(msg)} {link("Pilots’ union",CHECKS['porter'])}</p>
    </section>'''

def dates(data,now):
    today=now.astimezone(EASTERN).date()
    return f'''<section id="dates" class="card">
      <p class="label">Porter flights · Trip checklist</p><h2>When should I check my flight?</h2>
      <p>Choose your travel dates for a reminder of what to check on each leg. We use today’s date in Eastern time. Only your airline can confirm your flight.</p>
      <div class="controls"><label>Departure<input type="date" id="out" value="{today}" required></label>
      <label>Return (optional)<input type="date" id="back" value="{today+timedelta(days=3)}"></label></div>
      <div class="answers" id="trip" role="status" aria-live="polite"></div>
      <h3>Check airport conditions</h3><div class="airport"><label>Canadian airport<select id="airport">{options([(k,v+' · '+k[1:]) for k,v,t in data['airports']], 'CYYZ')}</select></label></div>
      <div class="row" id="pipes"></div>
      <p class="small">Choose a nearby airport to see weather and traffic. Some airports have no Porter flights. Conditions alone cannot tell you if a flight is cancelled.</p>
      </section>'''

def old_window(data):
    return f'''<details><summary>What did the original December 17 notice mean locally?</summary>
      <p>The December 16 deal averted this walkout. These historical times convert the approximate 7 pm Eastern threshold from the earlier notice. They do not predict flight changes.</p>
      <dl class="times">{''.join(f'<div><dt>{e(v)}</dt><dd>{t}</dd></div>' for k,v,t in data['airports'])}</dl>
      <p class="small"><a href="https://nrc.canada.ca/en/node/1325">Canadian time zones</a> · <a href="https://archive.news.gov.bc.ca/releases/news_releases_2024-2028/2026AG0013-000209.htm">BC’s year-round time</a></p></details>'''

def agenda(data,by,now):
    rows=[]
    for d,k,label in sorted(data['milestones']):
        if date.fromisoformat(d)<now.astimezone(EASTERN).date(): continue
        rows.append(f'<li><time datetime="{d}">{day(d)}</time><span><a href="{local(k)}">{e(by[k]["name"])}</a>{e(label)}</span></li>')
    if not rows:return ''
    return f'''<section class="card agenda" id="upcoming"><h2>Dates to watch</h2>
    <p class="note">Votes and talks can end in a deal. A contract expiry alone sets no strike date.</p>
    <ol>{''.join(rows[:4])}</ol><details><summary>More dates on the calendar</summary><ol>{''.join(rows[4:])}</ol></details></section>'''

def directory(by):
    sectors=sorted(set(r['category'] for r in by.values()))
    return f'''<section id="services" class="card directory">
    <div class="directory-title"><h2>Find a Canadian service</h2><button class="plain" id="reset">Clear filters</button></div>
    <div class="controls"><label>Service or location<input type="search" autocomplete="off" id="query" placeholder="Try Toronto, rail or PSAC"></label>
    <label>Sector<select id="sector"><option value="">All sectors</option>{options((v,v) for v in sectors)}</select></label>
    <label>Labour stage<select id="kind"><option value="">All stages</option>{options(STAGES.items())}</select></label></div>
    <details id="updates" open><summary><span id="count" role="status">{len(by)} updates</span></summary>
    <div class="list-tools"><p>Search by employer, province or union. Open a result for affected workers, practical steps and dated sources.</p>
    <button id="expand" aria-controls="list" hidden>Expand all</button></div>
    <div id="list">{''.join(field(r) for r in by.values())}</div>
    <p id="empty" hidden>No reviewed entry matches. Try a shorter name, clear the filters or <a href="#calendar">check the contract calendar</a>. Missing entries do not establish normal service.</p></details></section>'''

def calendar(table,status):
    edition=day(table['asOf'])
    rows=table['records']
    years=sorted({r['expires'][:4] for r in rows if r['expires']})
    categories=sorted({r['category'] for r in rows})
    if len({(r['file'],r['source']) for r in rows})!=len(rows):raise ValueError('Repeated calendar identifiers')
    records=[]
    for r in rows:
        url=table['sources'][r['source']]+(('#'+r['file']) if r['source']=='settled' else '')
        yr=(r['expires'] or 'first')[:4] if r['expires'] else 'first'
        records.append(f'''<li data-contract data-year="{e(yr)}" data-type="{e(r["category"])}">
        <div class="when">{day(r["expires"]) if r["expires"] else 'First agreement'}<small>{e(r["category"])}</small></div>
        <div><strong>{e(r["employer"])}</strong><small>{e(r["place"])} · {e(r["union"])}</small>
        <details><summary>Which workers?</summary><p>{e(r["unit"])} · {r["employees"]:,} employees in the record. Edition {day(r["edition"])}.</p></details></div>
        {link(r["file"],url,"file")}</li>''')
    note=' Latest download unavailable. Showing the last saved edition.' if status.get('calendar',{}).get('state')=='unavailable' else ''
    return f'''<section class="card" id="calendar"><p class="label">Looking further ahead</p>
    <h2>Canadian contract calendar through {years[-1]}</h2>
    <p>These are contract end dates and first agreements under negotiation. <strong>They do not predict strikes.</strong> Look up a workplace and its union to see when to check for new talks.</p>
    <div class="controls"><label>Employer, location or union<input type="search" autocomplete="off" id="employer" placeholder="Try Air Canada or nurses"></label>
    <label>Contract end<select id="year"><option value="">All years</option>{options([(v,v) for v in years]+[('first','First agreements')])}</select></label>
    <label>Sector<select id="type"><option value="">All sectors</option>{options((v,v) for v in categories)}</select></label></div>
    <div class="between"><span class="note" role="status" id="matches">{len(rows)} records</span><button id="clear" class="plain">Clear filters</button></div>
    <ul class="records">{''.join(records)}</ul>
    <div class="row"><button id="load" class="outline" hidden>Show more agreements</button><a href="./data/calendar.json" download>Download JSON</a></div>
    <p class="small">Adapted from Employment and Social Development Canada. Edition {edition}.{note} Selected services from <a href="https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/negotiations.html">major agreements</a>, covering groups of 100+ employees in federal jurisdiction or 500+ in provincial jurisdiction. File numbers link to the source tables. Smaller units may be absent. Place names identify bargaining records, not service boundaries.</p></section>'''

def tribunal(status):
    q=status.get('quebec',{})
    if not q.get('asOf') or not q.get('notices'):return ''
    rows=[]
    def localtime(row,key):
        when=row.get(key+'At')
        return stamp(when).astimezone(EASTERN).strftime('%b %-d, %Y at %-I:%M %p') if when else day(row[key])
    fallback='Latest check failed. Showing saved notices. ' if q.get('state')!='ok' else ''
    for row in q['notices']:
        end=localtime(row,'end') if row['end'] else 'no end listed'
        rows.append(f'<li>{link(row["organization"],row["url"])} · {localtime(row,"start")} – {end} · {e(str(row["case"]))}</li>')
    return f'''<section class="card"><h2>Québec essential service notices</h2>
    <p>{fallback}Times shown in Montréal local time. Selected cases from the labour tribunal, checked {instant(q["asOf"])}. Read each ruling for exact times, changes and services that continue. A notice does not establish an outage.</p><ul>{''.join(rows)}</ul></section>'''

def reminder():
    return '''<details class="reminder"><summary>Set a reminder to check again</summary>
    <p>Download a one-time calendar entry. Choose your own alert in your calendar app. This reminder does not update when bargaining changes.</p>
    <div class="row"><label>Reminder day<input type="date" id="reminder"></label><button id="save" class="outline">Save calendar file</button></div><p class="small" id="saved" role="status"></p></details>'''

def faq(pairs):
    return '<section class="card"><h2>Common questions</h2>'+''.join(f'<details class="question"><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q,a in pairs)+'</section>'

def detail(k,by,data,status,now):
    main=by[k]
    if k=='porter':
        return f'''{spotlight(data,status,now,True)}
        {dates(data,now)}
        <section class="card"><h2>Before you leave for the airport</h2>
        <ol class="steps"><li><strong>Check the operating airline.</strong> Each connection can have a different carrier. Look for “operated by” on your itinerary.</li>
        <li><strong>Check both flights.</strong> Look at your departure, return and any onward connections. Check again before heading to the airport.</li>
        <li><strong>Check your contact details.</strong> Confirm the email and phone number in your booking. Read the fare conditions and current airline options before cancelling a ticket yourself.</li></ol>
        <div class="row">{link('Porter travel advisories','https://www.flyporter.com/en-ca/travel-information/travel-alerts-and-advisories')}{link('My bookings','https://www.flyporter.com/en-ca/manage-flights/my-bookings/bookings')}{link('Porter delay FAQ','https://www.flyporter.com/en-ca/customer-service/faq/flight-delays')}</div>
        {reminder()}</section>
        {news(status,'porter',pilot_review(data))}
        <section class="card" id="timeline"><h2>Porter strike timeline</h2><p>There were 26 days between the opening of the pilot vote on November 18 and formal notice on December 14. Select an announcement to read the original source.</p>
        {old_window(data)}{source_list(main)}</section>'''+faq([
          ('Is Porter on strike?', 'The December 16 tentative agreement averted the threatened pilot walkout. Under the deal announced that day, members would vote on the proposed contract. Use the airline’s flight status page for your booking.'),
          ('Why do some reports say December 14?', 'Earlier union releases described December 14 as a possible date for taking the next step. The pilots served their 72-hour notice that evening, giving December 17 as the earliest reported start.'),
          ('What about my Christmas return flight?', 'Porter said it expected flights to operate as scheduled. Recheck each leg on the day of travel.'),
          ('Are Porter flight attendants included?', 'The agreement concerns pilots represented by ALPA. The federal register lists Porter flight attendants in a separate file. The pilot notice alone says nothing about action by cabin crew.')])+'''<a class="more" href="../?contract=Porter#calendar">Compare Porter’s two federal bargaining files →</a>'''
    names=GROUPS[k]
    questions={
       'canada-post': [('Did the December 16 vote set a Canada Post strike date?', 'No. December 16 was the ballot deadline for postmasters and assistants. CPAA announced the agreement passed on December 17. Letter carriers belong to a separate bargaining group.'),
                       ('How should I check a Christmas delivery?', 'Check the origin and destination on the Canada Post alerts page. Compare your parcel against your deadline in Parcel Bench and follow the tracking number with the carrier.')],
       'westjet':[('Are pilots and cabin crew negotiating together?', 'The WestJet pilot agreement is separate from cabin crew negotiations at WestJet Encore. Check which operator will fly each leg of your itinerary.'),
                  ('Does a December 31 expiry stop flights?', 'Contract expiry does not set a strike date. Check your flight status for actual changes and follow each group separately.')],
       'federal-public-service':[('Is January 22 a strike date?', 'It is the closing date for the Treasury Board vote. A mandate would allow the union to consider action. This vote does not set a date for shutting down services.'),
         ('What about taxes and benefits?', 'The CRA announcement is a separate process. Continue following official deadlines. Check the department handling your claim before changing an appointment or application.')]}
    pipes={'canada-post':('Check when a parcel could arrive','Parcel Bench compares service estimates against your own deadline. The labour vote is separate from the delivery estimate.', [('Christmas Eve deadline','/parcelbench/christmas/'),('Other delivery dates','/parcelbench/')]),
           'westjet':('Check an airport','Open recent observations at a selected airport. Weather reports cannot establish the cause of a delay.', [('Calgary','/flightweather/?airport=CYYC#workspace'),('Toronto','/flightweather/?airport=CYYZ#workspace'),('Vancouver','/flightweather/?airport=CYVR#workspace')]),
           'federal-public-service':('Check published processing times','Look at the agency’s own service target and the history of the processing estimate separately.', [('Processing History','/processinghistory/')])}
    heading,words,links=pipes[k]
    alert=''
    probe=status.get({'canada-post':'postmasters','westjet':'westjet'}.get(k,''),{})
    if probe.get('state') in ['changed','unavailable']:
        alert='<p class="noticebox">The latest automated check could not confirm the previous wording. Open the source for updates.</p>'
    return alert+''.join(field(by[i],True) for i in names)+f'''<section class="card"><h2>{heading}</h2><p>{words}</p><div class="row">{''.join(f'<a href="{u}">{l} →</a>' for l,u in links)}</div>{reminder()}</section>'''+news(status,{'federal-public-service':'public-services'}.get(k,k),data['reviewedAt'])+faq(questions[k])

def render_meta(body,route,data,pagekind):
    url=BASE+route
    porter=pagekind=='porter'
    img=BASE+('porter.png' if porter else 'strike-watch.png')
    alt='Porter Airlines strike updates · Check your travel dates' if porter else 'Strike Watch Canada · Flights, mail, transit and more'
    items=[{'@type':'ListItem','position':1,'name':'CoolCode','item':'https://coolcode.ca/'},
           {'@type':'ListItem','position':2,'name':'Strike Watch Canada','item':BASE}]
    if route:items.append({'@type':'ListItem','position':3,'name':PAGES[pagekind][1],'item':url})
    graph={'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':items}
    extra=f'''<script type="application/ld+json">{json.dumps(graph)}</script>
    <meta property="og:image" content="{img}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{alt}">
    <meta property="og:locale" content="en_CA"><meta property="og:site_name" content="CoolCode.ca"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{img}"><meta name="twitter:image:alt" content="{alt}">'''
    return body.replace('</head>',extra+'</head>')

def exports(stage,data,status,by):
    root=ET.Element('urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for route in ['']+[v[0]+'/' for v in PAGES.values()]:
        node=ET.SubElement(root,'url')
        ET.SubElement(node,'loc').text=BASE+route
    ET.ElementTree(root).write(stage/'sitemap.xml',encoding='utf-8',xml_declaration=True)
    feed=ET.Element('rss',version='2.0')
    chan=ET.SubElement(feed,'channel')
    def add(node,tag,value): ET.SubElement(node,tag).text=value
    add(chan,'title','Strike Watch Canada · Source updates')
    add(chan,'link',BASE)
    add(chan,'description','Canadian labour announcements and related headlines. Verify service changes with each operator.')
    items={}
    for r in by.values():
        for d,h,f,p,u in r['events']:
            items.setdefault(u,(d,r['name']+' · '+h,p,BASE+local(r['id']).removeprefix('./')))
    for h in status.get('headlines',[]):
        link(h['title'],h['url'])
        items.setdefault(h['url'],(h['publishedAt'],h['title'],h['source'],BASE))
    for u,(d,h,p,loc) in sorted(items.items(),key=lambda i:i[1][0],reverse=True)[:60]:
        it=ET.SubElement(chan,'item')
        add(it,'title',h)
        add(it,'link',u)
        add(it,'description',p+' · '+d[:10]+' · Review the service at '+loc)
        add(it,'guid',u)
        if len(d)>10:add(it,'pubDate',format_datetime(stamp(d)))
    ET.ElementTree(feed).write(stage/'updates.xml',encoding='utf-8',xml_declaration=True)

def dated_case(record,now):
    deadline=record.get('recheckAfter')
    if not deadline or now.astimezone(EASTERN).date()<=date.fromisoformat(deadline):
        return record
    return dict(record,stage='Earlier update',headline=f'The {day(deadline)} date has passed. Check for a newer announcement.',
                impact='Current service needs confirmation',summary='At the time of the announcement · '+record['summary'])

def publish(stage,template,tool,render):
    def read(file):return json.loads((stage/'data'/(file+'.json')).read_text())
    data,table,status=map(read,('watch','calendar','status'))
    verify(data)
    now=datetime.now(timezone.utc)
    by={r['id']:dated_case(r,now) for r in data['records']}
    review=data['reviewedAt']
    checked=status['checkedAt']
    exports(stage,data,status,by)
    for key in [None,*PAGES]:
        page_review=by.get(key,{}).get('reviewedAt',review)
        label='Latest case review' if key and page_review!=review else 'General review'
        timing=f'<div class="timing" data-checked="{e(checked)}"><span>{label} · {instant(page_review)}</span><span id="fresh">Automated source check · {instant(checked)}</span></div>'
        if now-stamp(page_review)>timedelta(days=3):
            timing+='<p class="noticebox">Some summaries need a new review. Check the dated announcements and operator links for changes.</p>'
        datasets=[]
        if key:
            slug,name,title,desc=PAGES[key]
            route=slug+'/'
            preset=dict(tool,title=name,description=desc,url=tool['url']+route)
            base='../'
            raw=re.sub('<title>.*?</title>',f'<title>{e(title)} · CoolCode</title>',template)
            if key=='history':
                body, records = render_history(read('history'), link, BASE)
                ledger, agreements = render_ledger(read('settlements'), BASE)
                body += ledger
                datasets.extend((records, agreements))
                raw=raw.replace('{{ASSET_PREFIX}}app.mjs','../history.mjs')
                raw=raw.replace('</head>', '<link rel="stylesheet" href="../history.css"><script type="module" src="../ledger.mjs"></script>\n</head>')
                raw=raw.replace('href="{{ASSET_PREFIX}}history/"','href="./" aria-current="page"')
                raw=raw.replace('Skip to the service updates','Skip to strike history')
                lead='See what stopped, how service returned and what changed for workers. <a href="#archive">Browse the cases ↓</a> · <a href="#bargaining">Look up wage settlements ↓</a>'
            else:
                body=timing+detail(key,by,data,status,now)
                lead=e(desc)
            body+='''<nav class="related" aria-label="Other watches"><a href="../#services">All Canadian service updates →</a><a href="../#calendar">Long-range contract calendar →</a></nav>'''
        else:
            route=''
            base='./'
            # The site places the rotating example beside its commitments.
            # Keep the service search before both on the directory page.
            raw=template.replace('{{COMMITMENTS}}', '')
            preset=tool
            lead='Check upcoming Canadian strikes, votes and service changes before you travel, mail a parcel or make an appointment.'
            body=timing+directory(by)+'<div class="leadgrid">'+spotlight(data,status,now)+agenda(data,by,now)+'</div>'
            body+='{{COMMITMENTS}}'
            body+=tribunal(status)+news(status,None,review)+calendar(table,status)
            body+='<p><a href="./history/#bargaining">What did workers negotiate? Look up wage settlements in the Bargaining Ledger →</a></p>'
            body+='''<section class="card" id="method"><h2>How to read Strike Watch</h2>
            <p><strong>Impact asks what could happen to people who rely on a service.</strong> We consider the number of routes or locations involved, how soon action could start, the time of year and how hard it would be to find another option. A local transit shutdown can be major for a commuter. Impact labels are editorial judgments, never probabilities.</p>
            <p><strong>The stage tells you what has actually happened.</strong> Negotiations, a vote and a formal notice are different steps. A deal can prevent a walkout. Service changes require evidence from the operator. We do not apply federal notice periods to every province.</p>
            <p>We review selected Canadian union, employer and tribunal notices. Automated checks look for changes to selected source pages and relevant headlines each hour. They can fail, miss updates or lag behind an announcement. The case summaries retain their own review date. Check local services directly before changing your plans.</p>
            <div class="row"><a href="https://www.canada.ca/en/employment-social-development/services/labour-relations/collective-bargaining.html">Federal bargaining process</a><a href="./data/status.json">Check results (JSON)</a><a href="./data/watch.json">Reviewed sources (JSON)</a></div></section>'''
            datasets=[{'@type':'Dataset','@id':BASE+'#contract-records','name':'Canadian service contract calendar','url':BASE+'#calendar',
                'description':f'{len(table["records"])} selected Canadian bargaining records including contract end dates and first agreements. Federal publication dated {table["asOf"]}.',
                'creator':{'@type':'Organization','name':'CoolCode.ca'},'isBasedOn':list(table['sources'].values()),
                'spatialCoverage':'Canada','distribution':{'@type':'DataDownload','contentUrl':BASE+'data/calendar.json','encodingFormat':'application/json'}}]
        raw=raw.replace('<!-- lead -->',lead).replace('<!-- body -->',body)
        out=render(raw,preset,base,datasets)
        folder=stage/route
        folder.mkdir(exist_ok=True)
        (folder/'index.html').write_text(render_meta(out,route,data,key),encoding='utf-8')
