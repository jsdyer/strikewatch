import {dateKey,valid,trip,matches,ics} from './model.mjs';
const id=k=>document.getElementById(k);
function node(tag,text){const t=document.createElement(tag);if(text)t.textContent=text;return t}
function jump(){
  const part=location.hash.slice(1);
  const entry=id(part);
  if(!entry?.hasAttribute('data-item'))return;
  if(entry.hidden)id('reset').click();
  entry.open=true;
  entry.scrollIntoView({block:'start'});
}
function filter({list,fields,outputs,reset,attrs,count,more}){
  const items=[...document.querySelectorAll(list)].map(row=>[row,row.textContent+' '+(row.dataset.sector||'')+' '+row.id]);
  let limit=more?12:Infinity;
  function render(){
    const [q,a,b]=fields.map(f=>id(f).value);
    let n=0;
    for(const [row,text] of items){
      const ok=(!a||a===row.dataset[attrs[0]])&&(!b||b===row.dataset[attrs[1]])&&matches(text,q);
      if(ok)n++;
      row.hidden=!ok||n>limit;
    }
    id(count).textContent=n===0?'No matches':(n>limit?'Showing '+limit+' of ':'')+n+' '+outputs[n===1?0:1];
    if(more)id(more).hidden=n<=limit;
    else id('empty').hidden=n>0;
  }
  const restart=()=>{if(more)limit=12;render()};
  for(const f of fields)id(f).addEventListener('input',restart);
  id(reset).onclick=()=>{for(const f of fields)id(f).value='';restart()};
  if(more)id(more).onclick=()=>{limit+=24;render()};
  render();
}
if(id('query')){
  const params=new URLSearchParams(location.search);
  id('employer').value=(params.get('contract')||'').slice(0,100);
  filter({list:'[data-item]',fields:['query','sector','kind'],attrs:['sector','stage'],count:'count',outputs:['update','updates'],reset:'reset'});
  filter({list:'[data-contract]',fields:['employer','year','type'],attrs:['year','type'],count:'matches',outputs:['record','records'],reset:'clear',more:'load'});
  window.addEventListener('hashchange',jump);
  jump();
}
const banner=document.querySelector('.spotlight');
function needsReview(){
  return banner&&(banner.dataset.state==='review'||Date.now()>=Date.parse(banner.dataset.porterstamp)||Date.now()-Date.parse(banner.dataset.review)>72*3600000);
}
function guard(){
  const timing=document.querySelector('[data-checked]');
  if(timing&&Date.now()-Date.parse(timing.dataset.checked)>3*3600000){
    id('fresh').classList.add('old');
    id('fresh').textContent='Source check overdue. Last attempt · '+new Date(timing.dataset.checked).toUTCString();
  }
  if(needsReview()&&banner.dataset.state!=='review'){
    banner.dataset.state='review';
    banner.querySelector('.priority').textContent='Check for changes';
    banner.querySelector('h2').textContent='Check the latest Porter flight information';
    banner.querySelector('p').textContent='This dated notice cannot confirm what happened next. Check your booking and the airline directly.';
    id('porter-check').prepend('Older update. ');
    const row=id('porter');
    if(row){
      row.querySelector('.badge').textContent='Earlier notice';
      row.querySelector('.itemhead').textContent='The December 14 notice named December 17 as the earliest possible start. Check for changes.';
      row.querySelector('.impact').textContent='Earlier notice · Recheck flights';
      row.querySelector('.case-summary').textContent='The earlier notice alone cannot confirm the current status of your flight.';
    }
  }
}
guard();
let updateTrip;
window.addEventListener('pageshow',()=>{guard();updateTrip?.()});
if(banner)setInterval(()=>{guard();updateTrip?.()},60000);
if(id('dates')){
  const label=day=>new Date(day+'T12:00:00Z').toLocaleDateString('en-CA',{timeZone:'UTC',month:'short',day:'numeric',year:'numeric'});
  const show=()=>{
    const result=trip(id('out').value,id('back').value,dateKey(new Date(banner.dataset.porterstamp)),needsReview());
    const rows=id('trip');
    rows.replaceChildren();
    if(id('back').validity.badInput){rows.textContent='Finish entering the return date, or clear it for a one-way trip.';return}
    if(result.error){rows.textContent=result.error;return}
    for(const leg of result.legs){
      const row=node('div');
      if(leg.stage!=='before')row.className='caution';
      row.append(node('b',leg.label+' · '+label(leg.value)),node('span',leg.words));
      rows.append(row);
    }
  };
  updateTrip=show;
  id('out').oninput=id('back').oninput=show;
  show();
  const airport=id('airport');
  function local(){
    const chosen=airport.value,code=chosen.slice(1);
    const time=document.querySelectorAll('.times dd')[airport.selectedIndex].textContent;
    id('local').textContent='Dec 17 · Around '+time+' local time';
    const wx=node('a','Flight Weather · '+code+' →');wx.href='/flightweather/?airport='+encodeURIComponent(chosen)+'#workspace';
    const terminal=node('a','Terminal Pulse · '+code+' →');terminal.href='/terminalpulse/?group=Annual+passenger+movements&q='+encodeURIComponent(code)+'#traffic';
    id('pipes').replaceChildren(wx,terminal);
  }
  airport.onchange=local;local();
}
if(id('save')){
  const date=id('reminder');
  date.min=dateKey(new Date());
  date.value=dateKey(new Date(Date.now()+86400000));
  id('save').onclick=()=>{
    if(!valid(date.value)||!date.validity.valid){id('saved').textContent='Choose today or a future date.';return}
    const value=ics(date.value,document.querySelector('h1').textContent,document.querySelector('link[rel=canonical]').href,new Date());
    const a=node('a');
    a.href=URL.createObjectURL(new Blob([value],{type:'text/calendar;charset=utf-8'}));
    a.download='strike-watch-'+date.value+'.ics';
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1500);
    id('saved').textContent='Open the downloaded file to add the reminder to your calendar.';
  };
}
