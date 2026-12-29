// Small SVG charts with a hover tooltip and a table of the numbers.
const NS = 'http://www.w3.org/2000/svg';

function el(name, attrs = {}, text) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

const tip = document.createElement('div');
tip.id = 'tip';
tip.hidden = true;
document.body.append(tip);

function hover(node, text) {
  node.addEventListener('pointermove', (e) => {
    tip.textContent = text;
    tip.hidden = false;
    tip.style.left = `${Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${e.clientY + 14}px`;
  });
  node.addEventListener('pointerleave', () => { tip.hidden = true; });
}

export function table(head, rows) {
  const t = document.createElement('table');
  const tr = t.createTHead().insertRow();
  for (const h of head) { const th = document.createElement('th'); th.scope = 'col'; th.textContent = h; tr.append(th); }
  const body = t.createTBody();
  for (const row of rows) {
    const r = body.insertRow();
    row.forEach((v, i) => {
      const cell = document.createElement(i ? 'td' : 'th');
      cell.textContent = v;
      r.append(cell);
    });
  }
  return t;
}

function numbers(box, head, rows) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'The numbers';
  details.append(summary, table(head, rows));
  box.append(details);
}

function legend(box, names) {
  const p = document.createElement('p');
  p.className = 'legend';
  names.forEach((name, i) => {
    const item = document.createElement('span');
    item.className = `key k${i}`;
    item.textContent = name;
    p.append(item);
  });
  box.append(p);
}

// Horizontal bars. series: [{key, name}], one or two of them.
export function bars(box, data, series, unit = '') {
  box.replaceChildren();
  if (series.length > 1) legend(box, series.map((s) => s.name));
  const bar = 18, gap = 2, pad = 14, left = 170, width = 640, right = 80;
  const rowH = series.length * (bar + gap) + pad;
  const max = Math.max(...data.flatMap((d) => series.map((s) => d[s.key])));
  const svg = el('svg', { viewBox: `0 0 ${width} ${data.length * rowH}`, role: 'img' });
  data.forEach((d, i) => {
    svg.append(el('text', { x: left - 10, y: i * rowH + (rowH - pad) / 2 + 4, 'text-anchor': 'end' }, d.label));
    series.forEach((s, j) => {
      const y = i * rowH + j * (bar + gap), w = Math.max(2, (d[s.key] / max) * (width - left - right));
      const rect = el('rect', { x: left, y, width: w, height: bar, rx: 4, class: `k${j}` });
      hover(rect, `${d.label}${series.length > 1 ? `, ${s.name}` : ''}: ${d[s.key].toLocaleString('en-IN')}${unit}`);
      svg.append(rect, el('text', { x: left + w + 8, y: y + bar - 4 }, `${d[s.key].toLocaleString('en-IN')}${unit}`));
    });
  });
  box.append(svg);
  numbers(box, ['', ...series.map((s) => s.name)], data.map((d) => [d.label, ...series.map((s) => `${d[s.key].toLocaleString('en-IN')}${unit}`)]));
}

export function line(box, data, xName, yName) {
  box.replaceChildren();
  const width = 640, height = 260, left = 40, bottom = 30, top = 16;
  const max = Math.max(...data.map((d) => d.value)) * 1.1;
  const x = (i) => left + (i * (width - left - 12)) / (data.length - 1);
  const y = (v) => top + (1 - v / max) * (height - top - bottom);
  const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img' });
  for (let k = 0; k <= 4; k++) {
    const v = (max * k) / 4;
    svg.append(el('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), class: 'grid' }), el('text', { x: left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v.toFixed(1)));
  }
  svg.append(el('path', { d: data.map((d, i) => `${i ? 'L' : 'M'}${x(i)},${y(d.value)}`).join(''), class: 'trend' }));
  data.forEach((d, i) => {
    const dot = el('circle', { cx: x(i), cy: y(d.value), r: 5, class: 'k0 ring' });
    hover(dot, `${xName} ${d.label}: ${d.value.toFixed(2)} ${yName}`);
    svg.append(dot);
    if (i % 3 === 0) svg.append(el('text', { x: x(i), y: height - 8, 'text-anchor': 'middle' }, d.label));
  });
  box.append(svg);
  numbers(box, [xName, yName], data.map((d) => [d.label, d.value.toFixed(2)]));
}

// Every tested plan: profit against extra stock, with the stock limit and the chosen plan.
export function scatter(box, plans, chosen, limit) {
  box.replaceChildren();
  legend(box, ['Chosen plan', 'Other tested plans']);
  const width = 640, height = 340, left = 46, bottom = 40, top = 12;
  const xs = plans.map((p) => p.worst_season_extra_stock_pct), ys = plans.map((p) => p.profit_change_pct);
  const [x0, x1, y0, y1] = [Math.min(...xs) - 5, Math.max(...xs) + 5, Math.min(...ys) - 5, Math.max(...ys) + 5];
  const x = (v) => left + ((v - x0) / (x1 - x0)) * (width - left - 12);
  const y = (v) => top + (1 - (v - y0) / (y1 - y0)) * (height - top - bottom);
  const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img' });
  const step = (a, b) => { const s = Math.ceil((b - a) / 5 / 10) * 10; const out = []; for (let v = Math.ceil(a / s) * s; v <= b; v += s) out.push(v); return out; };
  for (const v of step(y0, y1)) svg.append(el('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), class: 'grid' }), el('text', { x: left - 6, y: y(v) + 4, 'text-anchor': 'end' }, `${v}%`));
  for (const v of step(x0, x1)) svg.append(el('text', { x: x(v), y: height - 22, 'text-anchor': 'middle' }, `${v}%`));
  svg.append(el('line', { x1: x(limit), x2: x(limit), y1: top, y2: height - bottom, class: 'limit' }),
    el('text', { x: x(limit) + 6, y: height - bottom - 6 }, `${limit}% stock limit`),
    el('text', { x: width / 2, y: height - 4, 'text-anchor': 'middle' }, 'Extra stock left over, worst season'),
    el('text', { x: left + 4, y: top + 8 }, 'Gross profit change'));
  for (const p of [...plans].sort((a, b) => (a.plan === chosen) - (b.plan === chosen))) {
    const best = p.plan === chosen;
    const dot = el('circle', { cx: x(p.worst_season_extra_stock_pct), cy: y(p.profit_change_pct), r: best ? 8 : 4.5, class: `${best ? 'k0' : 'k1'} ring` });
    hover(dot, `${p.plan.split(':')[0]}: profit ${p.profit_change_pct}%, stock ${p.worst_season_extra_stock_pct}%`);
    svg.append(dot);
  }
  box.append(svg);
  numbers(box, ['Plan', 'Profit change', 'Extra stock'], plans.map((p) => [p.plan.split(':')[0], `${p.profit_change_pct}%`, `${p.worst_season_extra_stock_pct}%`]));
}
