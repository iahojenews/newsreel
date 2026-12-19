// newsreel 3D scenes, drawn with three.js (https://threejs.org, MIT License, Copyright 2010-2026 three.js authors).
// Every frame is a pure function of timeline time: HyperFrames seeks frames out of order and dispatches "hf-seek";
// we draw there, never from a frame loop or the clock. One WebGL renderer draws every 3D scene
// and each frame is copied into the scene's own 2D canvas, so the page never holds more than one WebGL context.
// Randomness comes from a PRNG seeded with the scene id.
import * as THREE from 'three';
import { RoomEnvironment } from './RoomEnvironment.js';
import { RoundedBoxGeometry } from './RoundedBoxGeometry.js';

const D = JSON.parse(document.getElementById('nr3d').textContent);
const P = Object.fromEntries(Object.entries(D.pal).map(([k, v]) => [k, new THREE.Color(v)]));
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ss = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
// the motion language (newsreel/motion.py): the same CustomEase curves the timeline registered, and its durations
const EZ = Object.fromEntries(['enter', 'exit', 'emphasis', 'settle', 'travel', 'drift'].map(n => [n, gsap.parseEase('nr-' + n)]));
const ez = (name, x) => EZ[name](clamp(x)), U = D.dur;
// an accent on something already on screen: punch up in `instant`, fall back in `quick` (motion.emphasize)
const punch = x => x < 0 ? 0 : x < U.instant ? ez('emphasis', x / U.instant) : 1 - ez('exit', (x - U.instant) / (U.quick * 2));
// the shot size, drawn by the camera: the scene's size, then each reframe from its word on (director.py)
const SIZE = { wide: [1.22, .09], medium: [1, 0], close: [.68, 0] };
function frame(s, time, cam, target) {
  let z = s.size; for (const [at, sz] of s.reframes) if (time >= at) z = sz;
  const [k, o] = SIZE[z] || SIZE.medium, off = s.fmt === 'episode' ? o : 0, d = cam.position.clone().sub(target);
  cam.position.copy(target).addScaledVector(d, k); const side = new THREE.Vector3(d.z, 0, -d.x).normalize().multiplyScalar(d.length() * k * off);
  cam.position.add(side); cam.lookAt(target.clone().add(side));  // wide: on the left third (episode)
}
const hash = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
function rng(seed) { let a = seed >>> 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const fmt = (v, d) => { const p = v.toFixed(d).split('.'); p[0] = p[0].replace(/\B(?=(\d{3})+$)/g, D.thousands); return p.join(D.decimal); };
const FONT = 'NRDisplay, sans-serif', BODY = 'NRBody, sans-serif';
// the look of the edit (newsreel/look.py): the story's accent pair, and the stage card in each material (.card, .m-glass,
// .m-paper: gradient top, gradient bottom, edge)
const ACC = s => (s.acc || [D.pal.primary, D.pal.accent]).map(c => new THREE.Color(c));
const rgba = (c, a) => { const h = c.getHex(); return `rgba(${h >> 16 & 255},${h >> 8 & 255},${h & 255},${a})`; };
const CARD = { solid: ['rgba(48,66,158,.97)', 'rgba(17,24,78,.98)', 'rgba(140,165,255,.5)'],
  glass: ['rgba(48,66,158,.66)', 'rgba(17,24,78,.58)', 'rgba(140,165,255,.6)'],
  paper: ['#F7F8FC', '#C7D0EE', 'rgba(140,165,255,.4)'] };

async function image(svg) {
  const i = new Image(); i.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); await i.decode(); return i;
}

function canvas(w, h) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

function fitf(ctx, text, size, maxw, weight = 800, font = FONT) {
  let s = size; ctx.font = `${weight} ${s}px ${font}`;
  while (s > 12 && ctx.measureText(text).width > maxw) { s -= 2; ctx.font = `${weight} ${s}px ${font}`; }
  return s;
}
const fit = (ctx, text, size, maxw, weight = 800) => fitf(ctx, text, size, maxw, weight);
// a small label in the diagrams' type (.dgl: body font, semi-bold), in ink: over the studio's glow the soft colour misses AA
const tag = (text, size, scale) => label(text, { size, scale, weight: 650, font: BODY, color: P.ink });

