// Page behaviour. Plans and estimates come from the API; report figures from data/site.json.
import { bars, line, scatter, table } from './charts.js';

// The 3D library comes from a CDN. Without it the pages keep their charts and tables.
const scenes = import('./scenes.js').catch((e) => {
  console.warn(e);
  document.querySelectorAll('figure.three').forEach((f) => { f.hidden = true; });
  return null;
});
const latestScene = {};
function paint(name, data) {
  latestScene[name] = data;
  const shown = document.querySelector(`canvas[data-scene="${name}"]`)?.closest('[data-view]');
  if (shown && !shown.hidden) scenes.then((m) => m?.draw(name, latestScene[name]));
}
const $ = (id) => document.getElementById(id);
const WEEKS = Array.from({ length: 11 }, (_, i) => 16 + i);
const EXAMPLES = ['Best plan for Dresses', 'What if Topwear gets 10% off?', 'How price sensitive is Outerwear?', 'Compare plans for Bottomwear'];
const state = { group: null, week: 16, rule: 'ours', ours: {}, current: null, rail: null, timer: null };

async function get(path, params) {
  const response = await fetch(path + (params ? '?' + new URLSearchParams(params) : ''));
  if (!response.ok) throw new Error(`${path} answered ${response.status}`);
  return response.json();
}

function fail(error) {
  $('error').textContent = `Could not load results from the API. ${error.message}`;
  $('error').hidden = false;
}

const signed = (x) => `${x > 0 ? '+' : ''}${x.toFixed(1)}%`;
const discountAt = (schedule, week) => schedule.find((s) => week >= s.first_week && week <= s.last_week)?.discount ?? 0;

function showWeek() {
  $('weekNo').textContent = state.week;
  $('week').value = state.week;
  state.rail?.setDiscounts(Object.fromEntries(Object.entries(state.ours).map(
    ([g, plan]) => [g, discountAt(state.rule === 'ours' ? plan.schedule : state.current, state.week)])));
  for (const row of ['weekHead', 'oursRow', 'currentRow']) {
    [...$(row).children].slice(1).forEach((cell, i) => cell.classList.toggle('now', WEEKS[i] === state.week));
  }
}

function fillRow(row, schedule) {
  [...row.children].slice(1).forEach((c) => c.remove());
  for (const week of WEEKS) {
    const d = discountAt(schedule, week);
    const cell = document.createElement('td');
    cell.textContent = d ? `${Math.round(d * 100)}%` : '–';
    if (d) cell.className = d >= .4 ? 'cut deep' : 'cut';
    cell.style.setProperty('--d', d);
    row.append(cell);
  }
}

function showGroup(name) {
  state.group = name;
  const plan = state.ours[name];
  state.rail?.select(name);
  document.querySelectorAll('[data-group-name]').forEach((e) => { e.textContent = name; });
  document.querySelectorAll('#groups button, .group-chips button').forEach((b) => b.setAttribute('aria-pressed', b.textContent === name));
  $('profit').textContent = signed(plan.profit_change_pct);
  $('units').textContent = signed(plan.units_change_pct);
  $('stock').textContent = signed(plan.leftover_units_change_pct);
  fillRow($('oursRow'), plan.schedule);
  fillRow($('currentRow'), state.current);
  paint('season', { ours: plan.schedule, current: state.current });
  showWeek();
  tryDiscount();
  showPlans(name);
}

async function showPlans(group) {
  try {
    const { plans } = await get('/plans', { group });
    if (group !== state.group) return;
    scatter($('chartPlans'), plans, state.ours[group].plan, 20);
    paint('cloud', { plans, chosen: state.ours[group].plan, limit: 20 });
  } catch (e) { fail(e); }
}

