// Page behaviour. Plans and estimates come from the API; report figures from data/site.json.
import { bars, gauge, line, scatter, priceSteps, seasonLines, seasonName, table } from './charts.js';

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
const STARTERS = [
  ['Best discount plan', 'Best plan for Dresses'],
  ['Try a discount', 'What if Topwear gets 30% off?'],
  ['Price sensitivity', 'Which group is most price sensitive?'],
  ['About the project', 'What is the business goal?'],
];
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

// Words, not signs: a minus on "units sold" reads like a loss.
const signed = (x) => (Math.abs(x) < 0.05 ? 'same' : `${x > 0 ? 'up' : 'down'} ${Math.abs(x).toFixed(1)}%`);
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
    cell.textContent = d ? `${Math.round(d * 100)}% off` : 'Full';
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
  priceSteps($('chartPrice'), WEEKS, [{ name: 'Our plan', discounts: WEEKS.map((w) => discountAt(plan.schedule, w)) },
    { name: 'Current rule', discounts: WEEKS.map((w) => discountAt(state.current, w)) }]);
  showTargets();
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
// The chat fills the screen below the header, however many lines the menu takes.
function fitChat() {
  document.documentElement.style.setProperty('--top', `${document.querySelector('header').offsetHeight}px`);
}
addEventListener('resize', fitChat);

function route() {
  const view = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'home';
  fitChat();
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

let targets = null;
let season = 'SS19';
function showTargets() {
  if (!targets || !state.group) return;
  const t = targets[season];
  document.querySelectorAll('#seasons button').forEach((b) => b.setAttribute('aria-pressed', b.textContent === seasonName(season)));
  gauge($('gaugeForecast'), t.forecast, `All products, ${seasonName(season)}`, 'forecast');
  gauge($('gaugeLastYear'), t.last_year[state.group], `${state.group}, ${seasonName(season)}`, `last year, ${seasonName(t.last_year_season)}`);
}

function compareSeasons(demand) {
  const chosen = new Set(['SS18', 'SS19']);
  let group = 'All products';
  const draw = () => {
    document.querySelectorAll('#compareSeasons button').forEach((b) => b.setAttribute('aria-pressed', chosen.has(b.dataset.season)));
    document.querySelectorAll('#compareGroups button').forEach((b) => b.setAttribute('aria-pressed', b.textContent === group));
    seasonLines($('chartSeasons'), demand[group], chosen);
  };
  for (const name of Object.keys(demand[group])) {
    const button = chip(seasonName(name), () => {
      if (!chosen.delete(name)) chosen.add(name);
      else if (!chosen.size) chosen.add(name); // one season always stays chosen
      draw();
    });
    button.dataset.season = name;
    $('compareSeasons').append(button);
  }
  Object.keys(demand).forEach((name) => $('compareGroups').append(chip(name, () => { group = name; draw(); })));
  draw();
}

// Simple words for labels that come from the report files.
const PLAIN = {
  'Product x store': 'One product in a store',
  'Group x store': 'Product group in a store',
  'Store (benchmark only)': 'One store, all products',
  'Forecast report (group x store)': 'Forecast report (product group and store)',
  'Markdown plan search': 'How the discount plan was chosen',
};
const plain = (text) => PLAIN[text] ?? seasonName(text);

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
  for (const row of [...site.forecast, ...site.later]) row.label = plain(row.label);
  for (const doc of site.docs) doc.title = plain(doc.title);
  for (const [name, value] of Object.entries(site.eda.facts)) {
    const card = document.createElement('div');
    card.append(Object.assign(document.createElement('b'), { textContent: value }), Object.assign(document.createElement('span'), { textContent: name }));
    $('dataFacts').append(card);
  }
  const one = [{ key: 'value', name: 'Value' }];
  compareSeasons(site.eda.seasons);
  line($('chartWeek'), site.eda.week, 'Week', 'units');
  bars($('chartDiscount'), site.eda.discount, [{ key: 'value', name: 'Average units' }]);
  bars($('chartGroup'), site.eda.group, [{ key: 'value', name: 'Units' }]);
  bars($('chartUnits'), site.eda.units, one, '%');
  const two = (a, b) => [{ key: 'model', name: a }, { key: 'baseline', name: b }];
  bars($('chartForecast'), site.forecast, two('Our forecast', 'Simple average method'), '%');
  bars($('chartLater'), site.later, two('With price', 'Without price'), '%');
  $('tableElasticity').append(table(['Product group', 'Our estimate', 'True value', 'Promotion weeks only'], site.elasticity.map((r) => [r.label, r.model, r.true, r.promo])));
  $('tableStress').append(table(['Product group', 'Half as strong', 'As estimated', '1.5 times', '2 times'], site.stress.map((r) => [r.label, ...['x0.5', 'x1', 'x1.5', 'x2'].map((k) => `${r[k] > 0 ? '+' : ''}${r[k]}%`)])));
  siteDocs = site.docs;
  targets = site.targets;
  Object.keys(targets).forEach((name) => $('seasons').append(chip(seasonName(name), () => { season = name; showTargets(); })));
  showTargets();
  paint('weeks', { week: site.eda.week });
  paint('response', { elasticity: site.elasticity });
  paint('duel', { later: site.later });
  paint('pipeline', {});
  site.docs.forEach((d) => $('docList').append(chip(d.title, () => openDoc(d))));
  openDoc(site.docs[0]);
}