function tex(c) { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; }

// the face of a card as the stage draws it: the material's gradient, its edge, the inset light line, the icon
function face(img, s, W = 320, pad = .2) {
  const c = canvas(W, W), x = c.getContext('2d'), [a, b, line] = CARD[s.material] || CARD.solid, g = x.createLinearGradient(0, 0, W * .55, W);
  g.addColorStop(0, a); g.addColorStop(1, b);
  x.beginPath(); x.roundRect(4, 4, W - 8, W - 8, W * .13); x.fillStyle = g; x.fill(); x.lineWidth = 5; x.strokeStyle = line; x.stroke();
  x.beginPath(); x.moveTo(W * .16, 8); x.lineTo(W * .84, 8); x.lineWidth = 3; x.strokeStyle = 'rgba(255,255,255,.22)'; x.stroke();
  if (img) x.drawImage(img, W * pad, W * pad, W * (1 - 2 * pad), W * (1 - 2 * pad));
  return tex(c);
}
// the hot edge (.hot): the accent border and its glow, shown on the card's word
function hot(color, W = 320) {
  const c = canvas(W, W), x = c.getContext('2d');
  x.shadowColor = rgba(color, .8); x.shadowBlur = 22; x.beginPath(); x.roundRect(10, 10, W - 20, W - 20, W * .12);
  x.lineWidth = 7; x.strokeStyle = rgba(color, 1); x.stroke(); return tex(c);
}

// a text label as a sprite (always faces the camera); `draw(text)` redraws it only when the text changes
function label(text, { size = 72, color = P.ink, w = 1024, h = 160, scale = 1, weight = 800, font = FONT } = {}) {
  const c = canvas(w, h), ctx = c.getContext('2d'), tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
  sp.scale.set(scale * w / h, scale, 1); let last = null;
  sp.draw = t => {
    if (t === last) return; last = t; ctx.clearRect(0, 0, w, h);
    fitf(ctx, t, size, w - 40, weight, font); ctx.fillStyle = '#' + color.getHexString(); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.shadowColor = 'rgba(2,4,24,.85)'; ctx.shadowBlur = 18; ctx.fillText(t, w / 2, h / 2 + 4); tex.needsUpdate = true;
  };
  sp.draw(text); return sp;
}

// the studio of the edit: a soft key, the rim light in the story's accent (look.py: --rim), a second rim in acc2,
// and the specular sweep (look.sweep: light runs over the cards on arrival and on each accent, `travel`, .9 s)
function studio(scene, s) {
  const [A, B] = ACC(s);
  scene.environment = ENV; scene.environmentIntensity = .5;
  const key = new THREE.DirectionalLight(0xfff1e0, 2.1); key.position.set(5, 7, 8); scene.add(key);
  const rim = new THREE.DirectionalLight(A, 3.4); rim.position.set(-7, 3, -6); scene.add(rim);
  const rim2 = new THREE.DirectionalLight(B, 1.4); rim2.position.set(7, -2, -5); scene.add(rim2);
  scene.add(new THREE.AmbientLight(0xffffff, .22));
  const sw = new THREE.DirectionalLight(0xffffff, 0); scene.add(sw, sw.target);
  return times => lt => {  // the sweep at each of `times` (scene time)
    let best = 0, at = 0;
    for (const ts of times) { const q = (lt - ts) / .9; if (q > 0 && q < 1) { const k = Math.sin(Math.PI * q); if (k > best) { best = k; at = ez('travel', q); } } }
    sw.intensity = 5.5 * best; sw.position.set(-14 + 28 * at, 4, 9);
  };
}

