// 3D scenes for the inner pages. One small engine; each scene only places objects.
// The flat charts and tables stay on the page: they are the place to read exact values.
import * as THREE from 'three';

const RED = '#d9412b', BLUE = '#2a78d6', INK = '#17202e', PALE = '#cfc4ae', STEEL = '#8d8f96';
const GARMENTS = ['#d9412b', '#24477a', '#c98a1b', '#2f6b55', '#6d4a7c'];
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

const tip = document.createElement('div');
tip.className = 'tip3d';
tip.hidden = true;
document.body.append(tip);

function material(color, extra = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: .65, ...extra });
}

function label(text, { height = .42, color = INK, background = null, weight = 600 } = {}) {
  const canvas = document.createElement('canvas');
  const c = canvas.getContext('2d');
  const font = `${weight} 64px Inter, system-ui, sans-serif`;
  c.font = font;
  canvas.width = Math.ceil(c.measureText(text).width) + 40;
  canvas.height = 90;
  if (background) { c.fillStyle = background; c.beginPath(); c.roundRect(0, 0, canvas.width, 90, 20); c.fill(); }
  c.font = font;
  c.fillStyle = color;
  c.textAlign = 'center';
  c.textBaseline = 'middle';
  c.fillText(text, canvas.width / 2, 48);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map, transparent: true, depthTest: false }));
  sprite.scale.set((height * canvas.width) / canvas.height, height, 1);
  return sprite;
}

// A column standing on y = 0 whose height eases to its target.
function column(width, depth, color) {
  const geometry = new THREE.BoxGeometry(width, 1, depth);
  geometry.translate(0, .5, 0);
  const mesh = new THREE.Mesh(geometry, material(color));
  mesh.scale.y = .001;
  mesh.castShadow = true;
  mesh.userData.to = .001;
  return mesh;
}

function rod(a, b, radius, mat) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, a.distanceTo(b), 10), mat);
  mesh.position.copy(a).add(b).multiplyScalar(.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
  return mesh;
}

function release(object) {
  object.traverse((o) => {
    o.geometry?.dispose();
    o.material?.map?.dispose();
    o.material?.dispose();
  });
}

// Renderer, camera, lights, drag to turn, hover text, click, resize and pause when off screen.
function stage(canvas, { halfWidth, halfHeight, center, tilt = .22, turn = 0, spin = false, floor = 0 }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, .1, 200);
  scene.add(new THREE.HemisphereLight('#ffffff', '#b9a98f', 1.7));
  const sun = new THREE.DirectionalLight('#ffffff', 1.7);
  sun.position.set(4, 9, 7);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -10, right: 10, top: 8, bottom: -8 });
  scene.add(sun);
  if (floor !== null) {
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(40, 20), new THREE.ShadowMaterial({ opacity: .14, depthWrite: false }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = floor;
    ground.receiveShadow = true;
    scene.add(ground);
  }
  const root = new THREE.Group();
  root.rotation.y = turn;
  scene.add(root);

  const ray = new THREE.Raycaster(), pointer = new THREE.Vector2(), ticks = [];
  let drag = null, moved = 0, visible = true, touched = false;
  const pick = (e) => {
    const box = canvas.getBoundingClientRect();
    pointer.set(((e.clientX - box.left) / box.width) * 2 - 1, -((e.clientY - box.top) / box.height) * 2 + 1);
    ray.setFromCamera(pointer, camera);
    return ray.intersectObjects(root.children, true).map((h) => h.object).find((o) => o.userData.tip || o.userData.click);
  };
  canvas.addEventListener('pointerdown', (e) => { drag = e.clientX; moved = 0; touched = true; });
  addEventListener('pointerup', () => { drag = null; });
  canvas.addEventListener('pointermove', (e) => {
    if (drag !== null) {
      moved += Math.abs(e.clientX - drag);
      root.rotation.y = THREE.MathUtils.clamp(root.rotation.y + (e.clientX - drag) * .006, -1.1, 1.1);
      drag = e.clientX;
    }
    const hit = pick(e);
    canvas.style.cursor = hit?.userData.click ? 'pointer' : 'grab';
    tip.hidden = !hit?.userData.tip;
    if (!tip.hidden) {
      tip.textContent = hit.userData.tip;
      tip.style.left = `${Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8)}px`;
      tip.style.top = `${e.clientY + 14}px`;
    }
  });
  canvas.addEventListener('pointerleave', () => { tip.hidden = true; });
  canvas.addEventListener('click', (e) => { if (moved < 6) pick(e)?.userData.click?.(); });

  function resize() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const distance = Math.max(halfWidth / (t * camera.aspect), halfHeight / t) + 1;
    camera.position.set(0, center + Math.sin(tilt) * distance, Math.cos(tilt) * distance);
    camera.lookAt(0, center, 0);
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(canvas);
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  resize();

  const clock = new THREE.Clock();
  let time = 0;
  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), .05);
    if (!visible) return;
    time += dt;
    if (spin && !still && !touched) root.rotation.y = turn + Math.sin(time * .35) * .45;
    const ease = still ? 1 : Math.min(1, dt * 5);
    root.traverse((o) => { if (o.userData.to !== undefined) o.scale.y += (o.userData.to - o.scale.y) * ease; });
    for (const tick of ticks) tick(time, dt);
    renderer.render(scene, camera);
  });
  return { root, ticks };
}

