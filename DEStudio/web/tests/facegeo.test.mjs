// Pruebas de la malla del rostro (capture/faceGeo.js) y de su uso en el rig:  node DEStudio/web/tests/facegeo.test.mjs
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { geoPoints, measureGeo, GEO_ROT, GEO_V1_COUNT, sideWeights, fuseFace } from '../src/capture/faceGeo.js';
import { FACE_KEYS, legacyFrame } from '../src/capture/channels.js';
import { applyFaceRig, FB } from '../src/rig/faceRig.js';

let n = 0;
const test = (name, fn) => { fn(); n++; console.log('ok', name); };
const near = (a, b, eps, msg) => assert.ok(Math.abs(a - b) <= eps, `${msg}: ${a} vs ${b}`);
const W = 1920, H = 1080;

// cara sintetica en el marco de la cabeza (mm: +X izq. del cantante, +Y arriba, +Z delante)
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5);
const base = Array.from({ length: 478 }, () => new THREE.Vector3(rnd() * 100, rnd() * 120, 20 + rnd() * 30));
base[33].set(-47.5, 30, 10); base[263].set(47.5, 30, 10); base[10].set(0, 85, 25); base[152].set(0, -65, 25);
base[133].set(-15, 30, 18); base[362].set(15, 30, 18); base[468].set(-31, 30, 22); base[473].set(31, 30, 22);

// a la imagen: x derecha = izquierda del cantante, y hacia abajo, z al fondo; 2 px/mm; cabeza girada y escalada
function toImage(pts, { yaw = 0, pitch = 0, roll = 0, scale = 1, dx = 0, dy = 0 } = {}) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, yaw, roll, 'YXZ'));
  return pts.map(p => {
    const r = p.clone().applyQuaternion(q).multiplyScalar(2 * scale);
    return { x: (W / 2 + dx + r.x) / W, y: (H / 2 + dy - r.y) / H, z: -r.z / W };
  });
}
const move = (pts, idx, d) => { const o = pts.map(p => p.clone()); for (const i of [].concat(idx)) o[i].add(d); return o; };

const NEU = geoPoints(toImage(base), W, H);
const POSE = { yaw: 0.35, pitch: -0.2, roll: 0.1, scale: 1.3, dx: 120, dy: -60 };

test('sin gesto: todo ~0 aunque la cabeza gire, se acerque y se mueva', () => {
  const g = measureGeo(geoPoints(toImage(base, POSE), W, H), NEU);
  for (const [k, v] of Object.entries(g)) near(v, 0, 0.05, k);
});

test('comisura, ceja e iris: los mm y grados que se movieron', () => {
  let f = move(base, 291, new THREE.Vector3(5, 3, -2));
  f = move(f, [334, 293, 300], new THREE.Vector3(0, 6, 0));
  f = move(f, 473, new THREE.Vector3(3, 0, 0));
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.mouthL.x'], 5, 0.05, 'comisura x'); near(g['g.mouthL.y'], 3, 0.05, 'comisura y'); near(g['g.mouthL.z'], -2, 0.05, 'comisura z');
  near(g['g.mouthR.x'], 0, 0.05, 'la otra comisura quieta');
  near(g['g.browL.y'], 6, 0.05, 'ceja'); near(g['g.browR.y'], 0, 0.05, 'la otra ceja');
  near(g['g.eyeL.y'], THREE.MathUtils.radToDeg(Math.asin(3 / 12)), 0.1, 'iris izq.'); near(g['g.eyeR.y'], 0, 0.05, 'iris der.');
});

test('mandibula: el angulo, y el labio de abajo sin contar dos veces', () => {
  const piv = new THREE.Vector3(0, -65 + 70, 25 - 85), rq = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), THREE.MathUtils.degToRad(15));
  const jaw = [152, 17, 16, 314, 315, 84, 85];
  const f = base.map((p, i) => (jaw.includes(i) ? p.clone().sub(piv).applyQuaternion(rq).add(piv) : p.clone()));
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.jaw.o'], 15, 0.1, 'apertura');
  near(g['g.lipLoMid.y'], 0, 0.1, 'labio inferior: solo lo que no hace la mandibula');
  near(g['g.lipUpMid.y'], 0, 0.05, 'labio superior quieto');
});

