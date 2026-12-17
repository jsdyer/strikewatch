import test from 'node:test';
import assert from 'node:assert/strict';
import {dateKey,valid,trip,normalize,matches,ics} from '../web/model.mjs';
test('the date check uses Eastern calendar days, independent of old strike dates',()=>{
 assert.equal(dateKey(new Date('2026-12-18T00:00:00Z')),'2026-12-17');
 assert.deepEqual(trip('2026-12-16','2026-12-20','2026-12-17').legs.map(x=>x.stage),['past','upcoming']);
 const today=trip('2026-12-17','','2026-12-17').legs[0];
 assert.equal(today.stage,'today');
 assert.match(today.words,/flight status/);
 assert.doesNotMatch(today.words,/strike|notice|start/);
 assert.equal(trip('2026-12-17','','2026-12-18').legs[0].stage,'past');
});
test('invalid, empty and reversed days',()=>{
 for(const d of ['','2026-02-29','abc'])assert.ok(trip(d,'','2026-12-17').error);
 assert.ok(valid('2028-02-29'));assert.ok(trip('2026-12-20','2026-12-19','2026-12-17').error);
});
test('French accents, whitespace and search order',()=>{
 assert.equal(normalize('Québec'),'quebec');assert.ok(matches('Montréal · Québec','quebec montreal'));
 assert.ok(!matches('Toronto','Porter'));
});
test('one-day reminder with CRLF folding has no itinerary or strike event',()=>{
 const out=ics('2026-12-16','Porter\nX-test: text, content;'+'É'.repeat(80),'https://coolcode.ca/strikewatch/porter-airlines/',new Date());
 assert.ok(out.includes('DTSTART;VALUE=DATE:20261216'));assert.ok(!out.includes('VALARM'));assert.ok(!out.includes('\nX-test:'));
 assert.ok(out.split('\r\n').every(x=>Buffer.byteLength(x)<=75));
});
