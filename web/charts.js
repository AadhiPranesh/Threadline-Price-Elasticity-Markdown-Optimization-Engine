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

// SS19 in the data, "Spring-Summer 2019" on the page.
export const seasonName = (code) => code.replace(/^(SS|AW)(\d\d)$/, (_, half, year) => `${half === 'SS' ? 'Spring-Summer' : 'Autumn-Winter'} 20${year}`);

// Units in each week, one line per chosen season. A season keeps its colour whatever else is chosen.
export function seasonLines(box, bySeason, chosen) {
  box.replaceChildren();
  const all = Object.keys(bySeason);
  const names = all.filter((s) => chosen.has(s));
  const width = 640, height = 300, left = 56, bottom = 40, top = 14, right = 152;
  const peak = Math.max(...names.flatMap((s) => bySeason[s]));
  const unit = 10 ** Math.floor(Math.log10(peak / 4 || 1));
  const max = 4 * unit * [1, 2, 2.5, 4, 5, 7.5, 10].find((m) => 4 * unit * m >= peak); // round axis numbers
  const x = (i) => left + (i * (width - left - right)) / 25;
  const y = (v) => top + (1 - v / max) * (height - top - bottom);
  const n = (v) => Math.round(v).toLocaleString('en-IN');
  const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': `Units sold in each week for ${names.map(seasonName).join(', ')}` });
  for (let k = 0; k <= 4; k++) {
    const v = (max * k) / 4;
    svg.append(el('line', { x1: left, x2: width - right, y1: y(v), y2: y(v), class: 'grid' }), el('text', { x: left - 6, y: y(v) + 4, 'text-anchor': 'end' }, n(v)));
  }
  for (const w of [1, 6, 11, 16, 21, 26]) svg.append(el('text', { x: x(w - 1), y: height - 22, 'text-anchor': 'middle' }, w));
  svg.append(el('text', { x: (left + width - right) / 2, y: height - 4, 'text-anchor': 'middle' }, 'Week of season'));
  // Names at the line ends, pushed apart where two seasons finish close together.
  let last = -Infinity;
  const ends = names.map((s) => ({ s, at: y(bySeason[s][25]) })).sort((a, b) => a.at - b.at)
    .map(({ s, at }) => ({ s, at: (last = Math.max(at, last + 14)) }));
  for (const s of names) {
    const colour = `c${all.indexOf(s)}`;
    svg.append(el('path', { d: bySeason[s].map((v, i) => `${i ? 'L' : 'M'}${x(i)},${y(v)}`).join(''), class: `season ${colour}` }));
    bySeason[s].forEach((v, i) => {
      const dot = el('circle', { cx: x(i), cy: y(v), r: 4, class: `${colour} ring` });
      hover(dot, `${seasonName(s)}, week ${i + 1}: ${n(v)} units`);
      svg.append(dot);
    });
  }
  for (const { s, at } of ends) svg.append(el('text', { x: width - right + 8, y: at + 4 }, seasonName(s)));
  const totals = names.map((s) => bySeason[s].reduce((a, b) => a + b, 0));
  const note = document.createElement('p');
  note.textContent = `Whole season: ${names.map((s, i) => `${seasonName(s)} ${n(totals[i])}`).join(', ')} units.`;
  box.append(svg, note);
  numbers(box, ['Week', ...names.map(seasonName)], Array.from({ length: 26 }, (_, i) => [i + 1, ...names.map((s) => n(bySeason[s][i]))]));
}

