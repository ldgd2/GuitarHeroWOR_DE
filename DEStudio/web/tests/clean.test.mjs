// Pruebas de la limpieza de tomas (capture/clean.js):  node DEStudio/web/tests/clean.test.mjs
import assert from 'node:assert/strict';
import { bodySigmas, cleanBody, cleanFace, cleanFrames } from '../src/capture/clean.js';
import { BODY_FULL, FACE_INDEX, FACE_KEYS, HAND_OFF, LM_COUNT, MIC_OFF } from '../src/capture/channels.js';

let n = 0;
const test = (name, fn) => { fn(); n++; console.log('ok', name); };
const STEP = 1000 / 60;
const frames = (N, f) => Array.from({ length: N }, (_, i) => ({ t: Math.round(i * STEP), p: [f(i)] }));

test('un fotograma mal detectado desaparece', () => {
  const F = frames(60, i => (i === 30 ? 5 : 0.2));
  const C = cleanFrames(F, 'p', [30], 1);
  assert.ok(Math.abs(C[30].p[0] - 0.2) < 1e-3, `pico: ${C[30].p[0]}`);
  assert.equal(F[30].p[0], 5, 'no toca el original');
});

test('sin retraso: el centro de una subida no se mueve', () => {
  const F = frames(120, i => (i < 60 ? 0 : 1));
  const C = cleanFrames(F, 'p', [35], 1);
  const cross = C.findIndex(f => f.p[0] >= 0.5);
  assert.ok(Math.abs(cross - 60) <= 1, `cruce en ${cross}`);
});

test('quita temblor', () => {
  const F = frames(240, i => Math.sin(i / 20) + (i % 2 ? 0.03 : -0.03));
  const C = cleanFrames(F, 'p', [35], 1);
  let e0 = 0, e1 = 0;
  for (let i = 20; i < 220; i++) { const s = Math.sin(i / 20); e0 += Math.abs(F[i].p[0] - s); e1 += Math.abs(C[i].p[0] - s); }
  assert.ok(e1 < e0 * 0.35, `error ${e1.toFixed(3)} vs ${e0.toFixed(3)}`);
});

test('un parpadeo (100 ms) sigue cerrando casi entero', () => {
  const b = FACE_INDEX.eyeBlinkLeft, br = FACE_INDEX.browInnerUp;
  const F = Array.from({ length: 60 }, (_, i) => {
    const v = new Array(FACE_KEYS.length).fill(0);
    v[b] = i >= 27 && i < 33 ? 1 : 0; v[br] = v[b];
    v[FACE_INDEX.yaw] = null;
    return { t: Math.round(i * STEP), v };
  });
  const C = cleanFace(F, 1);
  assert.ok(C[30].v[b] > 0.85, `parpado ${C[30].v[b]}`);
  assert.ok(C[30].v[br] < C[30].v[b], 'las cejas se suavizan mas');
  assert.equal(C[30].v[FACE_INDEX.yaw], null, 'los huecos siguen siendo huecos');
});

test('cuerpo: presencia de manos y micro intactos; fuerza 0 = tal cual', () => {
  const s = bodySigmas(MIC_OFF + 2);
  assert.equal(s[HAND_OFF.L], 0); assert.equal(s[HAND_OFF.R], 0); assert.equal(s[MIC_OFF], 0); assert.equal(s[MIC_OFF + 1], 0);
  assert.ok(s[0] > 0 && s[HAND_OFF.L + 1] > 0);
  const F = frames(10, i => i);
  assert.equal(cleanFrames(F, 'p', [35], 0), F);
});

test('cuerpo: mucho menos temblor quieto y despacio, y el rasgueo rapido casi entero', () => {
  let seed = 3; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 2;
  const N = 600, T = i => i * STEP;   // 10 s a 60/s
  // hombro (11): balanceo lento; muneca (16): 4 s quieta + 3 s rasgueo a 4 Hz de 12 cm + 3 s quieta
  const sh = i => 0.05 * Math.sin(T(i) / 1000 * 2 * Math.PI * 0.3);
  const wr = i => (T(i) > 4000 && T(i) < 7000 ? 0.06 * Math.sin(T(i) / 1000 * 2 * Math.PI * 4) : 0);
  const F = Array.from({ length: N }, (_, i) => {
    const p = new Array(BODY_FULL).fill(0);
    for (let k = 0; k < LM_COUNT; k++) p[k * 4 + 3] = 1;
    p[11 * 4] = sh(i) + 0.008 * rnd(); p[11 * 4 + 2] = 0.02 * rnd();
    p[16 * 4] = wr(i) + 0.008 * rnd(); p[16 * 4 + 2] = 0.02 * rnd();
    return { t: Math.round(T(i)), p };
  });
  const old = cleanFrames(F, 'p', bodySigmas(BODY_FULL).map((x, c) => (c < LM_COUNT * 4 && c % 4 !== 3 ? 35 : x)), 1), neu = cleanBody(F, 1);
  const err = (C, c, f, a, b) => { let e = 0, k = 0; for (let i = a; i < b; i++) { e += (C[i].p[c] - f(i)) ** 2; k++; } return Math.sqrt(e / k) * 1000; };
  const zero = () => 0;
  const e = {
    hombroX: [err(old, 44, sh, 30, N - 30), err(neu, 44, sh, 30, N - 30)],
    hombroZ: [err(old, 46, zero, 30, N - 30), err(neu, 46, zero, 30, N - 30)],
    munecaQuieta: [err(old, 64, wr, 30, 220), err(neu, 64, wr, 30, 220)],
    rasgueo: [err(old, 64, wr, 260, 400), err(neu, 64, wr, 260, 400)],
  };
  console.log('   error en mm (antes -> ahora):', Object.entries(e).map(([k, [a, b]]) => `${k} ${a.toFixed(1)} -> ${b.toFixed(1)}`).join(', '));
  assert.ok(e.hombroX[1] < e.hombroX[0] * 0.8, 'hombro menos temblor');
  assert.ok(e.hombroZ[1] < e.hombroZ[0] * 0.6, 'profundidad menos temblor');
  assert.ok(e.munecaQuieta[1] < e.munecaQuieta[0] * 0.8, 'muneca quieta menos temblor');
  assert.ok(e.rasgueo[1] < e.rasgueo[0], 'el rasgueo sale mas fiel que antes');
  // amplitud del rasgueo: no se lo come
  const amp = C => Math.max(...C.slice(300, 400).map(f => Math.abs(f.p[64])));
  assert.ok(amp(neu) > 0.06 * 0.85, `rasgueo ${amp(neu).toFixed(3)} de 0.06`);
});

console.log(`CLEAN_TEST OK (${n})`);
