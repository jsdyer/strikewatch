import {matches} from './model.mjs';

const id = x => document.getElementById(x);
const node = (tag, value) => {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  return element;
};
const link = (title, href) => {
  const a = node('a', title);
  a.href = href;
  return a;
};
const count = n => n.toLocaleString('en-CA');
const day = d => new Date(d+'T00:00:00Z').toLocaleDateString('en-US',
  {month:'short', day:'numeric', year:'numeric', timeZone:'UTC'});
const rate = n => n === null ? 'Unlisted' : n.toFixed(1)+'%';
const {records, sources, cpi, industries, asOf} = JSON.parse(id('ledger-data').textContent);
const byFile = new Map(records.map(r => [r.id, r]));
const search = id('deal-search');
const industry = id('deal-industry');
const prior = id('deal-previous');
const choice = id('deal-select');
const sector = id('sector-select');
for (const name of Object.keys(industries)) {
  if (records.some(r => r.industry === name)) industry.add(new Option(name, name));
  sector.add(new Option(name, name));
}

function dates(r) {
  const list = node('dl');
  const add = (title, value) => list.append(node('dt', title), node('dd', value));
  if (r.previous) add('Previous expiry', day(r.previous.expires));
  add('Settled', day(r.settled));
  add('Length', r.months+' months');
  if (r.start) add('Effective from', day(r.start));
  add('Contract end', day(r.expires));
  id('deal-dates').replaceChildren(list);
  const note = id('deal-timing');
  let explain = 'The dates alone cannot tell us whether service stopped.';
  note.hidden = false;
  if (r.previous) {
    const days = (Date.parse(r.settled) - Date.parse(r.previous.expires)) / 86400000;
    const distance = Math.abs(days)+(Math.abs(days) === 1 ? ' day' : ' days');
    note.textContent = days === 0 ? 'Settled on the previous expiry date.' :
      'Settled '+distance+(days > 0 ? ' after' : ' before')+' the previous contract expired.';
    explain = 'This compares two dates. A service interruption would need separate evidence.';
  } else if (r.settled > r.expires) {
    note.textContent = 'The settlement covered a period that had already ended.';
  } else if (r.start && r.start < r.settled) {
    note.textContent = 'The agreement covers time before the settlement date.';
  } else {
    note.hidden = true;
  }
  id('deal-explain').textContent = explain;
}

function pay(r) {
  id('deal-annual').textContent = rate(r.annual);
  const ceiling = Math.max(1, ...r.increases.map(Math.abs));
  id('deal-raises').replaceChildren(...r.increases.map((n, i) => {
    const item = node('li');
    const track = node('span');
    const bar = node('i');
    bar.style.width = (Math.abs(n || 0) / ceiling * 100)+'%';
    track.append(bar);
    item.append(node('span',['First','Second','Third'][i]+' increase'),track,node('b',rate(n)));
    return item;
  }));
  id('deal-cola').textContent = r.cola ?
    'A cost-of-living allowance applies. The annual figure can include estimated payments.' :
    'The table lists no cost-of-living allowance for this agreement.';
  const to = r.settled.slice(0,7);
  const from = (Number(to.slice(0,4))-1)+to.slice(4);
  const change = 100 * (cpi[to] / cpi[from] - 1);
  const label = m => new Date(m+'-01T00:00:00Z').toLocaleDateString('en-US',
    {month:'short',year:'numeric',timeZone:'UTC'});
  id('deal-cpi').textContent = 'Canadian inflation was '+rate(change)+' from '+label(from)+' to '+label(to)+'.';
  id('deal-wage').href = 'https://coolcode.ca/wagewindow/?'+new URLSearchParams({cpi:'Canada',from,to})+'#raise-form';
}