function shadow(w, d, y) {  // soft contact shadow under an object; `lifted(m, k)` lengthens it with height (look.py: --lift)
  const c = canvas(256, 256), x = c.getContext('2d'), g = x.createRadialGradient(128, 128, 0, 128, 128, 128);
  g.addColorStop(0, 'rgba(0,0,0,.55)'); g.addColorStop(.55, 'rgba(0,0,0,.22)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  x.fillStyle = g; x.fillRect(0, 0, 256, 256);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = y; return m;
}
const lifted = (m, k) => { m.scale.setScalar(1 + .7 * k); m.material.opacity = 1 - .6 * clamp(k); };

function camera(fov = 30) { return new THREE.PerspectiveCamera(fov, D.w / D.h, .1, 200); }

// ---------- spin: a hero object (phone or chip) that turns into view; items take their place on each word ----------
async function spin(s) {
  const scene = new THREE.Scene(), cam = camera(30), hero = new THREE.Group(), rnd = rng(hash(s.id)), [A, B] = ACC(s);
  const sweep = studio(scene, s); scene.add(hero);
  const ic = await image(s.icon);
  let glow, H, shade;
  if (s.shape === 'chip') {
    H = 2.6; hero.add(new THREE.Mesh(new RoundedBoxGeometry(4.6, .55, 4.6, 4, .14), new THREE.MeshPhysicalMaterial({ color: P.deep, metalness: .55, roughness: .42, clearcoat: .5 })));
    const pin = new THREE.MeshStandardMaterial({ color: B, metalness: 1, roughness: .35 }), pg = new THREE.BoxGeometry(.18, .1, .5);
    for (let side = 0; side < 4; side++) for (let k = 0; k < 9; k++) {
      const m = new THREE.Mesh(pg, pin), o = -1.8 + k * .45, a = side * Math.PI / 2;
      m.position.set(Math.cos(a) * 2.5 - Math.sin(a) * o, -.12, Math.sin(a) * 2.5 + Math.cos(a) * o); m.rotation.y = -a + Math.PI / 2; hero.add(m);
    }
    // the top is a card of the stage: its material, the accent's traces, the icon in the accent, the name in ink
    const c = canvas(1024, 1024), x = c.getContext('2d'), [ga, gb, line] = CARD[s.material] || CARD.solid, g = x.createLinearGradient(0, 0, 560, 1024);
    x.fillStyle = '#' + P.deep.getHexString(); x.fillRect(0, 0, 1024, 1024); g.addColorStop(0, ga); g.addColorStop(1, gb);
    x.beginPath(); x.roundRect(10, 10, 1004, 1004, 90); x.fillStyle = g; x.fill(); x.lineWidth = 10; x.strokeStyle = line; x.stroke();
    x.strokeStyle = rgba(A, .32); x.lineWidth = 5;
    for (let k = 0; k < 14; k++) { const y = 60 + k * 64; x.beginPath(); x.moveTo(0, y); x.lineTo(150 + rnd() * 120, y); x.lineTo(260 + rnd() * 60, y + 40); x.stroke();
      x.beginPath(); x.moveTo(1024, y); x.lineTo(870 - rnd() * 120, y); x.lineTo(760 - rnd() * 60, y - 40); x.stroke(); }
    x.drawImage(ic, 312, 230, 400, 400); fit(x, s.name, 120, 760); x.fillStyle = s.material === 'paper' ? '#070B24' : '#F7F8FC'; x.textAlign = 'center'; x.fillText(s.name, 512, 800);
    const top = new THREE.Mesh(new THREE.PlaneGeometry(3.7, 3.7), new THREE.MeshPhysicalMaterial({ map: tex(c), roughness: .3, metalness: .2, clearcoat: 1, emissive: 0xffffff, emissiveIntensity: 0 }));
    top.material.emissiveMap = top.material.map;
    top.rotation.x = -Math.PI / 2; top.position.y = .28; hero.add(top); glow = top.material;
    hero.userData.base = { rx: .95, ry: -.5 };
    shade = shadow(9, 9, -1.4); scene.add(shade);
  } else {  // phone: the stage's phone (light bezel) with a glass card for a screen
    H = 3.1; hero.add(new THREE.Mesh(new RoundedBoxGeometry(3.0, 6.1, .36, 6, .42), new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#8FA4E8'), metalness: .85, roughness: .32, clearcoat: .7, clearcoatRoughness: .25 })));
    const c = canvas(512, 1024), x = c.getContext('2d'), [ga, gb, line] = CARD[s.material] || CARD.glass, g = x.createLinearGradient(0, 0, 300, 1024);
    x.beginPath(); x.roundRect(0, 0, 512, 1024, 70); x.fillStyle = '#0B1236'; x.fill(); g.addColorStop(0, ga); g.addColorStop(1, gb); x.fillStyle = g; x.fill();
    const halo = x.createRadialGradient(256, 440, 0, 256, 440, 260); halo.addColorStop(0, rgba(A, .3)); halo.addColorStop(1, rgba(A, 0));
    x.fillStyle = halo; x.fillRect(0, 100, 512, 700);
    x.lineWidth = 6; x.strokeStyle = line; x.beginPath(); x.roundRect(4, 4, 504, 1016, 66); x.stroke();
    x.fillStyle = 'rgba(7,11,36,.9)'; x.beginPath(); x.roundRect(196, 26, 120, 34, 17); x.fill();
    x.drawImage(ic, 136, 300, 240, 240); fit(x, s.name, 76, 440); x.fillStyle = s.material === 'paper' ? '#070B24' : '#F7F8FC'; x.textAlign = 'center'; x.fillText(s.name, 256, 660);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(2.76, 5.86), new THREE.MeshBasicMaterial({ map: tex(c), transparent: true }));
    scr.position.z = .185; hero.add(scr); glow = scr.material; hero.userData.base = { rx: .06, ry: -.38 };
    shade = shadow(6, 3, -3.6); scene.add(shade);
  }
  // the items: cards of the stage (its material, its edge), the hot edge in the accent on their word, a small label
  const tiles = [], hotTex = hot(A);
  for (const [k, it] of (s.items || []).entries()) {
    const g = new THREE.Group(), img = await image(it.icon);
    const body = new THREE.Mesh(new RoundedBoxGeometry(1.5, 1.5, .14, 4, .06), new THREE.MeshPhysicalMaterial({ color: P.deep, metalness: .3, roughness: .35, clearcoat: 1, transparent: s.material === 'glass', opacity: s.material === 'glass' ? .55 : 1 }));
    const fc = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.5), new THREE.MeshBasicMaterial({ map: face(img, s), transparent: true }));
    const hc = new THREE.Mesh(new THREE.PlaneGeometry(1.62, 1.62), new THREE.MeshBasicMaterial({ map: hotTex, transparent: true, opacity: 0, depthWrite: false }));
    fc.position.z = .075; hc.position.z = .08; g.add(body, fc, hc);
    const lb = tag(it.label, 64, .8); lb.position.y = -1.3; g.add(lb);
    scene.add(g); tiles.push({ g, hc, k });
  }
  const n = Math.max(tiles.length, 1), mk = s.marks.map(m => m - s.t);
  const lights = sweep([s.first ? .3 : .28, ...mk.map(m => m + (tiles.length ? U.slow * .6 : 0))]);
  const update = lt => {
    const dur = s.end - s.t, b = hero.userData.base;
    // from-source: it rises from below with a full turn; the turn lands long (enter), the rise overshoots and settles
    const e = s.first ? 1 : ez('enter', (lt + .05) / (U.travel * 1.5)), r = s.first ? 1 : ez('settle', (lt + .05) / (U.travel * 1.2));
    hero.position.y = (1 - r) * -7 + .1 * Math.sin(lt * 1.1);
    hero.rotation.y = b.ry - (1 - e) * Math.PI * 2.2 + .28 * Math.sin(lt * .55);
    hero.rotation.x = b.rx + (1 - e) * .5; hero.rotation.z = s.shape === 'chip' ? 0 : -.05 + .04 * Math.sin(lt * .7);
    lifted(shade, 1 - clamp(r));
    let flash = 0;
    for (const t of tiles) {
      const a = (mk[t.k] ?? mk[mk.length - 1]) - .15, p = s.first && a < .2 ? 1 : ez('settle', (lt - a) / U.slow), q = clamp(p);
      // from-source: each item comes out of the hero to its place beside it (even k on the left, odd on the right)
      const side = t.k % 2 ? 1 : -1, j = Math.floor(t.k / 2), rows = side < 0 ? Math.ceil(n / 2) : Math.floor(n / 2);
      const y = (rows > 1 ? (rows - 1) / 2 - j : 0) * 3.4 + (s.shape === 'chip' ? .8 : .3) + .18 * Math.sin(lt * 1.3 + t.k);
      t.g.position.set(side * 4.3 * p, y * p + (1 - q) * hero.position.y, -.4 + .5 * (1 - q) + .3 * Math.sin(lt * .9 + t.k * 2));
      t.g.scale.setScalar(Math.max(1.18 * (.2 + .8 * p), .001)); t.g.visible = lt >= a; t.g.lookAt(cam.position);
      t.hc.material.opacity = punch(lt - a - U.slow * .6); flash = Math.max(flash, punch(lt - a));
    }
    if (!tiles.length && mk.length) flash = punch(lt - mk[0] + .05);
    if (glow.emissiveIntensity !== undefined) glow.emissiveIntensity = .3 * flash; else glow.color.setScalar(1 + .2 * flash);
    lights(lt);
    const z = 18.5 - 2 * ss(0, Math.max(dur, 1), lt);
    cam.position.set(1.2 * Math.sin(lt * .18), H * .55 + .6, z); frame(s, s.t + lt, cam, new THREE.Vector3(0, s.shape === 'chip' ? .2 : 0, 0));
  };
  return { scene, camera: cam, update };
}