// The plan page: the price in each week, our plan in front of the current rule.
function season(canvas) {
  const { root } = stage(canvas, { halfWidth: 6.2, halfHeight: 2.4, center: 1.1, tilt: .42, turn: -.18 });
  const weeks = Array.from({ length: 11 }, (_, i) => 16 + i);
  const at = (schedule, w) => schedule.find((s) => w >= s.first_week && w <= s.last_week)?.discount ?? 0;
  const rows = [[.55, RED, 'Our plan'], [-.55, PALE, 'Current rule']].map(([z, color, name]) => {
    const tag = label(name, { height: .36 });
    tag.position.set(-5.9, .25, z);
    root.add(tag);
    return weeks.map((w, i) => {
      const bar = column(.62, .62, color);
      bar.position.set(-4.3 + i * .92, 0, z);
      root.add(bar);
      return bar;
    });
  });
  weeks.forEach((w, i) => {
    const tag = label(`Wk ${w}`, { height: .3 });
    tag.position.set(-4.3 + i * .92, .05, 1.45);
    root.add(tag);
  });
  return ({ ours, current }) => [ours, current].forEach((schedule, r) => rows[r].forEach((bar, i) => {
    const d = at(schedule, weeks[i]);
    bar.userData.to = 2.6 * (1 - d);
    bar.userData.tip = `Week ${weeks[i]}, ${r ? 'current rule' : 'our plan'}: ${d ? `${Math.round(d * 100)}% off` : 'full price'}`;
  }));
}

// The ask page: a price tag that turns over and shows the first figure of each answer.
function swingTag(canvas) {
  const { root, ticks } = stage(canvas, { halfWidth: 2.6, halfHeight: 1.7, center: 0, tilt: 0, floor: null });
  const shape = new THREE.Shape();
  shape.moveTo(-2, -1); shape.lineTo(1.2, -1); shape.lineTo(2.1, 0); shape.lineTo(1.2, 1); shape.lineTo(-2, 1); shape.closePath();
  const hole = new THREE.Path();
  hole.absarc(1.35, 0, .17, 0, Math.PI * 2);
  shape.holes.push(hole);
  const body = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: .18, bevelSize: .06, bevelThickness: .06 }), material(RED));
  body.position.z = -.09;
  const card = new THREE.Group();
  card.add(body);
  let text = null, flip = 0;
  const write = (value) => {
    if (text) { card.remove(text); release(text); }
    text = label(value, { height: .95, color: '#ffffff', weight: 700 });
    text.position.set(-.45, 0, .25);
    card.add(text);
  };
  write('Ask me');
  root.add(card, rod(new THREE.Vector3(1.35, 0, 0), new THREE.Vector3(2.2, 1.7, 0), .02, material(STEEL)));
  ticks.push((time, dt) => {
    flip = flip < .02 ? 0 : flip * Math.exp(-dt * 6);
    card.rotation.y = flip + (still ? 0 : Math.sin(time * 1.1) * .25);
    card.rotation.z = still ? 0 : Math.sin(time * 1.7) * .04;
    if (text) text.visible = Math.cos(card.rotation.y) > .3;
  });
  return ({ value }) => { write(value); flip = still ? 0 : Math.PI * 2; };
}

// The data page: average units in each week of the season.
function weeks(canvas) {
  const { root } = stage(canvas, { halfWidth: 6.4, halfHeight: 2.3, center: 1.1, tilt: .36, turn: -.3, spin: true });
  return ({ week }) => {
    const max = Math.max(...week.map((d) => d.value));
    week.forEach((d, i) => {
      const color = d.label >= 23 ? '#8f2415' : d.label >= 18 ? RED : PALE;
      const bar = column(.34, .9, color);
      bar.position.set((i - 12.5) * .46, 0, 0);
      bar.userData.to = (d.value / max) * 2.8;
      bar.userData.tip = `Week ${d.label}: ${d.value.toFixed(2)} units on average`;
      root.add(bar);
      if (i % 5 === 0) {
        const tag = label(String(d.label), { height: .3 });
        tag.position.set((i - 12.5) * .46, .05, .9);
        root.add(tag);
      }
    });
  };
}

