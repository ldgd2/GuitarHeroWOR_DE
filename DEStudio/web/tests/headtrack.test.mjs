// Pruebas del seguimiento de la cabeza sin cara (capture/headTrack.js):  node DEStudio/web/tests/headtrack.test.mjs
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { AXES, fuseQuats, HeadTracker, poseHeadQuat } from '../src/capture/headTrack.js';

let n = 0;
const test = (name, fn) => { fn(); n++; console.log('ok', name); };
const D = THREE.MathUtils.degToRad;
const angDeg = (a, b) => THREE.MathUtils.radToDeg(2 * Math.acos(Math.min(1, Math.abs(new THREE.Quaternion(...a).dot(new THREE.Quaternion(...b))))));

// cabeza de prueba en coordenadas de la camara de la cara (y arriba, z hacia la camara)
const HEAD = { 0: [0, -0.02, 0.10], 2: [0.03, 0.02, 0.07], 5: [-0.03, 0.02, 0.07], 7: [0.075, 0, 0], 8: [-0.075, 0, 0], 9: [0.02, -0.06, 0.08], 10: [-0.02, -0.06, 0.08] };
const REST = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, Math.PI, 0));   // la cara mira a la camara
// puntos del cuerpo con la cabeza girada q, en los ejes del cuerpo (y abajo, z al fondo)
function poseOf(q) {
  const w = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0, visibility: 1 }));
  for (const [i, p] of Object.entries(HEAD)) {
    const v = new THREE.Vector3(...p).applyQuaternion(q);
    w[i] = { x: v.x, y: -v.y, z: -v.z, visibility: 1 };
  }
  return w;
}
const turn = (y, x, z = 0) => new THREE.Quaternion().setFromEuler(new THREE.Euler(D(x), D(y), D(z), 'YXZ')).premultiply(REST.clone()).normalize();
const arr = q => [q.x, q.y, q.z, q.w];

test('aprende los ejes del cuerpo y sigue la cabeza cuando se pierde la cara', () => {
  const t = new HeadTracker();
  let ts = 0;
  // girando la cabeza con la cara a la vista (para que elija los ejes)
  for (let k = 0; k < 120; k++) {
    const q = turn(25 * Math.sin(k / 9), 15 * Math.sin(k / 13), 8 * Math.sin(k / 17));
    t.update(ts += 33, arr(q), 1, poseHeadQuat(poseOf(q)));
  }
  assert.equal(JSON.stringify(AXES[t.axes]), JSON.stringify([-1, 1, 1]), 'ejes del cuerpo: y y z al reves');
  // mira abajo 50 grados y a un lado 70: la cara ya no se ve, solo el cuerpo
  for (const [y, x] of [[0, 50], [70, 10], [-60, 35]]) {
    const q = turn(y, x);
    const r = t.update(ts += 33, null, 0, poseHeadQuat(poseOf(q)));
    assert.equal(r.src, 'pose');
    assert.ok(angDeg(r.q, arr(q)) < 0.5, `giro ${y}/${x}: error ${angDeg(r.q, arr(q)).toFixed(2)} grados`);
  }
  // sin nada: mantiene lo ultimo un momento y luego nada
  assert.equal(t.update(ts += 33, null, 0, null).src, 'hold');
  assert.equal(t.update(ts += 3000, null, 0, null), null);
});

test('mezcla de camaras: pesa mas la que ve de frente', () => {
  const a = arr(turn(10, 0)), b = arr(turn(30, 0));
  const f = fuseQuats([{ d: a, w: 3 }, { d: b, w: 1 }]);
  assert.ok(angDeg(f, a) < angDeg(f, b));
  assert.deepEqual(fuseQuats([{ d: a, w: 1 }]).map(v => +v.toFixed(6)), a.map(v => +v.toFixed(6)));
});

console.log(`HEADTRACK_TEST OK (${n})`);