const VIEWS = ['home', 'plan', 'ask', 'data', 'model', 'optimise', 'trust', 'build', 'docs'];
function route() {
  const view = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'home';
  document.querySelectorAll('[data-view]').forEach((s) => { s.hidden = s.dataset.view !== view; });
  document.querySelectorAll('nav a').forEach((a) => (a.hash === `#${view}` ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  if (view !== 'home') stop();
  scrollTo(0, 0);
  document.querySelectorAll(`[data-view="${view}"] canvas[data-scene]`).forEach((c) => {
    const name = c.dataset.scene;
    if (name in latestScene) paint(name, latestScene[name]);
  });
}

// Enough Markdown for the project documents. Text is always set as text, never as HTML.
function inline(node, text) {
  for (const part of text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/)) {
    const link = part.match(/^\[([^\]]+)\]\((https?:[^)]+)\)$/);
    let child = part;
    if (link) { child = Object.assign(document.createElement('a'), { textContent: link[1], href: link[2], target: '_blank', rel: 'noopener' }); }
    else if (part.startsWith('**')) { child = Object.assign(document.createElement('strong'), { textContent: part.slice(2, -2) }); }
    else if (part.startsWith('`')) { child = Object.assign(document.createElement('code'), { textContent: part.slice(1, -1) }); }
    node.append(child);
  }
  return node;
}