// ---------- columns: a chart with depth, drawn like the diagrams (#195): hairlines that draw themselves, the column
// in focus in the accent, the others quiet, the value counting up on its word ----------
async function columns(s) {
  const scene = new THREE.Scene(), cam = camera(32), [A] = ACC(s), sweep = studio(scene, s);
  const n = s.items.length, max = Math.max(...s.items.map(i => i.num)), gap = 2.3, cols = [], L = n * gap + 1.2;
  const focus = s.items.findIndex(i => i.num === max);
  // the hairlines: four faint levels and the baseline (scenes_diagram: FAINT, SOFT), from the left
  const lines = [];
  for (let g = 0; g <= 4; g++) {
    const geo = new THREE.PlaneGeometry(L, g ? .024 : .04); geo.translate(L / 2, 0, 0);
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: P.soft, transparent: true, opacity: g ? .4 : .9, depthWrite: false }));
    m.position.set(-L / 2, g ? (.35 + 4.4 * g / 4) : 0, g ? -1 : .9); scene.add(m); lines.push(m);
  }
  s.items.forEach((it, k) => {
    const geo = new RoundedBoxGeometry(1.5, 1, 1.5, 4, .1); geo.translate(0, .5, 0);
    const on = k === focus;
    const mat = new THREE.MeshPhysicalMaterial(on ? { color: A, metalness: .15, roughness: .24, clearcoat: 1, emissive: A, emissiveIntensity: .12 }
      : { color: P.soft, metalness: .1, roughness: .4, clearcoat: .6, transparent: true, opacity: .32, emissive: A, emissiveIntensity: 0, depthWrite: false });
    const m = new THREE.Mesh(geo, mat), x = (k - (n - 1) / 2) * gap; m.position.x = x; scene.add(m);
    const val = label('', { size: 96, scale: 1.0, color: on ? A : P.ink, weight: 750 }); scene.add(val);
    const name = tag(it.label, 60, .82); name.position.set(x, -.5, 1.3); scene.add(name);
    cols.push({ m, mat, val, it, x, on, h: .35 + 4.4 * it.num / max });
  });
  const mk = s.marks.map(m => m - s.t), lights = sweep([s.first ? .3 : .28, ...mk.map(m => m + U.travel * .45)]);
  const update = lt => {
    const dur = s.end - s.t;
    lines.forEach((m, g) => { m.scale.x = Math.max(s.first ? 1 : ez('enter', (lt - .05 * g) / U.slow), .001); });  // lines draw themselves
    cols.forEach((c, k) => {
      // grow: the column overshoots a little and settles (settle); its number counts up without passing the value (enter)
      const a = (mk[k] ?? mk[mk.length - 1]) - .1, g = s.first ? 1 : ez('settle', (lt - a) / U.travel), p = s.first ? 1 : Math.min(1, ez('enter', (lt - a) / U.travel));  // the count never passes the value
      c.m.scale.y = Math.max(.02, c.h * g); c.mat.emissiveIntensity = (c.on ? .12 : 0) + .5 * punch(lt - a - U.travel * .45);
      c.val.position.set(c.x, c.h * g + .7, .4); c.val.visible = p > .01;
      c.val.draw(c.it.pre + fmt(c.it.num * p, c.it.dec) + c.it.suf);
    });
    lights(lt);
    const a = -.55 + .4 * ss(0, Math.max(dur, 1), lt), r = 13 + n - 1.2 * ss(0, Math.max(dur, 1), lt);
    cam.position.set(Math.sin(a) * r, 3.6, Math.cos(a) * r); frame(s, s.t + lt, cam, new THREE.Vector3(0, 2.3, 0));
  };
  return { scene, camera: cam, update };
}

