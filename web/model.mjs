// Work with calendar dates to avoid moving a trip across time zones.
export function dateKey(when){
  const f=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',year:'numeric',month:'2-digit',day:'2-digit'});
  const d=Object.fromEntries(f.formatToParts(when).map(v=>[v.type,v.value]));
  return [d.year,d.month,d.day].join('-');
}
export function valid(d){
  return /^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().startsWith(d);
}
export function trip(out,back,boundary,review=false){
  if(!valid(out)||(back&&!valid(back)))return {error:'Choose a valid departure and, if needed, a return date.'};
  if(back&&back<out)return {error:'Choose a return on or after departure.'};
  return {legs:[out,back].filter(Boolean).map((value,i)=>{
    const stage=review?'review':value<boundary?'before':value===boundary?'same':'after';
    return {value,label:i?'Return':'Departure',stage,words:{
      before:'Before the earliest reported strike time. Check your flight in case the airline changes its schedule early.',
      same:'On the day action could start. Compare the departure and any connections with the local times below. Check flight status now.',
      after:'After the earliest possible start. The notice gives no end date. Check for a deal and verify this flight separately.',
      review:(value<boundary?'Before the original December 17 window. ':value===boundary?'On the day the notice identified, December 17. ':'After the original December 17 threshold. ')+'Check for a new agreement and confirm this flight with the airline.'
    }[stage]};
  })};
}
export function normalize(s){return s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()}
export function matches(text,query){const value=normalize(text);return normalize(query).split(' ').every(w=>value.includes(w))}
export function ics(day,name,url,now){
  if(!valid(day)||!url.startsWith('https://coolcode.ca/strikewatch/'))throw new Error('Invalid reminder');
  const clean=s=>s.replace(/\\/g,"\\\\").replace(/([,;])/g,"\\$1").replace(/\r?\n/g,"\\n");
  const fold=str=>{let col=0,out="";for(const c of str){const n=new TextEncoder().encode(c).length;if(col+n>73){out+="\r\n ";col=1}out+=c;col+=n}return out};
  const stamp=now.toISOString().replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//CoolCode//Strike Watch Canada//EN','BEGIN:VEVENT',
    'UID:'+url.split('/').at(-2)+'-'+day+'@coolcode.ca','DTSTAMP:'+stamp,'DTSTART;VALUE=DATE:'+day.replaceAll('-',''),
    'DURATION:P1D','TRANSP:TRANSPARENT','SUMMARY:'+clean('Check updates · '+name),
    'DESCRIPTION:Check the latest notices and operator updates. '+clean(url),'URL:'+url,'END:VEVENT','END:VCALENDAR'].map(fold).join('\r\n')+'\r\n';
}
