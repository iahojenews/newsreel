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
const FONT = 'NRDisplay, sans-serif';

async function image(svg) {
  const i = new Image(); i.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); await i.decode(); return i;
}

function canvas(w, h) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

function fit(ctx, text, size, maxw, weight = 800) {
  let s = size; ctx.font = `${weight} ${s}px ${FONT}`;
  while (s > 12 && ctx.measureText(text).width > maxw) { s -= 2; ctx.font = `${weight} ${s}px ${FONT}`; }
  return s;
}

// a text label as a sprite (always faces the camera); `draw(text)` redraws it only when the text changes
function label(text, { size = 72, color = P.ink, w = 1024, h = 160, scale = 1, weight = 800 } = {}) {
  const c = canvas(w, h), ctx = c.getContext('2d'), tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
  sp.scale.set(scale * w / h, scale, 1); let last = null;
  sp.draw = t => {
    if (t === last) return; last = t; ctx.clearRect(0, 0, w, h);
    fit(ctx, t, size, w - 40, weight); ctx.fillStyle = '#' + color.getHexString(); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.shadowColor = 'rgba(2,4,24,.85)'; ctx.shadowBlur = 18; ctx.fillText(t, w / 2, h / 2 + 4); tex.needsUpdate = true;
  };
  sp.draw(text); return sp;
}

function studio(scene) {
  scene.environment = ENV; scene.environmentIntensity = .55;
  const key = new THREE.DirectionalLight(0xffe6c8, 2.4); key.position.set(5, 7, 8); scene.add(key);
  const rim = new THREE.DirectionalLight(P.primary, 3.2); rim.position.set(-7, 3, -6); scene.add(rim);
  const rim2 = new THREE.DirectionalLight(P.accent, 1.6); rim2.position.set(7, -2, -5); scene.add(rim2);
  scene.add(new THREE.AmbientLight(0xffffff, .25));
}

