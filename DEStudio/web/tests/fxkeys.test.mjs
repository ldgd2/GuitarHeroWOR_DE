// Pruebas de las claves de los efectos (camera/fxkeys.js):  node DEStudio/web/tests/fxkeys.test.mjs
import assert from 'node:assert/strict';
import { crossfade, dropChanKey, fkLines, fxAt, fxChannels, setChanKey, trackValue } from '../src/camera/fxkeys.js';

let n = 0;
const near = (a, b, msg, eps = 1e-6) => assert.ok(Math.abs(a - b) < eps, `${msg}: ${a} != ${b}`);
const test = (name, fn) => { fn(); n++; console.log('ok', name); };
const n3 = v => +(+v).toFixed(4);

test('canales: intensidad y ajustes numericos (sin colores ni listas)', () => {
  const ch = fxChannels({ type: 'chroma' }).map(c => c[0]);
  assert.deepEqual(ch, ['amount', 'shift', 'edge', 'angle']);
  assert.deepEqual(fxChannels({ type: 'bw' }).map(c => c[0]), ['amount', 'contrast']);
  assert.ok(!fxChannels({ type: 'tint' }).some(c => c[0] === 'col'));
});

test('curvas: suave, lineal y salto; fuera de las claves se mantiene', () => {
  const K = [{ t: 0, v: 0, ease: 'linear' }, { t: 1000, v: 1 }];
  near(trackValue(K, 500), 0.5, 'lineal');
  near(trackValue(K, -10), 0, 'antes'); near(trackValue(K, 5000), 1, 'despues');
  K[0].ease = 'smooth'; near(trackValue(K, 250), 0.15625, 'suave');
  K[0].ease = 'step'; near(trackValue(K, 999), 0, 'salto antes'); near(trackValue(K, 1000), 1, 'salto en la clave');
  assert.equal(trackValue([], 10), undefined);
});

test('fxAt: las claves mandan sobre la intensidad y los ajustes; el resto, los suyos', () => {
  const e = { type: 'bw', t: 10000, dur: 4000, amount: 0.3, params: { contrast: 0.5 } };
  assert.deepEqual(fxAt(e, 11000), { amount: 0.3, params: { contrast: 0.5, fin: 0, fout: 0 } });
  setChanKey(e, 'amount', 0, 0); setChanKey(e, 'amount', 2000, 1);
  e.keys.amount[0].ease = 'linear';
  near(fxAt(e, 11000).amount, 0.5, 'intensidad a mitad');
  near(fxAt(e, 11000).params.contrast, 0.5, 'ajuste sin claves');
  setChanKey(e, 'contrast', 0, 0.9);
  near(fxAt(e, 13000).params.contrast, 0.9, 'una sola clave');
});

test('setChanKey: limites del ajuste, sustituye en el mismo fotograma, dentro del efecto', () => {
  const e = { type: 'chroma', t: 0, dur: 3000 };
  setChanKey(e, 'shift', 100, 999);
  assert.equal(e.keys.shift[0].v, 40, 'maximo del ajuste');
  setChanKey(e, 'shift', 110, 5);
  assert.equal(e.keys.shift.length, 1);
  setChanKey(e, 'shift', 99999, 2);
  assert.equal(e.keys.shift[1].t, 3000, 'no sale del efecto');
  dropChanKey(e, 'shift', 0); dropChanKey(e, 'shift', 0);
  assert.equal(e.keys, undefined, 'sin nodos no quedan restos');
});

test('fundido cruzado: A baja y B sube en el solape', () => {
  const a = { type: 'bw', t: 0, dur: 6000, amount: 1 }, b = { type: 'sepia', t: 4000, dur: 6000, amount: 0.8 };
  assert.ok(crossfade(b, a));                          // el orden da igual
  near(fxAt(a, 4000).amount, 1, 'A al empezar'); near(fxAt(a, 6000).amount, 0, 'A al acabar');
  near(fxAt(b, 4000).amount, 0, 'B al empezar'); near(fxAt(b, 6000).amount, 0.8, 'B al acabar');
  near(fxAt(a, 5000).amount + fxAt(b, 5000).amount / 0.8, 1, 'suman lo mismo');
  assert.equal(crossfade({ type: 'bw', t: 0, dur: 100 }, { type: 'bw', t: 5000, dur: 100 }), false, 'sin solape');
});

test('lineas fk del .edfx (las que lee re-wor)', () => {
  const e = { type: 'chroma', t: 0, dur: 2000, keys: { amount: [{ t: 0, v: 0 }, { t: 1500, v: 1, ease: 'step' }], shift: [{ t: 10, v: 12.5, ease: 'linear' }], raro: [{ t: 0, v: 1 }] } };
  assert.deepEqual(fkLines(e, n3), ['fk amount 0 0 0', 'fk amount 1500 2 1', 'fk shift 10 1 12.5']);
  for (const l of fkLines(e, n3)) assert.match(l, /^fk [a-z]+ \d+ [012] -?[0-9.]+$/);
});

console.log(`FXKEYS_TEST OK (${n})`);
