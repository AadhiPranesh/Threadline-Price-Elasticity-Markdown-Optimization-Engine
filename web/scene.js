// The 3D clothes rail: one garment per product group, each with a price tag.
import * as THREE from 'three';

const SPACING = 2.3;
const COLOURS = ['#d9412b', '#24477a', '#c98a1b', '#2f6b55', '#6d4a7c'];

// Outlines drawn from the hanger down (y = 0 is the neck).
const OUTLINES = {
  'Topwear': [[-.25, 0], [-.75, -.18], [-1.0, -.75], [-.68, -.9], [-.55, -.62], [-.55, -1.75], [.55, -1.75], [.55, -.62], [.68, -.9], [1.0, -.75], [.75, -.18], [.25, 0], [0, -.16]],
  'Bottomwear': [[-.55, -.1], [-.72, -2.3], [-.2, -2.3], [0, -.95], [.2, -2.3], [.72, -2.3], [.55, -.1]],
  'Dresses': [[-.2, 0], [-.55, -.2], [-.34, -.9], [-.85, -2.25], [.85, -2.25], [.34, -.9], [.55, -.2], [.2, 0], [0, -.25]],
  'Outerwear': [[-.25, .02], [-.8, -.18], [-1.05, -1.75], [-.72, -1.8], [-.58, -.8], [-.62, -2.05], [.62, -2.05], [.58, -.8], [.72, -1.8], [1.05, -1.75], [.8, -.18], [.25, .02], [0, -.55]],
  'One-piece wear': [[-.22, 0], [-.6, -.2], [-.45, -1.1], [-.62, -2.35], [-.16, -2.35], [0, -1.5], [.16, -2.35], [.62, -2.35], [.45, -1.1], [.6, -.2], [.22, 0], [0, -.2]],
};

function garment(name, colour) {
  const shape = new THREE.Shape(OUTLINES[name].map(([x, y]) => new THREE.Vector2(x, y)));
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: .16, bevelSize: .05, bevelThickness: .07, bevelSegments: 3 });
  geometry.translate(0, 0, -.08);
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: colour, roughness: .85 }));
  mesh.position.y = -.42;
  mesh.castShadow = true;
  return mesh;
}

function rod(from, to, radius, material) {
  const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to);
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, a.distanceTo(b), 12), material);
  mesh.position.copy(a).add(b).multiplyScalar(.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.sub(a).normalize());
  return mesh;
}

function makeTag() {
  const canvas = document.createElement('canvas');
  canvas.width = 512; canvas.height = 300;
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture }));
  sprite.scale.set(1.45, .85, 1);
  return { canvas, texture, sprite };
}

function drawTag(tag, name, discount) {
  const c = tag.canvas.getContext('2d');
  c.clearRect(0, 0, 512, 300);
  c.fillStyle = discount ? '#d9412b' : '#fffaf1';
  c.strokeStyle = '#17202e';
  c.lineWidth = 8;
  c.beginPath(); c.roundRect(8, 8, 496, 284, 36); c.fill(); c.stroke();
  c.fillStyle = discount ? '#ffffff' : '#17202e';
  c.textAlign = 'center';
  c.font = '700 120px Fraunces, Georgia, serif';
  c.fillText(discount ? `${Math.round(discount * 100)}% off` : 'Full', 256, 160);
  c.font = '600 50px Inter, system-ui, sans-serif';
  c.fillText(name, 256, 250);
  tag.texture.needsUpdate = true;
}

export function createRail(canvas, names, onPick) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, .1, 100);

  scene.add(new THREE.HemisphereLight('#ffffff', '#b9a98f', 1.6));
  const sun = new THREE.DirectionalLight('#ffffff', 1.8);
  sun.position.set(3, 6, 8);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -8, right: 8, top: 5, bottom: -6 });
  scene.add(sun);

  const half = (names.length * SPACING) / 2;
  const steel = new THREE.MeshStandardMaterial({ color: '#8d8f96', metalness: .8, roughness: .3 });
  scene.add(rod([-half - .3, 0, 0], [half + .3, 0, 0], .07, steel));
  for (const x of [-half - .3, half + .3]) scene.add(rod([x, .1, 0], [x, -3.9, 0], .07, steel));
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 10), new THREE.ShadowMaterial({ opacity: .16 }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -3.9;
  floor.receiveShadow = true;
  scene.add(floor);

  const items = names.map((name, i) => {
    const group = new THREE.Group();
    group.position.x = -half + SPACING * (i + .5);
    const hook = new THREE.Mesh(new THREE.TorusGeometry(.13, .025, 8, 24, Math.PI * 1.5), steel);
    hook.position.y = -.02;
    group.add(hook, rod([0, -.15, 0], [0, -.3, 0], .025, steel),
      rod([0, -.3, 0], [-.6, -.55, 0], .03, steel), rod([0, -.3, 0], [.6, -.55, 0], .03, steel));
    const cloth = garment(name, COLOURS[i % COLOURS.length]);
    const tag = makeTag();
    tag.sprite.position.set(0, -3.35, .3);
    group.add(cloth, tag.sprite);
    group.traverse((o) => { o.userData.name = name; });
    scene.add(group);
    return { name, group, tag, discount: null, phase: i * 1.3, kick: 0, turn: 0 };
  });

  let selected = names[0], hovered = null, visible = true;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ray = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  const hit = (event) => {
    const box = canvas.getBoundingClientRect();
    pointer.set(((event.clientX - box.left) / box.width) * 2 - 1, -((event.clientY - box.top) / box.height) * 2 + 1);
    ray.setFromCamera(pointer, camera);
    return ray.intersectObjects(items.map((i) => i.group), true)[0]?.object.userData.name ?? null;
  };
  canvas.addEventListener('pointermove', (e) => { hovered = hit(e); canvas.style.cursor = hovered ? 'pointer' : 'default'; });
  canvas.addEventListener('pointerleave', () => { hovered = null; });
  canvas.addEventListener('click', (e) => { const name = hit(e); if (name) onPick(name); });

  function resize() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Pull back far enough to fit both the rail's width and its height.
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const distance = Math.max((half + .7) / (t * camera.aspect), 2.35 / t);
    camera.position.set(0, -1.2, distance);
    camera.lookAt(0, -1.85, 0);
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(canvas);
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  resize();

  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), .05), now = clock.elapsedTime;
    if (!visible) return;
    for (const item of items) {
      const on = item.name === selected, near = item.name === hovered;
      item.kick *= Math.exp(-dt * 2);
      item.group.rotation.z = still ? 0 : Math.sin(now * 1.4 + item.phase) * .015 + Math.sin(now * 7) * item.kick * .09;
      item.turn += ((on || near ? 0 : .55) - item.turn) * Math.min(1, dt * 6);
      item.group.rotation.y = item.turn;
      item.group.position.z += ((on ? .9 : near ? .4 : 0) - item.group.position.z) * Math.min(1, dt * 6);
      item.tag.sprite.material.rotation = still ? 0 : -item.group.rotation.z * 2;
    }
    renderer.render(scene, camera);
  });

  return {
    select(name) { selected = name; },
    setDiscounts(map) {
      for (const item of items) {
        const d = map[item.name] ?? 0;
        if (d === item.discount) continue;
        if (item.discount !== null) item.kick = 1;
        item.discount = d;
        drawTag(item.tag, item.name, d);
      }
    },
  };
}