test('parpados y mandibula adelante', () => {
  let f = move(base, 386, new THREE.Vector3(0, -6, 0));          // parpado de arriba izq. baja 6 mm
  f = move(f, 145, new THREE.Vector3(0, 3, 0));                  // el de abajo der. sube 3 mm
  let g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.lidUpL.r'], 30, 0.2, 'cierra el de arriba'); near(g['g.lidUpR.r'], 0, 0.05, 'el otro quieto');
  near(g['g.lidLoR.r'], -THREE.MathUtils.radToDeg(Math.asin(3 / 12)), 0.2, 'sube el de abajo');
  const jaw = [152, 17, 16, 314, 315, 84, 85];
  f = move(base, jaw, new THREE.Vector3(0, 0, 4));
  g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.jaw.f'], 4, 0.1, 'adelanto'); near(g['g.jaw.o'], 0, 0.2, 'sin abrir');
  near(g['g.lipLoMid.z'], 0, 0.1, 'el labio no lo cuenta dos veces');
});

test('tomas antiguas y del telefono: la malla queda vacia (no "en reposo")', () => {
  const v = legacyFrame([0.5, 0, 0, 0, 0, 0, 0, 0, 0]);
  assert.equal(v.length, FACE_KEYS.length);
  assert.equal(v[FACE_KEYS.indexOf('g.mouthL.x')], null);
  assert.equal(geoPoints(new Array(468).fill({ x: 0, y: 0, z: 0 }), W, H), null, 'sin iris no hay malla');
});

test('rig: la comisura y el ojo siguen a la malla; con Malla 0, solo los gestos', () => {
  const rig = () => {
    const root = new THREE.Object3D(), bones = [];
    for (let i = 0; i < 128; i++) bones[i] = new THREE.Object3D();
    root.add(bones[FB.head]);
    for (let i = 63; i <= 92; i++) bones[FB.head].add(bones[i]);
    return { root, bones };
  };
  const v = Object.fromEntries(FACE_KEYS.map(k => [k, k.startsWith('g.') ? 0 : 0]));
  v['g.mouthL.x'] = 5; v['g.mouthL.tx'] = 5; v['g.eyeL.y'] = 10;
  const c = rig();
  applyFaceRig(c, v, { geo: 1, soft: 0, sym: 0, expr: 0 });
  near(c.bones[FB.mouthL].position.x * 1000, 5, 1e-6, 'comisura +X (mm)');
  const ce = rig(); applyFaceRig(ce, v, { geo: 1, soft: 0, sym: 0, expr: 1 });
  near(ce.bones[FB.mouthL].position.x * 1000, 15, 1e-6, 'con Expresividad 1, a escala del juego (x3)');
  near(c.bones[FB.mouthR].position.x, 0, 1e-9, 'la otra quieta');
  const fwd = new THREE.Vector3(0, 0, 1).applyQuaternion(c.bones[FB.eyeL].quaternion);
  assert.ok(fwd.x > 0.15, `el ojo izq. mira a su izquierda (${fwd.x})`);
  const c3 = rig(), v3 = { ...v, 'g.lidUpL.r': 30, 'g.lidUpR.r': 0, 'g.lidLoL.r': 0, 'g.lidLoR.r': 0 };
  applyFaceRig(c3, v3, { geo: 1, soft: 0, sym: 0, lidGain: 1 });
  const dn = new THREE.Vector3(0, 0, 1).applyQuaternion(c3.bones[FB.lidUpL].quaternion);
  near(THREE.MathUtils.radToDeg(Math.asin(-dn.y)), 30, 0.5, 'parpado izq. cerrado 30 grados');
  near(c3.bones[FB.lidUpR].quaternion.w, 1, 1e-9, 'el otro abierto');
  const c2 = rig();
  applyFaceRig(c2, v, { geo: 0, soft: 0, sym: 0 });
  near(c2.bones[FB.mouthL].position.x, 0, 1e-9, 'sin malla no se mueve');
});

