"""Render crawlable service information from the same inputs as the date checker."""
from datetime import datetime, timezone, date, timedelta
from email.utils import format_datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/Toronto")
from html import escape as e
import json
from history_view import render_history
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

BASE = 'https://coolcode.ca/strikewatch/'
PAGES = {
    'history': ('history','Canadian strike history','Past Canadian strikes | Canada Post, airline and transit outcomes',
                'Explore past Canadian strikes from Canada Post and Air Canada to local buses. See what stopped, when service returned and what changed for workers.'),
    'porter': ('porter-airlines','Porter Airlines strike update','Porter Airlines pilot strike update, dates and flight status',
               'When could Porter pilots strike? Check the notice time in Canada, compare outbound and return dates, and open Porter’s flight status and booking pages.'),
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
    info=f'''<p class="case-summary">{e(r["summary"])}</p><p class="action">{e(r["advice"])}</p>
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
            if date.fromisoformat(event[0])>stamp(data['reviewedAt']).date():
                raise ValueError('Source date after review '+ident)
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

def situation(data,status,now):
    review=stamp(data["reviewedAt"])
    porter=status.get("porter",{})
    state=porter.get('state')
    recent=any(h['topic']=='porter' and stamp(h['publishedAt'])>review for h in status.get('headlines',[]))
    reached=now>=stamp(data['porterStart'])
    checked=porter.get('checkedAt')
    fresh=checked and now-stamp(checked)<timedelta(hours=3)
    if reached or state=='changed' or recent or now-review>timedelta(days=3):
        return 'review',('The announced time has passed. Check whether the strike took place and how flights are running.' if reached else
            'A newer report or a change needs review. Check Porter and the pilots’ union for the latest status.' if recent or state=='changed' else
            'This dated update needs a fresh review. Check Porter before relying on it.')
    if state=='notice' and fresh:
        return 'notice', 'Automated check found the notice on the union page on '+instant(checked)+'.'
    return 'unavailable','The hourly check couldn’t read the union notice. See the dated sources below.'

def spotlight(data,status,now,detail=False):
    state,msg=situation(data,status,now)
    item=next(r for r in data['records'] if r['id']=='porter')
    fresh=next((h for h in sorted(status.get('headlines',[]),key=lambda r:r['publishedAt'],reverse=True)
        if h['topic']=='porter' and stamp(h['publishedAt'])>stamp(data['reviewedAt'])),None)
    report=''
    if fresh:
        report=f'<p class="checked"><strong>New since our review</strong> · {e(fresh["source"])} · {instant(fresh["publishedAt"])}<br>{link(fresh["title"],fresh["url"])}</p>'
    if state=='review':
        badge='Check for changes'
        heading='Check the latest Porter flight information'
        words='The December 14 pilot notice identified December 17 around 7 pm Eastern as the earliest possible start. Check for a new agreement or flight changes before using those dates.'
    else:
        badge='Major potential impact'
        heading='Porter pilots could strike as early as December 17'
        words='The pilots gave 72 hours’ notice on December 14. The earliest reported start is Thursday, December 17, around <strong>7 pm Eastern</strong>. Porter said it expected no disruption. A deal could still avert a strike.'
    action=f'<a class="cta" href="{"#dates" if detail else "./porter-airlines/#dates"}">Check my dates →</a>'
    more=f'<a href="{"#timeline" if detail else "./porter-airlines/"}">{"Timeline and sources" if detail else "Full Porter update"} →</a>'
    return f'''<section class="spotlight" data-porterstamp="{data['porterStart']}" data-review="{data['reviewedAt']}" data-state="{state}">
      <div class="topline"><span class="priority">{badge}</span> <span>Porter Airlines · Pilot notice</span></div>
      <h2>{heading}</h2><p>{words}</p>{report}
      <div class="row actions">{action}{link(*item['link'])}{more}</div>
      <details><summary>Why this matters for Christmas travel</summary>
      <p>A pilot walkout could interrupt many flights during a busy week when replacement seats are hard to find. Connections and the journey home matter, even if you leave earlier. This is our assessment of the possible impact. The notice cannot tell you whether your flight is cancelled.</p></details>
      <p class="checked" id="porter-check">{e(msg)} {link("Pilots’ union","https://poe.alpa.org/conciliation")} · {link("Dec 15 report","https://apnews.com/article/1c9c40021f25c6c32220102799605dd7")}</p>
    </section>'''

def dates(data):
    return f'''<section id="dates" class="card">
      <p class="label">Porter flights · December 2026 notice</p><h2>Does the timing affect my trip?</h2>
      <p>Choose each flight’s calendar date. Check the airline for schedule changes even before the possible start.</p>
      <div class="controls"><label>Departure<input type="date" id="out" value="2026-12-16" required></label>
      <label>Return (optional)<input type="date" id="back" value="2026-12-20"></label></div>
      <div class="answers" id="trip" role="status" aria-live="polite"></div>
      <h3>What time is that near me?</h3><div class="airport"><label>Canadian airport<select id="airport">{options([(k,v+' · '+k[1:]) for k,v,t in data['airports']], 'CYYZ')}</select></label>
      <p class="local" id="local" aria-live="polite"></p></div>
      <p class="small">Choose a nearby airport to see the time, whether or not Porter flies there. The <a href="https://nrc.canada.ca/en/node/1325">December 17 local times</a> use the reported 7 pm Eastern threshold (midnight UTC on December 18). Vancouver uses <a href="https://archive.news.gov.bc.ca/releases/news_releases_2024-2028/2026AG0013-000209.htm">BC’s year-round time</a>. Check your own flight with the airline.</p>
      <div class="row" id="pipes"></div>
      <details><summary>Show all local times</summary><dl class="times">{''.join(f'<div><dt>{e(v)}</dt><dd>{t}</dd></div>' for k,v,t in data['airports'])}</dl></details>
      </section>'''

def agenda(data,by,now):
    rows=[]
    for d,k,label in sorted(data['milestones']):
        if date.fromisoformat(d)<now.astimezone(EASTERN).date(): continue
        if k=="porter" and now>=stamp(data["porterStart"]): continue
        rows.append(f'<li><time datetime="{d}">{day(d)}</time><span><a href="{local(k)}">{e(by[k]["name"])}</a>{e(label)}</span></li>')
    if not rows:return ''
    return f'''<section class="card agenda" id="upcoming"><h2>Dates to watch</h2>
    <p class="note">Votes and talks can end in a deal. A contract expiry alone sets no strike date.</p>
    <ol>{''.join(rows[:4])}</ol><details><summary>More dates on the calendar</summary><ol>{''.join(rows[4:])}</ol></details></section>'''

def directory(by):
    sectors=sorted(set(r['category'] for r in by.values()))
    return f'''<section id="services" class="card directory"><h2>Find a Canadian service</h2>
    <p>Search by employer, province or union. Open a result for affected workers, practical steps and dated sources.</p>
    <div class="controls"><label>Service or location<input type="search" autocomplete="off" id="query" placeholder="Try Toronto, rail or PSAC"></label>
    <label>Sector<select id="sector"><option value="">All sectors</option>{options((v,v) for v in sectors)}</select></label>
    <label>Labour stage<select id="kind"><option value="">All stages</option>{options(STAGES.items())}</select></label></div>
    <div class="between"><span id="count" class="note" role="status">{len(by)} updates</span><button class="plain" id="reset">Clear filters</button></div>
    <div id="list">{''.join(field(r) for r in by.values())}</div>
    <p id="empty" hidden>No reviewed entry matches. Try a shorter name, clear the filters or <a href="#calendar">check the contract calendar</a>. Missing entries do not establish normal service.</p></section>'''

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
        {dates(data)}
        <section class="card"><h2>Before you leave for the airport</h2>
        <ol class="steps"><li><strong>Check the operating airline.</strong> Each connection can have a different carrier. Look for “operated by” on your itinerary.</li>
        <li><strong>Check both flights.</strong> Look at your departure, return and any onward connections. Schedules could change before a walkout.</li>
        <li><strong>Check your contact details.</strong> Confirm the email and phone number in your booking. Read the fare conditions and current airline options before cancelling a ticket yourself.</li></ol>
        <div class="row">{link('Porter travel advisories','https://www.flyporter.com/en-ca/travel-information/travel-alerts-and-advisories')}{link('My bookings','https://www.flyporter.com/en-ca/manage-flights/my-bookings/bookings')}{link('Porter delay FAQ','https://www.flyporter.com/en-ca/customer-service/faq/flight-delays')}</div>
        {reminder()}</section>
        {news(status,'porter',data['reviewedAt'])}
        <section class="card" id="timeline"><h2>Porter strike timeline</h2><p>There were 26 days between the opening of the pilot vote on November 18 and formal notice on December 14. Select an announcement to read the original source.</p>
        {source_list(main)}</section>'''+faq([
          ('Is Porter on strike?', 'At the December 15 review, pilots had served notice and Porter said it expected flights to continue. A notice does not establish that a walkout has started. Check the current airline update above.'),
          ('Why do some reports say December 14?', 'Earlier union releases described December 14 as a possible date for taking the next step. The pilots served their 72-hour notice that evening, giving December 17 as the earliest reported start.'),
          ('Does the notice cover my Christmas return flight?', 'The notice gives no end date. You cannot conclude that a particular return flight will change. Save a reminder to recheck it before travelling.'),
          ('Are Porter flight attendants included?', 'This notice concerns pilots represented by ALPA. The federal register lists Porter flight attendants in a separate file. The pilot notice alone says nothing about action by cabin crew.')])+'''<a class="more" href="../?contract=Porter#calendar">Compare Porter’s two federal bargaining files →</a>'''
    names=GROUPS[k]
    questions={
       'canada-post': [('Is December 16 a Canada Post strike deadline?', 'No. The December 3 update is about a vote on accepting an agreement for postmasters and assistants. It gives no deadline for stopping mail.'),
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
    if k=='canada-post' and now.astimezone(EASTERN).date()>date(2026,12,16):
        alert='<p class="noticebox">The announced vote deadline has passed. Check CPAA for the result before relying on the earlier announcement.</p>'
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
    if situation(data,status,now)[0]=='review':
        by['porter']=dict(by['porter'],headline='The December 14 notice named December 17 as the earliest possible start. Check for changes.',
            stage='Check for updates',impact='Earlier notice · Recheck flights',
            summary='The earlier notice alone cannot confirm the current status of your flight.')
    review=data['reviewedAt']
    checked=status['checkedAt']
    timing=f'<div class="timing" data-checked="{e(checked)}"><span>Editorial review · {instant(review)}</span><span id="fresh">Automated source check · {instant(checked)}</span></div>'
    if now-stamp(review)>timedelta(days=3):
        timing+='<p class="noticebox">These summaries need a new review. Check the latest dated announcements and operator links for changes.</p>'
    exports(stage,data,status,by)
    for key in [None,*PAGES]:
        datasets=[]
        if key:
            slug,name,title,desc=PAGES[key]
            route=slug+'/'
            preset=dict(tool,title=name,description=desc,url=tool['url']+route)
            base='../'
            raw=re.sub('<title>.*?</title>',f'<title>{e(title)} · CoolCode</title>',template)
            if key=='history':
                body, records = render_history(read('history'), link, BASE)
                datasets.append(records)
                raw=raw.replace('{{ASSET_PREFIX}}app.mjs','../history.mjs')
                raw=raw.replace('</head>', '<link rel="stylesheet" href="../history.css">\n</head>')
                raw=raw.replace('href="{{ASSET_PREFIX}}history/"','href="./" aria-current="page"')
                raw=raw.replace('Skip to the service updates','Skip to strike history')
                lead='See what stopped, how service returned and what changed for workers. <a href="#archive">Browse the cases ↓</a>'
            else:
                body=timing+detail(key,by,data,status,now)
                lead=e(desc)
            body+='''<nav class="related" aria-label="Other watches"><a href="../#services">All Canadian service updates →</a><a href="../#calendar">Long-range contract calendar →</a></nav>'''
        else:
            route=''
            base='./'
            raw=template
            preset=tool
            lead='Check upcoming Canadian strikes, votes and service changes before you travel, mail a parcel or make an appointment.'
            body=timing+'<div class="leadgrid">'+spotlight(data,status,now)+agenda(data,by,now)+'</div>'
            body+=directory(by)+tribunal(status)+news(status,None,review)+calendar(table,status)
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