// The model page: how many more units each group sells at 30% off, from its elasticity.
function response(canvas) {
  const { root } = stage(canvas, { halfWidth: 5.2, halfHeight: 2.5, center: 1.3, tilt: .24, turn: -.25, spin: true });
  return ({ elasticity }) => elasticity.forEach((d, i) => {
    const rise = 100 * (Math.pow(.7, d.model) - 1);
    const x = (i - 2) * 2;
    const bar = column(1.05, 1.05, GARMENTS[i % GARMENTS.length]);
    bar.position.set(x, 0, 0);
    bar.userData.to = rise / 32;
    bar.userData.tip = `${d.label}: 30% off sells about ${Math.round(rise)}% more units (elasticity ${d.model})`;
    const value = label(`+${Math.round(rise)}%`, { height: .42, weight: 700 });
    value.position.set(x, rise / 32 + .35, 0);
    const name = label(d.label, { height: .3 });
    name.position.set(x, .05, 1.1);
    root.add(bar, value, name);
  });
}

// The optimisation page: every plan by extra stock (across), profit (up) and units sold (depth).
function cloud(canvas) {
  const { root } = stage(canvas, { halfWidth: 5, halfHeight: 3.1, center: 0, tilt: .2, turn: -.35, spin: true, floor: -3 });
  const holder = new THREE.Group();
  root.add(holder);
  return ({ plans, chosen, limit }) => {
    release(holder);
    holder.clear();
    const range = (key) => { const v = plans.map((p) => p[key]); return [Math.min(...v), Math.max(...v)]; };
    const scale = (key, half) => { const [a, b] = range(key); return (v) => ((v - a) / (b - a || 1) - .5) * 2 * half; };
    const x = scale('worst_season_extra_stock_pct', 4), y = scale('profit_change_pct', 2.4), z = scale('units_change_pct', 1.8);
    for (const p of plans) {
      const best = p.plan === chosen;
      const within = p.worst_season_extra_stock_pct <= limit;
      const dot = new THREE.Mesh(new THREE.SphereGeometry(best ? .26 : .1, 20, 16),
        material(best ? RED : within ? BLUE : '#9aa7b8', best ? { emissive: RED, emissiveIntensity: .35 } : {}));
      dot.position.set(x(p.worst_season_extra_stock_pct), y(p.profit_change_pct), z(p.units_change_pct));
      dot.castShadow = true;
      dot.userData.tip = `${p.plan.split(':')[0]}: profit ${p.profit_change_pct}%, extra stock ${p.worst_season_extra_stock_pct}%`;
      holder.add(dot);
    }
    const wall = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 5.4), new THREE.MeshBasicMaterial({ color: INK, transparent: true, opacity: .09, side: THREE.DoubleSide, depthWrite: false }));
    wall.rotation.y = Math.PI / 2;
    wall.position.x = x(limit);
    const line = material(STEEL);
    const corner = new THREE.Vector3(-4.3, -2.7, -2);
    holder.add(wall, rod(corner, new THREE.Vector3(4.3, -2.7, -2), .025, line), rod(corner, new THREE.Vector3(-4.3, 2.7, -2), .025, line),
      rod(corner, new THREE.Vector3(-4.3, -2.7, 2), .025, line));
    for (const [text, at] of [['More stock left →', [2.6, -3, -1.6]], ['More profit ↑', [-3.6, 2.95, -2]], ['Units sold', [-4.3, -2.95, 2.3]], [`${limit}% limit`, [x(limit), 2.95, 0]]]) {
      const tag = label(text, { height: .34 });
      tag.position.set(...at);
      holder.add(tag);
    }
  };
}

// The trust page: error with and without the price effect, season by season.
function duel(canvas) {
  const { root } = stage(canvas, { halfWidth: 4.8, halfHeight: 2.6, center: 1.35, tilt: .24, turn: -.22, spin: true });
  return ({ later }) => {
    const max = Math.max(...later.flatMap((d) => [d.model, d.baseline]));
    later.forEach((d, i) => {
      [['model', RED, 'with price', -.5], ['baseline', BLUE, 'without price', .5]].forEach(([key, color, name, dx]) => {
        const x = (i - 1) * 3 + dx, h = (d[key] / max) * 2.8;
        const bar = column(.8, .8, color);
        bar.position.set(x, 0, 0);
        bar.userData.to = h;
        bar.userData.tip = `${d.label}, ${name}: ${d[key]}% error`;
        const value = label(`${d[key]}%`, { height: .34 });
        value.position.set(x, h + .3, 0);
        root.add(bar, value);
      });
      const tag = label(d.label, { height: .36 });
      tag.position.set((i - 1) * 3, .05, 1);
      root.add(tag);
    });
  };
}