const patch = name => GEO_ROT.find(g => g[0] === name)[1];
const turn = (pts, idx, axis, deg) => {   // gira esos puntos alrededor de su centro
  const c = idx.reduce((a, i) => a.add(pts[i]), new THREE.Vector3()).divideScalar(idx.length);
  const q = new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(deg));
  return pts.map((p, i) => (idx.includes(i) ? p.clone().sub(c).applyQuaternion(q).add(c) : p.clone()));
};

test('giro de parches: labio de arriba curvado y ceja inclinada', () => {
  let f = turn(base, patch('lipUpMid'), new THREE.Vector3(1, 0, 0), 12);
  f = turn(f, patch('browL'), new THREE.Vector3(0, 0, 1), -8);
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.lipUpMid.rx'], 12, 0.15, 'labio rx'); near(g['g.lipUpMid.ry'], 0, 0.15, 'labio ry'); near(g['g.lipUpMid.rz'], 0, 0.15, 'labio rz');
  near(g['g.browL.rz'], -8, 0.15, 'ceja rz'); near(g['g.browR.rz'], 0, 0.05, 'la otra ceja');
  const g0 = measureGeo(geoPoints(toImage(base, POSE), W, H), NEU);
  for (const [b] of GEO_ROT) for (const a of ['rx', 'ry', 'rz']) near(g0[`g.${b}.${a}`], 0, 0.05, `${b}.${a} en reposo`);
});

test('giro de parches: el labio de abajo no cuenta el giro de la mandibula', () => {
  const piv = new THREE.Vector3(0, -65 + 70, 25 - 85), rq = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), THREE.MathUtils.degToRad(15));
  const jaw = new Set([152, 16, 84, 85, 314, 315, ...patch('lipLoMid')]);
  const f = base.map((p, i) => (jaw.has(i) ? p.clone().sub(piv).applyQuaternion(rq).add(piv) : p.clone()));
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  near(g['g.jaw.o'], 15, 0.1, 'apertura');
  near(g['g.lipLoMid.rx'], 0, 0.2, 'sin giro propio');
});

test('calibracion anterior (sin los puntos de los parches): lo demas sigue, sin giros', () => {
  const old = NEU.slice(0, GEO_V1_COUNT * 3);
  const f = move(base, 291, new THREE.Vector3(5, 0, 0));
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), old);
  assert.ok(g, 'mide');
  assert.equal(g['g.lipUpMid.rx'], undefined);
});

test('rig: giro del parche y labio de abajo que gira con la mandibula', () => {
  const root = new THREE.Object3D(), bones = [];
  for (let i = 0; i < 128; i++) bones[i] = new THREE.Object3D();
  root.add(bones[FB.head]);
  for (let i = 63; i <= 92; i++) bones[FB.head].add(bones[i]);
  const c = { root, bones };
  const v = Object.fromEntries(FACE_KEYS.map(k => [k, 0]));
  v['g.lipUpMid.rx'] = 10; v['g.jaw.o'] = 10.6;
  applyFaceRig(c, v, { geo: 1, soft: 0, sym: 0 });
  const ang = q => THREE.MathUtils.radToDeg(2 * Math.acos(Math.min(1, Math.abs(q.w))));
  near(ang(bones[FB.lipUpMid].quaternion), 10, 0.05, 'labio de arriba (soft 0: sin zona muerta)');
  near(ang(bones[FB.lipLoMid].quaternion), 10, 0.05, 'labio de abajo gira con la mandibula');
  near(ang(bones[FB.mouthL].quaternion), 0, 1e-6, 'la comisura no gira');
  const c2 = { root: new THREE.Object3D(), bones: bones.map(() => new THREE.Object3D()) };
  c2.root.add(c2.bones[FB.head]); for (let i = 63; i <= 92; i++) c2.bones[FB.head].add(c2.bones[i]);
  applyFaceRig(c2, v, { geo: 1, soft: 0, sym: 0, geoRot: 0 });
  near(ang(c2.bones[FB.lipUpMid].quaternion), 0, 1e-6, 'con Giro 0 no gira');
});