// ---------- swarm: particles that fly in and assemble into an icon while the camera dives in; they carry the
// headline's gradient (the story's acc to acc2, left to right) ----------
async function swarm(s) {
  const scene = new THREE.Scene(), cam = camera(40), rnd = rng(hash(s.id)), N = 4200;
  const img = await image(s.icon), S = 220, c = canvas(S, S), x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0, S, S); const px = x.getImageData(0, 0, S, S).data, pts = [];
  for (let y = 0; y < S; y += 2) for (let X = 0; X < S; X += 2) if (px[(y * S + X) * 4 + 3] > 120) pts.push([X, y]);
  if (!pts.length) pts.push([S / 2, S / 2]);
  const start = new Float32Array(N * 3), goal = new Float32Array(N * 3), pos = new Float32Array(N * 3), col = new Float32Array(N * 3), base = new Float32Array(N * 3), delay = new Float32Array(N), size = new Float32Array(N);
  const [A, B] = ACC(s), tmp = new THREE.Color();
  for (let i = 0; i < N; i++) {
    const [X, Y] = pts[Math.floor(rnd() * pts.length)], u = rnd() * 2 - 1, th = rnd() * Math.PI * 2, r = 7 + rnd() * 14, q = Math.sqrt(1 - u * u);
    goal.set([(X - S / 2) / S * 6.2 + (rnd() - .5) * .04, -(Y - S / 2) / S * 6.2 + .5 + (rnd() - .5) * .04, (rnd() - .5) * .3], i * 3);
    start.set([q * Math.cos(th) * r, u * r * .7, q * Math.sin(th) * r + 4], i * 3);
    tmp.copy(A).lerp(B, ss(.15, .85, X / S)); if (rnd() < .03) tmp.copy(P.ink);
    base.set([tmp.r, tmp.g, tmp.b], i * 3); delay[i] = rnd() * .55; size[i] = .55 + rnd() * .75;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.setAttribute('size', new THREE.BufferAttribute(size, 1));
  const mat = new THREE.ShaderMaterial({
    uniforms: { k: { value: 190 * D.h / 800 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexColors: true,
    vertexShader: 'attribute float size;varying vec3 vC;uniform float k;void main(){vC=color;vec4 mv=modelViewMatrix*vec4(position,1.);gl_PointSize=size*k/-mv.z;gl_Position=projectionMatrix*mv;}',
    fragmentShader: 'varying vec3 vC;void main(){float d=length(gl_PointCoord-.5);float a=smoothstep(.5,.0,d);gl_FragColor=vec4(vC*a,a);}'
  });
  scene.add(new THREE.Points(geo, mat));
  let lb = null; if (s.label) { lb = tag(s.label, 64, 1.0); lb.position.set(0, -3.5, 0); scene.add(lb); }
  const mk = s.marks.map(m => m - s.t), a0 = s.first ? -1.4 : mk[0] - .35;
  const update = lt => {
    let pulse = 0; for (let k = 1; k < mk.length; k++) pulse = Math.max(pulse, punch(lt - mk[k] + .05));
    const sc = 1 + .14 * pulse;
    for (let i = 0; i < N; i++) {
      const p = ez('settle', (lt - a0 - delay[i]) / (U.travel * 1.3)), sw = (1 - clamp(p)) * 2.6, j = i * 3;  // assemble
      const sx = start[j], sz = start[j + 2], cx = sx * Math.cos(sw) - sz * Math.sin(sw), cz = sx * Math.sin(sw) + sz * Math.cos(sw);
      const br = .04 * Math.sin(lt * 2.2 + i * .37) * p;
      pos[j] = cx + (goal[j] * sc - cx) * p + br; pos[j + 1] = start[j + 1] + (goal[j + 1] * sc - start[j + 1]) * p + br; pos[j + 2] = cz + (goal[j + 2] - cz) * p;
      const lit = .8 + .15 * p + .55 * pulse; col[j] = base[j] * lit; col[j + 1] = base[j + 1] * lit; col[j + 2] = base[j + 2] * lit;
    }
    geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
    if (lb) { const q = ss(a0 + 1.2, a0 + 1.8, lt); lb.material.opacity = q; lb.position.y = -3.5 - (1 - q) * .5; }
    const f = ez('travel', (lt - a0 + .3) / (U.travel * 2.2));  // the camera dives in while it assembles
    cam.position.set(2.2 * (1 - f) + .5 * Math.sin(lt * .3), .8 * (1 - f) + .2, 30 - 17.5 * f - .8 * ss(1, 8, lt)); frame(s, s.t + lt, cam, new THREE.Vector3(0, -.3, 0));
  };
  return { scene, camera: cam, update };
}

const KINDS = { spin, columns, swarm };
const R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
R.setPixelRatio(1); R.setSize(D.w, D.h, false); R.setClearColor(0x000000, 0);
R.outputColorSpace = THREE.SRGBColorSpace; R.toneMapping = THREE.NeutralToneMapping; R.toneMappingExposure = 1.05;
const ENV = new THREE.PMREMGenerator(R).fromScene(new RoomEnvironment(), .04).texture;
const built = [];

function draw(time) {
  for (const b of built) {
    if (time < b.s.t - .05 || time > b.s.end + .45) continue;
    b.update(Math.max(0, time - b.s.t)); R.render(b.scene, b.camera);
    b.ctx.clearRect(0, 0, D.w, D.h); b.ctx.drawImage(R.domElement, 0, 0);
  }
}

(async () => {
  await document.fonts.load(`800 64px ${FONT}`); await document.fonts.load(`600 28px ${BODY}`); await document.fonts.ready;
  for (const s of D.scenes) {
    const b = await KINDS[s.kind](s); b.s = s; b.ctx = document.getElementById(s.id + 'g').getContext('2d'); built.push(b);
    b.update(0); await R.compileAsync(b.scene, b.camera);
  }
  draw(0); const px = new Uint8Array(4); R.getContext().readPixels(0, 0, 1, 1, R.getContext().RGBA, R.getContext().UNSIGNED_BYTE, px);
  window.__nr3dDraw = draw; window.__nr3d.ok();
})().catch(e => window.__nr3d.no(e));