// The discount in each week for two price rules, as steps: the line drops when the price drops.
// series: [{name, discounts: one share per week}], ours first.
export function priceSteps(box, weeks, series) {
  box.replaceChildren();
  legend(box, series.map((s) => s.name));
  const width = innerWidth < 700 ? 400 : 720, height = 330, left = 76, right = 14, top = 26, bottom = 46; // narrower drawing keeps phone text readable
  const step = (width - left - right) / weeks.length;
  const deepest = Math.max(0.5, ...series.flatMap((s) => s.discounts));
  const y = (d) => top + (d / deepest) * (height - top - bottom);
  const off = (d) => (d ? `${Math.round(d * 100)}% off` : 'Full price');
  const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, class: 'steps-chart', role: 'img', 'aria-label': `Discount in weeks ${weeks[0]} to ${weeks.at(-1)}, ${series[0].name} against ${series[1].name}` });
  for (let d = 0; d <= deepest + 0.001; d += 0.1) {
    svg.append(el('line', { x1: left, x2: width - right, y1: y(d), y2: y(d), class: 'grid' }), el('text', { x: left - 8, y: y(d) + 4, 'text-anchor': 'end' }, off(Math.round(d * 10) / 10)));
  }
  weeks.forEach((w, i) => svg.append(el('text', { x: left + (i + 0.5) * step, y: height - 24, 'text-anchor': 'middle' }, w)));
  svg.append(el('text', { x: left + (width - left - right) / 2, y: height - 6, 'text-anchor': 'middle' }, 'Week of season'));
  // The current rule is drawn first and dashed, so it still shows where both rules give the same discount.
  [1, 0].forEach((i) => {
    const path = series[i].discounts.map((d, w) => `${w ? 'L' : 'M'}${left + w * step},${y(d)}L${left + (w + 1) * step},${y(d)}`).join('');
    svg.append(el('path', { d: path, class: `price p${i}` }));
  });
  series.forEach(({ discounts }, i) => {
    const other = series[1 - i].discounts;
    let start = 0;
    for (let w = 1; w <= discounts.length; w++) {
      if (discounts[w] === discounts[start]) continue;
      const mid = Math.floor((start + w - 1) / 2), d = discounts[start];
      const same = other[mid] === d;
      if (!(i === 1 && other.slice(start, w).includes(d))) { // already named on our line
        const above = same || d < other[mid] || d >= deepest; // nothing below the deepest line but the week numbers
        svg.append(el('text', { x: left + ((start + w) / 2) * step, y: y(d) + (above ? -9 : 18), 'text-anchor': 'middle', class: 'steplabel' }, off(d)));
      }
      start = w;
    }
  });
  weeks.forEach((w, i) => {
    const area = el('rect', { x: left + i * step, y: top, width: step, height: height - top - bottom, class: 'hit' });
    hover(area, `Week ${w}: ${series.map((s) => `${s.name.toLowerCase()} ${off(s.discounts[i]).toLowerCase()}`).join(', ')}`);
    svg.append(area);
  });
  box.append(svg);
  numbers(box, ['Week', ...series.map((s) => s.name)], weeks.map((w, i) => [w, ...series.map((s) => off(s.discounts[i]))]));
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

// Speedometer: how much of a target has been reached. The dial runs to 120%, with a mark at 100%.
export function gauge(node, { actual, target }, title, targetName) {
  const pct = (100 * actual) / target;
  const point = (value, r) => {
    const a = Math.PI * (1 - Math.min(value, 120) / 120);
    return [110 + r * Math.cos(a), 112 - r * Math.sin(a)];
  };
  const arc = (to, cls) => el('path', { d: `M${point(0, 90)} A90 90 0 0 1 ${point(to, 90)}`, class: cls });
  const n = (x) => x.toLocaleString('en-IN');
  const svg = el('svg', { viewBox: '0 0 220 150', role: 'img', 'aria-label': `${title}: ${pct.toFixed(1)}% of ${targetName}` });
  const [x1, y1] = point(100, 76), [x2, y2] = point(100, 104), [nx, ny] = point(pct, 70);
  svg.append(arc(120, 'dial'), arc(pct, 'fill'), el('line', { x1, y1, x2, y2, class: 'mark' }),
    el('line', { x1: 110, y1: 112, x2: nx, y2: ny, class: 'needle' }), el('circle', { cx: 110, cy: 112, r: 6, class: 'hub' }),
    el('text', { x: 110, y: 142, 'text-anchor': 'middle', class: 'pct' }, `${pct.toFixed(1)}%`));
  const h = document.createElement('h3');
  h.textContent = title;
  const note = document.createElement('p');
  note.textContent = `Sold ${n(actual)} of ${n(target)} units (${targetName}). ` +
    (pct >= 100 ? `Target passed by ${(pct - 100).toFixed(1)}%.` : `${(100 - pct).toFixed(1)}% still to sell.`);
  node.replaceChildren(h, svg, note);
}