function shadow(w, d, y) {  // soft contact shadow under an object
  const c = canvas(256, 256), x = c.getContext('2d'), g = x.createRadialGradient(128, 128, 0, 128, 128, 128);
  g.addColorStop(0, 'rgba(0,0,0,.55)'); g.addColorStop(.55, 'rgba(0,0,0,.22)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  x.fillStyle = g; x.fillRect(0, 0, 256, 256);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = y; return m;
}

function camera(fov = 30) { return new THREE.PerspectiveCamera(fov, D.w / D.h, .1, 200); }

// ---------- spin: a hero object (phone or chip) that turns into view; items take their orbit on each word ----------
async function spin(s) {
  const scene = new THREE.Scene(), cam = camera(30), hero = new THREE.Group(), rnd = rng(hash(s.id));
  studio(scene); scene.add(hero);
  const ic = await image(s.icon);
  const metal = new THREE.MeshPhysicalMaterial({ color: P.surface, metalness: .8, roughness: .38, clearcoat: .7, clearcoatRoughness: .25 });
  let glow, H;
  if (s.shape === 'chip') {
    H = 2.6; const body = new THREE.Mesh(new RoundedBoxGeometry(4.6, .55, 4.6, 4, .14), new THREE.MeshPhysicalMaterial({ color: P.deep, metalness: .55, roughness: .42, clearcoat: .5 }));
    hero.add(body);
    const pin = new THREE.MeshStandardMaterial({ color: P.highlight, metalness: 1, roughness: .35 }), pg = new THREE.BoxGeometry(.18, .1, .5);
    for (let side = 0; side < 4; side++) for (let k = 0; k < 9; k++) {
      const m = new THREE.Mesh(pg, pin), o = -1.8 + k * .45, a = side * Math.PI / 2;
      m.position.set(Math.cos(a) * 2.5 - Math.sin(a) * o, -.12, Math.sin(a) * 2.5 + Math.cos(a) * o); m.rotation.y = -a + Math.PI / 2; hero.add(m);
    }
    const c = canvas(1024, 1024), x = c.getContext('2d');
    x.fillStyle = '#' + P.deep.getHexString(); x.fillRect(0, 0, 1024, 1024);
    x.strokeStyle = 'rgba(242,198,109,.35)'; x.lineWidth = 6;
    for (let k = 0; k < 14; k++) { const y = 60 + k * 64; x.beginPath(); x.moveTo(0, y); x.lineTo(150 + rnd() * 120, y); x.lineTo(260 + rnd() * 60, y + 40); x.stroke();
      x.beginPath(); x.moveTo(1024, y); x.lineTo(870 - rnd() * 120, y); x.lineTo(760 - rnd() * 60, y - 40); x.stroke(); }
    x.drawImage(ic, 312, 230, 400, 400); fit(x, s.name, 120, 760); x.fillStyle = '#' + P.highlight.getHexString(); x.textAlign = 'center'; x.fillText(s.name, 512, 800);
    const top = new THREE.Mesh(new THREE.PlaneGeometry(3.7, 3.7), new THREE.MeshPhysicalMaterial({ map: new THREE.CanvasTexture(c), roughness: .3, metalness: .2, clearcoat: 1, emissive: 0xffffff, emissiveIntensity: 0 }));
    top.material.map.colorSpace = THREE.SRGBColorSpace; top.material.emissiveMap = top.material.map;
    top.rotation.x = -Math.PI / 2; top.position.y = .28; hero.add(top); glow = top.material;
    hero.userData.base = { rx: .95, ry: -.5 };
    scene.add(shadow(9, 9, -1.4));
  } else {  // phone
    H = 3.1; hero.add(new THREE.Mesh(new RoundedBoxGeometry(3.0, 6.1, .36, 6, .42), metal));
    const c = canvas(512, 1024), x = c.getContext('2d'), g = x.createLinearGradient(0, 0, 512, 1024);
    g.addColorStop(0, '#0A86D8'); g.addColorStop(.6, '#3A1A96'); g.addColorStop(1, '#C2188F');
    x.beginPath(); x.roundRect(0, 0, 512, 1024, 70); x.fillStyle = g; x.fill();
    x.fillStyle = 'rgba(7,11,36,.9)'; x.beginPath(); x.roundRect(196, 26, 120, 34, 17); x.fill();
    x.drawImage(ic, 116, 300, 280, 280); fit(x, s.name, 76, 440); x.fillStyle = '#F7F8FC'; x.textAlign = 'center'; x.fillText(s.name, 256, 700);
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(2.76, 5.86), new THREE.MeshBasicMaterial({ map: tex, transparent: true }));
    scr.position.z = .185; hero.add(scr); glow = scr.material; hero.userData.base = { rx: .06, ry: -.38 };
    scene.add(shadow(6, 3, -3.6));
  }
  // orbiting items
  const items = (s.items || []).map((it, k) => ({ it, k }));
  const tiles = [];
  for (const { it, k } of items) {
    const g = new THREE.Group(), img = await image(it.icon), c = canvas(256, 256), x = c.getContext('2d');
    x.drawImage(img, 40, 40, 176, 176); const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
    const card = new THREE.Mesh(new RoundedBoxGeometry(1.5, 1.5, .26, 4, .22), new THREE.MeshPhysicalMaterial({ color: P.surface, metalness: .3, roughness: .3, clearcoat: 1, emissive: P.primary, emissiveIntensity: 0 }));
    const face = new THREE.Mesh(new THREE.PlaneGeometry(1.2, 1.2), new THREE.MeshBasicMaterial({ map: tex, transparent: true }));
    face.position.z = .14; g.add(card, face);
    const lb = label(it.label, { size: 70, scale: .62 }); lb.position.y = -1.25; g.add(lb);
    scene.add(g); tiles.push({ g, card, k });
  }
  const n = Math.max(tiles.length, 1), mk = s.marks.map(m => m - s.t);
  const update = lt => {
    const dur = s.end - s.t, b = hero.userData.base;
    // from-source: it rises from below with a full turn; the turn lands long (enter), the rise overshoots and settles
    const e = s.first ? 1 : ez('enter', (lt + .05) / (U.travel * 1.5)), r = s.first ? 1 : ez('settle', (lt + .05) / (U.travel * 1.2));
    hero.position.y = (1 - r) * -7 + .1 * Math.sin(lt * 1.1);
    hero.rotation.y = b.ry - (1 - e) * Math.PI * 2.2 + .28 * Math.sin(lt * .55);
    hero.rotation.x = b.rx + (1 - e) * .5; hero.rotation.z = s.shape === 'chip' ? 0 : -.05 + .04 * Math.sin(lt * .7);
    let flash = 0;
    for (const t of tiles) {
      const a = (mk[t.k] ?? mk[mk.length - 1]) - .15, p = s.first && a < .2 ? 1 : ez('settle', (lt - a) / U.slow), q = clamp(p);
      // from-source: each item comes out of the hero to its place beside it (even k on the left, odd on the right)
      const side = t.k % 2 ? 1 : -1, j = Math.floor(t.k / 2), rows = side < 0 ? Math.ceil(n / 2) : Math.floor(n / 2);
      const y = (rows > 1 ? (rows - 1) / 2 - j : 0) * 2.9 + (s.shape === 'chip' ? .8 : .3) + .18 * Math.sin(lt * 1.3 + t.k);
      t.g.position.set(side * 4.3 * p, y * p + (1 - q) * hero.position.y, -.4 + .5 * (1 - q) + .3 * Math.sin(lt * .9 + t.k * 2));
      t.g.scale.setScalar(Math.max(.2 + .8 * p, .001)); t.g.visible = lt >= a; t.g.lookAt(cam.position);
      const hit = punch(lt - a - U.slow * .6); t.card.material.emissiveIntensity = .9 * hit; flash = Math.max(flash, punch(lt - a));
    }
    if (!tiles.length && mk.length) flash = punch(lt - mk[0] + .05);
    if (glow.emissiveIntensity !== undefined) glow.emissiveIntensity = .35 * flash; else glow.color.setScalar(1 + .25 * flash);
    const z = 18.5 - 2 * ss(0, Math.max(dur, 1), lt);
    cam.position.set(1.2 * Math.sin(lt * .18), H * .55 + .6, z); frame(s, s.t + lt, cam, new THREE.Vector3(0, s.shape === 'chip' ? .2 : 0, 0));
  };
  return { scene, camera: cam, update };
}