const PRICE_LIMIT = 100000; // rupees, far above any clothing price

// Marks the wrong boxes and says why. False means there is nothing sensible to calculate.
function checkInputs(price, cost) {
  const messages = [];
  for (const [id, name, value] of [['price', 'Regular price', price], ['cost', 'Unit cost', cost]]) {
    const bad = !(value >= 1 && value <= PRICE_LIMIT);
    $(id).setAttribute('aria-invalid', bad);
    if (bad) messages.push(`${name} must be from ₹1 to ₹${PRICE_LIMIT.toLocaleString('en-IN')}.`);
  }
  const usable = !messages.length;
  if (usable && cost >= price) messages.push('Unit cost is not below the regular price, so every sale makes no profit.');
  $('inputWarn').textContent = messages.join(' ');
  $('inputWarn').hidden = !messages.length;
  return usable;
}

let latest = 0;
async function tryDiscount() {
  const discount = Number($('discount').value), price = Number($('price').value), cost = Number($('cost').value);
  $('discountNo').textContent = `${discount}%`;
  const mine = ++latest; // also drops answers still on the way for older inputs
  if (!checkInputs(price, cost)) {
    for (const id of ['newPrice', 'moreUnits', 'margin']) $(id).textContent = '–';
    return;
  }
  try {
    const w = await get('/what-if/price', { group: state.group, discount_pct: discount, regular_price: price, unit_cost: cost });
    if (mine !== latest) return; // an older answer arrived late
    $('newPrice').textContent = `₹${Math.round(w.price).toLocaleString('en-IN')}`;
    $('moreUnits').textContent = signed(w.units_change_pct);
    $('margin').textContent = w.margin_change_pct === null ? 'n/a' : signed(w.margin_change_pct);
  } catch (e) { fail(e); }
}

let context = null; // what the last question was about, sent with the next one
let memory = {}; // name and need, as told in this chat
let history = [];
let waiting = false;

// Buttons above the text box: what a person would most likely ask next.
function suggest(questions) {
  $('suggest').replaceChildren(...questions.map((q) => chip(q, () => ask(q))));
}

function nextQuestions({ intent, groups = [] }) {
  const group = groups.length === 1 ? groups[0] : null;
  const gets = group === 'Dresses' ? 'get' : 'gets';
  if (!group) return STARTERS.map(([, q]) => q);
  if (intent === 'discount') return ['and 40%?', `Best plan for ${group}`, `How price sensitive is ${group}?`];
  if (intent === 'recommend') return ['Why is this plan better?', `Compare plans for ${group}`, `What if ${group} ${gets} 30% off?`];
  return [`Best plan for ${group}`, `What if ${group} ${gets} 30% off?`, 'What are the limits?'];
}