test('boca abierta: el labio de abajo va donde lo midio la malla (total), no donde lo deja la bisagra', () => {
  const piv = new THREE.Vector3(0, -65 + 70, 25 - 85), rq = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), THREE.MathUtils.degToRad(15));
  const jaw = new Set([152, 16, 17, 84, 85, 314, 315, ...patch('lipLoMid')]);
  const f = base.map((p, i) => (jaw.has(i) ? p.clone().sub(piv).applyQuaternion(rq).add(piv) : p.clone()));
  const g = measureGeo(geoPoints(toImage(f, POSE), W, H), NEU);
  const n0 = [17, 16].reduce((a, i) => a.add(base[i]), new THREE.Vector3()).divideScalar(2);
  const n1 = n0.clone().sub(piv).applyQuaternion(rq).add(piv).sub(n0);
  near(g['g.lipLoMid.ty'], n1.y, 0.1, 'total y'); near(g['g.lipLoMid.tz'], n1.z, 0.1, 'total z');
  const root = new THREE.Object3D(), bones = [];
  for (let i = 0; i < 128; i++) bones[i] = new THREE.Object3D();
  root.add(bones[FB.head]); for (let i = 63; i <= 92; i++) bones[FB.head].add(bones[i]);
  bones[FB.jaw].position.set(0, 0.03, -0.02);   // bisagra del modelo distinta de la estimada
  const v = Object.fromEntries(FACE_KEYS.map(k => [k, typeof g[k] === 'number' ? g[k] : 0]));
  applyFaceRig({ root, bones }, v, { geo: 1, soft: 0, sym: 0 });
  near(bones[FB.lipLoMid].position.y * 1000, n1.y, 0.3, 'labio de abajo en y (mm)');
  near(bones[FB.lipLoMid].position.z * 1000, n1.z, 0.3, 'labio de abajo en z (mm)');
});

test('varias camaras: cada lado lo pone la camara que lo ve de frente', () => {
  const front = geoPoints(toImage(base), W, H);
  const left = geoPoints(toImage(base, { yaw: -0.7 }), W, H), right = geoPoints(toImage(base, { yaw: 0.7 }), W, H);
  const wf = sideWeights(front), wl = sideWeights(left), wr = sideWeights(right);
  near(wf.L, wf.R, 1e-6, 'de frente: igual los dos lados');
  assert.ok((wl.L > wl.R) !== (wr.L > wr.R), 'las camaras de los lados ven mejor lados opuestos');
  const better = wl.L > wl.R ? 'izq' : 'der';
  const A = { 'g.browL.y': 4, 'g.browR.y': 0, 'g.jaw.o': 10 }, B = { 'g.browL.y': 0, 'g.browR.y': 4, 'g.jaw.o': 12 };
  const fz = fuseFace([{ v: A, w: wl }, { v: B, w: wr }]);
  if (better === 'izq') { assert.ok(fz['g.browL.y'] > 2 && fz['g.browR.y'] > 2, 'cada ceja de la camara que la ve'); }
  else { assert.ok(fz['g.browL.y'] < 2 && fz['g.browR.y'] < 2, 'cada ceja de la camara que la ve'); }
  near(fz['g.jaw.o'], 11, 0.01, 'centro: media');
  assert.deepEqual(fuseFace([{ v: A, w: wf }]), A, 'una sola camara: igual que antes');
});

console.log(`FACEGEO_TEST OK (${n})`);