// ---------- columns: a chart with depth; each column grows on its word and counts its value ----------
async function columns(s) {
  const scene = new THREE.Scene(), cam = camera(32); studio(scene);
  const n = s.items.length, max = Math.max(...s.items.map(i => i.num)), gap = 2.3, cols = [];
  const tones = [P.primary, P.accent, P.highlight, P.good, P.soft];
  const fc = canvas(512, 512), fx = fc.getContext('2d'), fg = fx.createRadialGradient(256, 256, 0, 256, 256, 256);
  fg.addColorStop(0, '#fff'); fg.addColorStop(.6, '#888'); fg.addColorStop(1, '#000'); fx.fillStyle = fg; fx.fillRect(0, 0, 512, 512);
  fx.strokeStyle = '#000'; fx.lineWidth = 3; for (let r = 40; r < 256; r += 44) { fx.beginPath(); fx.arc(256, 256, r, 0, Math.PI * 2); fx.stroke(); }
  for (let k = 0; k < 12; k++) { fx.beginPath(); fx.moveTo(256, 256); fx.lineTo(256 + 256 * Math.cos(k * Math.PI / 6), 256 + 256 * Math.sin(k * Math.PI / 6)); fx.stroke(); }
  const floor = new THREE.Mesh(new THREE.CircleGeometry(5.4, 64), new THREE.MeshPhysicalMaterial({ color: P.surface, metalness: .2, roughness: .45, clearcoat: .6, transparent: true, alphaMap: new THREE.CanvasTexture(fc), depthWrite: false }));
  floor.rotation.x = -Math.PI / 2; scene.add(floor);
  s.items.forEach((it, k) => {
    const geo = new RoundedBoxGeometry(1.5, 1, 1.5, 4, .14); geo.translate(0, .5, 0);
    const mat = new THREE.MeshPhysicalMaterial({ color: tones[k % tones.length], metalness: .15, roughness: .22, clearcoat: 1, emissive: tones[k % tones.length], emissiveIntensity: .12 });
    const m = new THREE.Mesh(geo, mat), x = (k - (n - 1) / 2) * gap; m.position.x = x; scene.add(m);
    const val = label('', { size: 96, scale: 1.05, color: P.ink }); scene.add(val);
    const name = label(it.label, { size: 64, scale: .62, color: P.soft }); name.position.set(x, -.55, 1.3); scene.add(name);
    cols.push({ m, mat, val, it, x, h: .35 + 4.4 * it.num / max });
  });
  const mk = s.marks.map(m => m - s.t);
  const update = lt => {
    const dur = s.end - s.t;
    cols.forEach((c, k) => {
      // grow: the column overshoots a little and settles (settle); its number counts up without passing the value (enter)
      const a = (mk[k] ?? mk[mk.length - 1]) - .1, g = s.first ? 1 : ez('settle', (lt - a) / U.travel), p = s.first ? 1 : Math.min(1, ez('enter', (lt - a) / U.travel));  // the count never passes the value
      c.m.scale.y = Math.max(.02, c.h * g); c.mat.emissiveIntensity = .12 + .5 * punch(lt - a - U.travel * .45);
      c.val.position.set(c.x, c.h * g + .7, .4); c.val.visible = p > .01;
      c.val.draw(c.it.pre + fmt(c.it.num * p, c.it.dec) + c.it.suf);
    });
    const a = -.55 + .4 * ss(0, Math.max(dur, 1), lt), r = 13 + n - 1.2 * ss(0, Math.max(dur, 1), lt);
    cam.position.set(Math.sin(a) * r, 3.6, Math.cos(a) * r); frame(s, s.t + lt, cam, new THREE.Vector3(0, 2.3, 0));
  };
  return { scene, camera: cam, update };
}