// The empty chat: what the assistant does, and four questions to start with.
function greet() {
  const box = Object.assign(document.createElement('div'), { className: 'welcome' });
  box.append(Object.assign(document.createElement('h2'), { textContent: 'How can I help?' }),
    Object.assign(document.createElement('p'), { textContent: 'Ask about discount plans, price sensitivity or the project results.' }));
  const cards = Object.assign(document.createElement('div'), { className: 'cards' });
  for (const [title, question] of STARTERS) {
    const card = chip('', () => ask(question));
    card.append(Object.assign(document.createElement('strong'), { textContent: title }), Object.assign(document.createElement('span'), { textContent: question }));
    cards.append(card);
  }
  box.append(cards);
  $('chat').replaceChildren(box);
  suggest([]);
}

function bubble(who, text) {
  const node = Object.assign(document.createElement('div'), { className: who });
  write(node, text);
  $('chat').append(node);
  return node;
}

// Answers arrive as plain lines: "• " is a bullet, "1. " a numbered plan with its figures indented under it.
function write(node, text) {
  node.replaceChildren();
  let list = null;
  for (const line of text.split('\n')) {
    const item = line.match(/^(• |\d+\. )(.*)/);
    if (item) {
      const tag = item[1] === '• ' ? 'UL' : 'OL';
      if (list?.tagName !== tag) node.append((list = document.createElement(tag)));
      list.append(Object.assign(document.createElement('li'), { textContent: item[2] }));
    } else if (list && /^\s+\S/.test(line)) {
      list.lastChild.append(Object.assign(document.createElement('small'), { textContent: line.trim() }));
    } else {
      list = null;
      if (line.trim()) node.append(Object.assign(document.createElement('p'), { textContent: line }));
    }
  }
}

async function ask(question) {
  if (waiting) return;
  waiting = true;
  $('question').value = '';
  $('send').disabled = true;
  $('chat').querySelector('.welcome')?.remove();
  suggest([]);
  const asked = bubble('me', question);
  const reply = bubble('bot typing', 'Typing…');
  try {
    const response = await fetch('/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ q: question, context, memory, history }) });
    if (!response.ok) throw new Error(`/ask answered ${response.status}`);
    const { answer, read_by: readBy, understood, memory: known } = await response.json();
    memory = known;
    history = [...history, { q: question, a: answer.slice(0, 1500) }].slice(-8);
    write(reply, answer);
    if (readBy === 'ai') reply.append(Object.assign(document.createElement('small'), { textContent: 'Answered with AI help' }));
    if (!['help', 'increase'].includes(understood.intent)) context = JSON.stringify(understood);
  }
  catch (e) { write(reply, 'Sorry, no answer came back. Please send it again.'); fail(e); }
  reply.classList.remove('typing');
  suggest(nextQuestions(context ? JSON.parse(context) : { intent: 'help' }).filter((q) => q !== question));
  waiting = false;
  $('chat').scrollTop = asked.offsetTop; // newest question at the top, its answer below
}

function newChat() {
  if (waiting) return;
  context = null;
  memory = {};
  history = [];
  greet();
  $('question').focus();
}

function stop() {
  clearInterval(state.timer);
  state.timer = null;
  $('play').textContent = 'Play the season';
}

function listen() {
  document.querySelectorAll('[data-show]').forEach((button) => button.addEventListener('click', () => {
    const flat = button.dataset.show === 'chart';
    document.querySelectorAll('[data-show]').forEach((b) => b.setAttribute('aria-pressed', b === button));
    $('chartPrice').hidden = !flat;
    $('rowsLegend').hidden = flat;
    document.querySelector('canvas[data-scene="season"]').closest('figure').hidden = flat;
  }));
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
  $('newChat').addEventListener('click', newChat);
  $('question').addEventListener('input', () => { $('send').disabled = !$('question').value.trim(); });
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
  greet();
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