function show() {
  const r = byFile.get(choice.value);
  id('deal-type').textContent = r.industry+' · File '+r.id;
  id('deal-name').textContent = r.employer;
  id('deal-unit').textContent = r.unit+' · '+count(r.employees)+' employees';
  id('deal-union').textContent = r.union+' · '+r.location;
  dates(r);
  pay(r);
  const links = id('deal-links');
  links.replaceChildren(link('Link to this agreement','#deal-'+r.id), link('All filters ↑','#bargaining'));
  if (r.id === '13008-10') links.append(link('Read the 2025 strike case ↑','#air-canada-2025'));
  const foot = id('deal-sources');
  foot.replaceChildren(node('strong','Verify this file'), link('Wages · '+r.id, sources[r.source]+'#:~:text='+r.id));
  if (r.start) foot.append(link('Contract dates', sources.terms+'#'+r.id));
  if (r.previous) foot.append(link('Previous expiry · '+r.previous.id, sources.expiry+'#:~:text='+r.previous.id));
}

function filter(preferred = choice.value) {
  const results = records.filter(r =>
    (!industry.value || r.industry === industry.value) && (!prior.value || r.previous) &&
    matches([r.id,r.employer,r.location,r.unit,r.jurisdiction,r.union,r.settled,
      r.union.includes('Canadian Union of Public Employees') ? 'CUPE' : '',
      r.union.includes('Canadian Union of Postal Workers') ? 'CUPW' : ''].join(' '), search.value));
  id('deal-count').textContent = results.length ?
    results.length+' of '+records.length+' agreements · newest first' :
    'No agreements match. Try a broader search or clear the filters.';
  choice.replaceChildren(...results.map(r => new Option(r.employer+' · '+r.unit+' · '+r.id, r.id)));
  if (results.some(r => r.id === preferred)) choice.value = preferred;
  id('deal-result').hidden = !results.length;
  id('sector-follow').hidden = !results.length;
  if (results.length) show();
}

function compare() {
  const values = industries[sector.value];
  const table = node('table');
  table.append(node('caption',sector.value+' · year settled'));
  const head = table.createTHead().insertRow();
  for (const title of ['Year','Deals','First year','Annual']) {
    const th = node('th', title);
    th.scope = 'col';
    head.append(th);
  }
  const body = table.createTBody();
  const max = Math.max(1,...Object.values(industries).flatMap(years =>
    Object.values(years).flatMap(r => [r.annual,r.firstYear])));
  for (const year of Object.keys(values).sort().reverse()) {
    const summary = values[year];
    const row = body.insertRow();
    const th = node('th', year+(year === asOf.slice(0,4) ? '*' : ''));
    th.scope = 'row';
    row.append(th,node('td',count(summary.agreements)));
    for (const value of [summary.firstYear,summary.annual]) {
      const td = node('td',rate(value));
      td.style.setProperty('--bar',(Math.max(0,value || 0)/max*100)+'%');
      row.append(td);
    }
  }
  id('sector-table').replaceChildren(table);
}

function clear(file) {
  search.value = industry.value = prior.value = '';
  filter(file);
}
function openFile() {
  const file = location.hash.slice(6);
  if (!location.hash.startsWith('#deal-')) return;
  if (byFile.has(file)) clear(file);
  else {
    clear('');
    id('deal-count').textContent = 'This file is outside the current edition. Choose another agreement below.';
  }
  id('deal-result').scrollIntoView();
  choice.focus({preventScroll:true});
}
function releaseLink() {
  if (location.hash.startsWith('#deal-')) history.replaceState(null,'','#bargaining');
}
for (const input of [search, industry, prior]) {
  input.addEventListener(input === search ? 'input' : 'change', () => { releaseLink(); filter(); });
}
choice.addEventListener('change', () => { releaseLink(); show(); });
id('deal-reset').addEventListener('click', () => { releaseLink(); clear('00506-15'); search.focus(); });
sector.addEventListener('change',compare);
id('sector-follow').addEventListener('click', () => {
  sector.value = byFile.get(choice.value).industry;
  compare();
});
window.addEventListener('hashchange',openFile);
id('ledger-tools').hidden = false;
id('deal-filters').open = !matchMedia('(max-width:760px)').matches;
clear('00506-15');
compare();
openFile();