// ---------- swarm: particles that fly in and assemble into an icon while the camera dives in ----------
async function swarm(s) {
  const scene = new THREE.Scene(), cam = camera(40), rnd = rng(hash(s.id)), N = 4200;
  const img = await image(s.icon), S = 220, c = canvas(S, S), x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0, S, S); const px = x.getImageData(0, 0, S, S).data, pts = [];
  for (let y = 0; y < S; y += 2) for (let X = 0; X < S; X += 2) if (px[(y * S + X) * 4 + 3] > 120) pts.push([X, y]);
  if (!pts.length) pts.push([S / 2, S / 2]);
  const start = new Float32Array(N * 3), goal = new Float32Array(N * 3), pos = new Float32Array(N * 3), col = new Float32Array(N * 3), base = new Float32Array(N * 3), delay = new Float32Array(N), size = new Float32Array(N);
  const A = P.primary, B = P.accent, C = P.highlight, tmp = new THREE.Color();
  for (let i = 0; i < N; i++) {
    const [X, Y] = pts[Math.floor(rnd() * pts.length)], u = rnd() * 2 - 1, th = rnd() * Math.PI * 2, r = 7 + rnd() * 14, q = Math.sqrt(1 - u * u);
    goal.set([(X - S / 2) / S * 6.2 + (rnd() - .5) * .05, -(Y - S / 2) / S * 6.2 + .5 + (rnd() - .5) * .05, (rnd() - .5) * .6], i * 3);
    start.set([q * Math.cos(th) * r, u * r * .7, q * Math.sin(th) * r + 4], i * 3);
    const f = (X / S); tmp.copy(A).lerp(B, f); if (rnd() < .08) tmp.copy(C);
    base.set([tmp.r, tmp.g, tmp.b], i * 3); delay[i] = rnd() * .55; size[i] = .6 + rnd() * .9;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.setAttribute('size', new THREE.BufferAttribute(size, 1));
  const mat = new THREE.ShaderMaterial({
    uniforms: { k: { value: 190 * D.h / 800 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexColors: true,
    vertexShader: 'attribute float size;varying vec3 vC;uniform float k;void main(){vC=color;vec4 mv=modelViewMatrix*vec4(position,1.);gl_PointSize=size*k/-mv.z;gl_Position=projectionMatrix*mv;}',
    fragmentShader: 'varying vec3 vC;void main(){float d=length(gl_PointCoord-.5);float a=smoothstep(.5,.0,d);gl_FragColor=vec4(vC*a,a);}'
  });
  scene.add(new THREE.Points(geo, mat));
  let lb = null; if (s.label) { lb = label(s.label, { size: 76, scale: .85 }); lb.position.set(0, -3.55, 0); scene.add(lb); }
  const mk = s.marks.map(m => m - s.t), a0 = s.first ? -1.4 : mk[0] - .35;
  const update = lt => {
    let pulse = 0; for (let k = 1; k < mk.length; k++) pulse = Math.max(pulse, punch(lt - mk[k] + .05));
    const sc = 1 + .16 * pulse;
    for (let i = 0; i < N; i++) {
      const p = ez('settle', (lt - a0 - delay[i]) / (U.travel * 1.3)), sw = (1 - clamp(p)) * 2.6, j = i * 3;  // assemble
      const sx = start[j], sz = start[j + 2], cx = sx * Math.cos(sw) - sz * Math.sin(sw), cz = sx * Math.sin(sw) + sz * Math.cos(sw);
      const br = .06 * Math.sin(lt * 2.2 + i * .37) * p;
      pos[j] = cx + (goal[j] * sc - cx) * p + br; pos[j + 1] = start[j + 1] + (goal[j + 1] * sc - start[j + 1]) * p + br; pos[j + 2] = cz + (goal[j + 2] - cz) * p;
      const lit = 1 + .2 * p + .7 * pulse; col[j] = base[j] * lit; col[j + 1] = base[j + 1] * lit; col[j + 2] = base[j + 2] * lit;
    }
    geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
    if (lb) { const q = ss(a0 + 1.2, a0 + 1.8, lt); lb.material.opacity = q; lb.position.y = -3.55 - (1 - q) * .5; }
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
  await document.fonts.load(`800 64px ${FONT}`); await document.fonts.ready;
  for (const s of D.scenes) {
    const b = await KINDS[s.kind](s); b.s = s; b.ctx = document.getElementById(s.id + 'g').getContext('2d'); built.push(b);
    b.update(0); await R.compileAsync(b.scene, b.camera);
  }
  draw(0); const px = new Uint8Array(4); R.getContext().readPixels(0, 0, 1, 1, R.getContext().RGBA, R.getContext().UNSIGNED_BYTE, px);
  window.__nr3dDraw = draw; window.__nr3d.ok();
})().catch(e => window.__nr3d.no(e));
