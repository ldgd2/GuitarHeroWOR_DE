// Direccion con camaras colocadas (objetos 'camera' de la escena): puedes poner tantas como quieras y decidir en cada
// momento cual es la principal. Cada "corte a una camara" es una toma del editor con preset 'prop' (camera/shots.js):
// asi llega al juego por el mismo camino que cualquier toma (camara .ska + clip + corte de momento, y EDFX), y se ve
// y se edita en la pista de tomas. La toma dura hasta el siguiente corte de la misma pista.
// Varias a la vez: efecto de pantalla dividida (split) con cada franja mirando por una camara colocada.
import * as THREE from 'three';
import { changed, pushUndo, S } from '../core/state.js';
import { firstTrack, shotTrack } from '../timeline/layout.js';
import { snapT } from '../timeline/edit.js';
import { editCam } from '../viewport/scene.js';
import { addProp } from '../viewport/props.js';
import { camProps } from '../viewport/propanim.js';
import { newShot, shots } from './shots.js';
import { stripCfg } from './split.js';

const R2D = THREE.MathUtils.radToDeg, MAX_SHOT = 65000;

// transiciones al cortar (efectos de imagen que re-wor dibuja en el juego)
export const CUT_TRANSITIONS = [['none', 'Corte seco'], ['flash', 'Destello'], ['fade', 'Fundido a negro'], ['blur', 'Desenfoque rapido'], ['shake', 'Golpe de camara']];

// pose de la vista del editor (FOV horizontal a 16:9, el del juego)
export function viewPose() {
  const e = new THREE.Euler().setFromQuaternion(editCam.quaternion, 'XYZ');
  const hfov = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(editCam.fov) / 2) * (16 / 9));
  return { pos: editCam.position.toArray().map(v => +v.toFixed(3)), rot: [e.x, e.y, e.z].map(v => +R2D(v).toFixed(1)), fov: Math.round(R2D(hfov)) };
}

// camara nueva donde esta ahora la vista del editor (lo que ves es lo que vera)
export function cameraFromView() {
  const n = camProps(S.proj).length + 1;
  return addProp('camera', { name: 'Camara ' + n, ...viewPose() });
}

function addTransition(kind, t) {
  if (kind === 'none') return;
  const tr = firstTrack('fx')?.id; if (!tr) return;
  const list = (S.proj.effects ||= []);
  let id = Math.max(0, ...list.map(e => e.id));
  const group = 'cut' + Date.now().toString(36);
  const put = (type, t0, dur, amount = 1) => list.push({ id: ++id, t: Math.max(0, Math.round(t0)), dur, type, amount, track: tr, group, groupLabel: 'Transicion' });
  if (kind === 'flash') put('flash', t, 400);
  else if (kind === 'fade') { put('fadeout', t - 300, 300); put('fadein', t, 350); }
  else if (kind === 'blur') put('blur', t - 120, 300, 0.8);
  else if (kind === 'shake') put('shake', t, 350, 0.8);
}

// la camara `cam` pasa a ser la principal en t (ms de la cancion)
export function cutTo(cam, t, transition = 'none') {
  if (!S.proj || !cam) return null;
  pushUndo();
  t = snapT(t);
  const tr = firstTrack('shots')?.id;
  const same = shots().filter(s => shotTrack(s) === tr);
  const end = S.proj.length || t + 8000;
  const next = Math.min(end, ...same.filter(s => s.t > t).map(s => s.t));
  let s = same.find(x => x.t === t);
  // la toma que estaba sonando acaba en el corte
  for (const x of same) if (x !== s && x.t < t && x.t + x.dur > t) x.dur = t - x.t;
  S.proj.shots = shots().filter(x => x.dur >= 100);
  if (!s) { s = newShot(t, 'guitarist', 'prop'); S.proj.shots.push(s); }
  Object.assign(s, { preset: 'prop', cam: cam.id, dur: Math.max(100, Math.min(MAX_SHOT, next - t)), track: tr });
  addTransition(transition, t);
  S.sel = { type: 'shot', id: s.id };
  changed();
  return s;
}

// cortes a camaras colocadas que hay en la cancion (para la lista de la pestana)
export const cameraCuts = () => shots().filter(s => s.preset === 'prop').sort((a, b) => a.t - b.t);

// varias camaras a la vez: pantalla dividida desde el cursor con una franja por camara (2 a 4)
export function showTogether(cams, t, dur = 8000, dir = 1) {
  if (!S.proj || cams.length < 2) return null;
  const tr = firstTrack('fx')?.id; if (!tr) return null;
  pushUndo();
  const list = (S.proj.effects ||= []);
  const id = Math.max(0, ...list.map(e => e.id)) + 1, n = Math.min(4, cams.length);
  const e = { id, t: snapT(t), dur, type: 'split', amount: 1, track: tr, params: { n, dir: n === 4 ? 2 : dir, beats: 1, mode: 1 } };   // una franja por pulso, con barrido
  list.push(e);
  for (let i = 0; i < n; i++) Object.assign(stripCfg(e, i), { cam: 'prop', prop: cams[i].id });
  S.sel = { type: 'fx', id };
  changed();
  return e;
}
