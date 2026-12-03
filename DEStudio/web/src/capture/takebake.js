// Captura de cuerpo -> retoque de pose (claves por hueso que se editan en el editor de animacion).
// El retoque se suma encima de lo que hace el musico (giro local: q_final = q_debajo * q_retoque), asi que cada
// clave guarda la diferencia entre lo que hace la animacion de debajo y lo capturado: q_retoque = q_debajo^-1 * q_cap.
// Al terminar, la toma queda silenciada (convertida): lo que se ve es el retoque, y se puede volver atras.
import * as THREE from 'three';
import { S } from '../core/state.js';
import { capCfg, takeOf } from './capture.js';
import { applyCapture } from '../rig/apply.js';
import { poseRoleAt } from '../viewport/band.js';
import { newLayer, poseLayers, POSE_BONES } from '../rig/poseLayer.js';

const _i = new THREE.Quaternion(), _d = new THREE.Quaternion();

// step: ms entre claves. Devuelve el retoque nuevo (ya en el proyecto) o un texto de error.
export function takeToPoseLayer(id, step = 100, role = capCfg('body').role) {
  const tk = takeOf('body', id, role); if (!tk) return 'No existe esa toma.';
  const t0 = tk.a + (tk.off || 0), dur = tk.b - tk.a;
  if (!poseRoleAt(role, t0)) return 'El modelo del musico no esta cargado en el visor (pestana Banda).';
  const L = newLayer(role, t0, dur);
  Object.assign(L, { name: `Captura ${id}`, fade: 0, interp: 'linear', keys: [], fromTake: id });
  const n = Math.max(1, Math.round(dur / step));
  for (let s = 0; s <= n; s++) {
    const rt = Math.min(dur, s * step), t = t0 + rt;
    const c = poseRoleAt(role, t);
    const base = POSE_BONES.map(([i]) => (c.bones[i] ? [i, c.bones[i].quaternion.clone(), c.bones[i].position.clone()] : null)).filter(Boolean);
    applyCapture(role, c, t, 'body');
    const k = { t: Math.round(rt), b: {}, bp: {} };
    for (const [i, q0, p0] of base) {
      const b = c.bones[i];
      _d.copy(_i.copy(q0).invert()).multiply(b.quaternion);
      if (Math.abs(_d.w) < 0.99999) k.b[i] = _d.toArray().map(v => +v.toFixed(5));
      if (i === 0 || i === 1) {   // la cadera tambien se desplaza (andar por el escenario)
        const dp = b.position.clone().sub(p0);
        if (dp.lengthSq() > 1e-8) k.bp[i] = dp.toArray().map(v => +v.toFixed(4));
      }
    }
    if (!Object.keys(k.bp).length) delete k.bp;
    L.keys.push(k);
  }
  poseRoleAt(role, S.t);
  poseLayers().push(L);
  tk.mute = true;
  return L;
}
