import {matches} from './model.mjs';

const id = name => document.getElementById(name);
const list = id('past-list');
const entries = [...list.children].map(el => ({
  el,
  group: el.dataset.category,
  text: [el.id, ...Array.from(el.querySelectorAll('.case-year, .case-name strong, small, .case-result, .label, dt, dd, .lesson'), n => n.textContent)].join(' ')
}));
const groups = [...document.querySelectorAll('[data-group]')];
const input = id('past-search');
const order = id('past-order');
let selected = '';

function render() {
  let count = 0;
  for (const {el, group, text} of entries) {
    const show = (!selected || group === selected) && matches(text, input.value);
    el.hidden = !show;
    if (show) count++;
  }
  for (const button of groups) button.setAttribute('aria-pressed', String(button.dataset.group === selected));
  id('past-count').textContent = count + ' of ' + entries.length + ' cases';
  id('past-empty').hidden = count > 0;
}

function reset() {
  selected = '';
  input.value = '';
  render();
}
function openCase() {
  const entry = id(location.hash.slice(1));
  if (entry?.parentElement !== list) return;
  if (entry.hidden) reset();
  entry.open = true;
  entry.scrollIntoView({block:'start'});
  entry.querySelector('summary').focus({preventScroll:true});
}

for (const button of groups) button.addEventListener('click', () => {
  selected = button.dataset.group;
  render();
});
order.addEventListener('change', () => {
  const rows = order.value === 'oldest' ? [...entries].reverse() : entries;
  list.append(...rows.map(item => item.el));
});
input.addEventListener('input', render);
id('past-reset').addEventListener('click', reset);
window.addEventListener('hashchange', openCase);
for (const a of document.querySelectorAll('a[href^="#"]')) {
  a.addEventListener('click', () => { if (location.hash === a.hash) openCase(); });
}
id('history-tools').hidden = false;
render();
openCase();