// The architecture page: the parts in order, with data moving along them.
function pipeline(canvas) {
  const { root, ticks } = stage(canvas, { halfWidth: 7, halfHeight: 2, center: .5, tilt: .34, turn: -.12, spin: true, floor: -.6 });
  const parts = [['Source data', 'Visuelle 2.0 fashion sales'], ['Scenario', 'Simulated prices, stock, costs'], ['Features', 'Facts known before the week'],
    ['Models', 'Poisson sales and elasticity'], ['Simulator', '124 markdown plans'], ['API', 'FastAPI and the agent'], ['Screens', 'Website and dashboard']];
  const points = parts.map((_, i) => new THREE.Vector3((i - 3) * 2.05, i % 2 ? 1.05 : .25, 0));
  parts.forEach(([name, note], i) => {
    const box = new THREE.Mesh(new THREE.BoxGeometry(1.05, .75, .75), material(i === 3 || i === 4 ? RED : '#24477a'));
    box.position.copy(points[i]);
    box.castShadow = true;
    box.userData.tip = `${name}: ${note}`;
    const tag = label(name, { height: .32 });
    tag.position.copy(points[i]).add(new THREE.Vector3(0, i % 2 ? .72 : -.66, .2));
    root.add(box, tag);
    ticks.push((time) => { box.rotation.y = still ? .3 : time * .5 + i; });
  });
  const dots = points.slice(1).map((to, i) => {
    root.add(rod(points[i], to, .025, material(STEEL)));
    const dot = new THREE.Mesh(new THREE.SphereGeometry(.11, 14, 10), material('#f2b233', { emissive: '#f2b233', emissiveIntensity: .5 }));
    root.add(dot);
    return { dot, from: points[i], to };
  });
  ticks.push((time) => dots.forEach(({ dot, from, to }, i) => dot.position.lerpVectors(from, to, still ? .5 : (time * .6 + i * .17) % 1)));
  return () => {};
}

// The documents page: a fan of sheets. Click one to open it.
function folders(canvas) {
  const { root, ticks } = stage(canvas, { halfWidth: 5.2, halfHeight: 2, center: 1.2, tilt: .14, floor: -.2 });
  let selected = null;
  const sheets = [];
  ticks.push((time, dt) => sheets.forEach((s) => {
    const up = s.name === selected ? .35 : 0;
    s.group.position.y += (up - s.group.position.y) * Math.min(1, dt * 6);
    s.group.rotation.y = still ? 0 : Math.sin(time * .9 + s.i) * .09;
  }));
  return ({ docs, open, current }) => {
    selected = current;
    if (sheets.length) return;
    docs.forEach((d, i) => {
      const group = new THREE.Group();
      const paper = new THREE.Mesh(new THREE.BoxGeometry(1.6, 2.1, .09), material('#fffaf1'));
      paper.position.y = 1.1;
      paper.castShadow = true;
      const band = new THREE.Mesh(new THREE.BoxGeometry(1.6, .45, .11), material(GARMENTS[i % GARMENTS.length]));
      band.position.y = 1.92;
      group.add(paper, band);
      for (let k = 0; k < 5; k++) {
        const text = new THREE.Mesh(new THREE.BoxGeometry(k % 2 ? .9 : 1.15, .06, .02), material(PALE));
        text.position.set(0, 1.45 - k * .22, .06);
        group.add(text);
      }
      const tag = label(d.title.replace(/ \(.*\)/, '').split(' ').slice(0, 2).join(' '), { height: .26 });
      tag.position.set(0, .15, .3);
      group.add(tag);
      group.traverse((o) => { o.userData.tip = d.title; o.userData.click = () => open(d); });
      group.position.x = (i - (docs.length - 1) / 2) * 2;
      root.add(group);
      sheets.push({ group, name: d.title, i });
    });
  };
}

const SCENES = { season, swingTag, weeks, response, cloud, duel, pipeline, folders };
const live = {};

// Build the scene the first time its page is shown, then only hand it new data.
export function draw(name, data) {
  const canvas = document.querySelector(`canvas[data-scene="${name}"]`);
  if (!canvas || live[name] === null) return;
  try {
    live[name] ??= SCENES[name](canvas);
    live[name](data);
  } catch (e) {
    console.warn(e);
    live[name] = null;
    canvas.closest('figure').hidden = true; // the flat charts below still show everything
  }
}