function markdown(source) {
  const out = document.createDocumentFragment();
  const make = (tag, text) => inline(document.createElement(tag), text);
  for (const block of source.replace(/\r/g, '').split(/\n{2,}|\n(?=#)|(?<=^#.*)\n/m)) {
    const rows = block.split('\n').filter(Boolean);
    if (!rows.length) continue;
    const heading = rows[0].match(/^(#+)\s+(.*)/);
    if (heading) out.append(make(`h${Math.min(heading[1].length + 1, 4)}`, heading[2]));
    else if (rows[0].startsWith('```')) out.append(Object.assign(document.createElement('pre'), { textContent: rows.filter((r) => !r.startsWith('```')).join('\n') }));
    else if (rows[0].startsWith('|')) {
      const cells = rows.filter((r) => !/^\|[\s:|-]+\|$/.test(r)).map((r) => r.slice(1, -1).split('|').map((c) => c.trim().replace(/\*\*|`/g, '')));
      out.append(table(cells[0], cells.slice(1)));
    } else if (/^([-*]|\d+\.)\s/.test(rows[0])) {
      const list = document.createElement(/^\d/.test(rows[0]) ? 'ol' : 'ul');
      const items = [];
      for (const r of rows) (/^([-*]|\d+\.)\s/.test(r) ? items.push(r.replace(/^([-*]|\d+\.)\s/, '')) : (items[items.length - 1] += ` ${r.trim()}`));
      list.append(...items.map((i) => make('li', i)));
      out.append(list);
    } else out.append(make(rows[0].startsWith('>') ? 'blockquote' : 'p', rows.map((r) => r.replace(/^>\s?/, '')).join(' ')));
  }
  return out;
}

let siteDocs = null;
async function openDoc(doc) {
  document.querySelectorAll('#docList button').forEach((b) => b.setAttribute('aria-pressed', b.textContent === doc.title));
  if (siteDocs) paint('folders', { docs: siteDocs, open: openDoc, current: doc.title });
  try {
    const response = await fetch(`docs/${doc.file}`);
    if (!response.ok) throw new Error(`${doc.file} answered ${response.status}`);
    $('doc').replaceChildren(markdown(await response.text()));
  } catch (e) { fail(e); }
}

async function reports() {
  const site = await get('data/site.json');
  for (const [name, value] of Object.entries(site.eda.facts)) {
    const card = document.createElement('div');
    card.append(Object.assign(document.createElement('b'), { textContent: value }), Object.assign(document.createElement('span'), { textContent: name }));
    $('dataFacts').append(card);
  }
  const one = [{ key: 'value', name: 'Value' }];
  line($('chartWeek'), site.eda.week, 'Week', 'units');
  bars($('chartDiscount'), site.eda.discount, [{ key: 'value', name: 'Average units' }]);
  bars($('chartGroup'), site.eda.group, [{ key: 'value', name: 'Units' }]);
  bars($('chartUnits'), site.eda.units, one, '%');
  const two = (a, b) => [{ key: 'model', name: a }, { key: 'baseline', name: b }];
  bars($('chartForecast'), site.forecast, two('Our model', 'Baseline'), '%');
  bars($('chartLater'), site.later, two('With price', 'Without price'), '%');
  $('tableElasticity').append(table(['Product group', 'Our estimate', 'True value', 'Promotion weeks only'], site.elasticity.map((r) => [r.label, r.model, r.true, r.promo])));
  $('tableStress').append(table(['Product group', 'x0.5', 'As estimated', 'x1.5', 'x2'], site.stress.map((r) => [r.label, ...['x0.5', 'x1', 'x1.5', 'x2'].map((k) => `${r[k] > 0 ? '+' : ''}${r[k]}%`)])));
  siteDocs = site.docs;
  paint('weeks', { week: site.eda.week });
  paint('response', { elasticity: site.elasticity });
  paint('duel', { later: site.later });
  paint('pipeline', {});
  paint('swingTag', { value: 'Ask me' });
  site.docs.forEach((d) => $('docList').append(chip(d.title, () => openDoc(d))));
  openDoc(site.docs[0]);
}

let latest = 0;
async function tryDiscount() {
  const discount = Number($('discount').value), price = Number($('price').value), cost = Number($('cost').value);
  $('discountNo').textContent = `${discount}%`;
  if (!(price > 0) || !(cost > 0)) return;
  const mine = ++latest;
  try {
    const w = await get('/what-if/price', { group: state.group, discount_pct: discount, regular_price: price, unit_cost: cost });
    if (mine !== latest) return; // an older answer arrived late
    $('newPrice').textContent = `₹${Math.round(w.price).toLocaleString('en-IN')}`;
    $('moreUnits').textContent = signed(w.units_change_pct);
    $('margin').textContent = w.margin_change_pct === null ? 'n/a' : signed(w.margin_change_pct);
  } catch (e) { fail(e); }
}

async function ask(question) {
  $('question').value = question;
  $('answer').textContent = 'Looking it up…';
  try {
    const { answer, read_by: readBy } = await get('/ask', { q: question });
    $('answer').textContent = answer;
    $('readBy').textContent = `This question was read by ${readBy === 'ai' ? 'the AI model' : 'fixed rules'}.`;
    paint('swingTag', { value: answer.match(/[+\-−]?\d+(\.\d+)?%/)?.[0] ?? '?' });
  }
  catch (e) { $('answer').textContent = 'No answer came back. Try again.'; fail(e); }
}

function stop() {
  clearInterval(state.timer);
  state.timer = null;
  $('play').textContent = 'Play the season';
}

function listen() {
  $('week').addEventListener('input', (e) => { stop(); state.week = Number(e.target.value); showWeek(); });
  $('play').addEventListener('click', () => {
    if (state.timer) return stop();
    if (state.week === 26) state.week = 16;
    showWeek();
    $('play').textContent = 'Pause';
    state.timer = setInterval(() => { state.week += 1; showWeek(); if (state.week >= 26) stop(); }, 900);
  });
  document.querySelectorAll('[data-rule]').forEach((button) => button.addEventListener('click', () => {
    state.rule = button.dataset.rule;
    document.querySelectorAll('[data-rule]').forEach((b) => b.setAttribute('aria-pressed', b === button));
    showWeek();
  }));
  for (const id of ['discount', 'price', 'cost']) $(id).addEventListener('input', tryDiscount);
  $('askForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const q = $('question').value.trim();
    if (q.length >= 2) ask(q);
  });
}

function chip(text, onClick) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = text;
  button.addEventListener('click', onClick);
  return button;
}

async function start() {
  for (const week of WEEKS) {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = week;
    $('weekHead').append(th);
  }
  EXAMPLES.forEach((q) => $('examples').append(chip(q, () => ask(q))));
  const names = (await get('/groups')).map((g) => g.product_group);
  const results = await Promise.all(names.map((group) => get('/recommend', { group })));
  results.forEach((r) => { state.ours[r.product_group] = r.recommended; });
  const all = await get('/plans', { group: names[0] });
  state.current = all.plans.find((p) => p.plan.startsWith('current')).schedule;
  for (const box of [$('groups'), document.querySelector('.group-chips')]) names.forEach((name) => box.append(chip(name, () => showGroup(name))));
  listen();

  // The 3D library comes from a CDN. If it or WebGL fails, the rest of the page still works.
  try {
    const { createRail } = await import('./scene.js');
    await document.fonts.ready;
    state.rail = createRail($('rail'), names, showGroup);
  } catch (e) {
    console.warn(e);
    $('rail').hidden = true;
    $('no3d').hidden = false;
  }
  showGroup(names[0]);
}

addEventListener('hashchange', route);
route();
reports().catch(fail);
start().catch(fail);
