import {dateKey,valid,trip,matches,ics} from './model.mjs';
const id=k=>document.getElementById(k);
function node(tag,text){const t=document.createElement(tag);if(text)t.textContent=text;return t}
function jump(){
  const part=location.hash.slice(1);
  const entry=id(part);
  if(part==='services')id('updates').open=true;
  if(!entry?.hasAttribute('data-item'))return;
  id('updates').open=true;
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
function setupDirectory(){
  const updates=id('updates');
  const expand=id('expand');
  const visible=()=>[...id('list').querySelectorAll('[data-item]:not([hidden])')];
  function updateButton(){
    const rows=visible();
    expand.hidden=rows.length===0;
    expand.textContent=rows.every(row=>row.open)?'Collapse all':'Expand all';
  }
  function reveal(){
    updates.open=true;
    updateButton();
  }
  expand.addEventListener('click',()=>{
    const rows=visible();
    const open=rows.some(row=>!row.open);
    for(const row of rows)row.open=open;
    updateButton();
  });
  id('list').addEventListener('toggle',updateButton,true);
  // Keep all server-rendered entries reachable without scripts.
  const fields=['query','sector','kind'].map(id);
  updates.open=fields.some(field=>field.value);
  for(const field of fields)field.addEventListener('input',reveal);
  id('reset').addEventListener('click',reveal);
  document.querySelector('.topics a[href$="#services"]').addEventListener('click',reveal);
  updateButton();
}
if(id('query')){
  const params=new URLSearchParams(location.search);
  id('employer').value=(params.get('contract')||'').slice(0,100);
  filter({list:'[data-item]',fields:['query','sector','kind'],attrs:['sector','stage'],count:'count',outputs:['update','updates'],reset:'reset'});
  filter({list:'[data-contract]',fields:['employer','year','type'],attrs:['year','type'],count:'matches',outputs:['record','records'],reset:'clear',more:'load'});
  setupDirectory();
  window.addEventListener('hashchange',jump);
  jump();
}
const banner=document.querySelector('.spotlight');
function needsReview(){
  return banner&&(banner.dataset.state==='review'||Date.now()-Date.parse(banner.dataset.review)>72*3600000);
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
    id('porter-check').prepend('Earlier update. Check for news of the pilots’ vote. ');
  }
}
guard();
let updateTrip;
window.addEventListener('pageshow',()=>{guard();updateTrip?.()});
if(banner)setInterval(()=>{guard();updateTrip?.()},60000);
if(id('dates')){
  const label=day=>new Date(day+'T12:00:00Z').toLocaleDateString('en-CA',{timeZone:'UTC',month:'short',day:'numeric',year:'numeric'});
  const show=()=>{
    const result=trip(id('out').value,id('back').value,dateKey(new Date()));
    const rows=id('trip');
    rows.replaceChildren();
    if(id('back').validity.badInput){rows.textContent='Finish entering the return date, or clear it for a one-way trip.';return}
    if(result.error){rows.textContent=result.error;return}
    for(const leg of result.legs){
      const row=node('div');
      if(leg.stage==='today')row.className='caution';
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
