// Animacion de los objetos 3D (S.proj.props) y camaras colocadas. Sin dependencias de la vista: lo usan la vista
// (props.js), las tomas (camera/shots.js), la multicamara y la exportacion al juego (camera/edfx.js).
//   p.keys = [{t: ms desde el inicio del objeto (p.t), pos: [x,y,z], rot: [grados XYZ], scale: [x,y,z], ease?}]
//   ease: curva hacia la SIGUIENTE clave: 'smooth' (por defecto), 'linear' o 'step' (salto al llegar)
// Sin claves el objeto esta quieto en p.pos/p.rot/p.scale.
import * as THREE from 'three';

const D2R = THREE.MathUtils.degToRad;
export const EASES_PROP = [['smooth', 'Suave'], ['linear', 'Lineal'], ['step', 'Salto (corte)']];
export const isAnimated = p => (p?.keys?.length || 0) > 1;
export const propStart = p => p.t ?? 0;

const quatOf = rot => new THREE.Quaternion().setFromEuler(new THREE.Euler(D2R(rot[0]), D2R(rot[1]), D2R(rot[2])));

// pose del objeto en t (ms de la cancion): {pos: Vector3, q: Quaternion, scale: Vector3}
export function propPose(p, t) {
  const K = p.keys;
  if (!K?.length) return { pos: new THREE.Vector3(...(p.pos || [0, 0, 0])), q: quatOf(p.rot || [0, 0, 0]), scale: new THREE.Vector3(...(p.scale || [1, 1, 1])) };
  const rt = t - propStart(p);
  const at = k => ({ pos: new THREE.Vector3(...k.pos), q: quatOf(k.rot), scale: new THREE.Vector3(...k.scale) });
  if (K.length === 1 || rt <= K[0].t) return at(K[0]);
  if (rt >= K.at(-1).t) return at(K.at(-1));
  let i = 1; while (i < K.length - 1 && K[i].t < rt) i++;
  const a = K[i - 1], b = K[i];
  const f0 = (rt - a.t) / Math.max(1e-6, b.t - a.t), ease = a.ease || 'smooth';
  const f = ease === 'step' ? (f0 >= 1 ? 1 : 0) : ease === 'linear' ? f0 : f0 * f0 * (3 - 2 * f0);
  const A = at(a), B = at(b);
  return { pos: A.pos.lerp(B.pos, f), q: A.q.slerp(B.q, f), scale: A.scale.lerp(B.scale, f) };
}

// clave en el ms (relativo al objeto) rt con la pose actual del objeto; si ya hay una a menos de 1 fotograma, se sustituye
export function setKey(p, rt, pos, rot, scale) {
  const k = { t: Math.max(0, Math.round(rt)), pos: pos.map(v => +(+v).toFixed(3)), rot: rot.map(v => +(+v).toFixed(1)), scale: scale.map(v => +(+v).toFixed(3)) };
  p.keys ||= [];
  const j = p.keys.findIndex(x => Math.abs(x.t - k.t) < 17);
  if (j >= 0) p.keys[j] = { ...p.keys[j], ...k }; else p.keys.push(k);
  p.keys.sort((x, y) => x.t - y.t);
  return k;
}

// la pose de reposo (p.pos...) sigue a la primera clave: lo que ve el panel y lo que usa quien no anima
export function syncRest(p) {
  if (!p.keys?.length) return;
  const k = p.keys[0];
  p.pos = [...k.pos]; p.rot = [...k.rot]; p.scale = [...k.scale];
}

// las claves se miden desde el inicio del objeto: si una cae fuera de su duracion, la duracion crece
export function fitDur(p) {
  if (p.t == null || !p.keys?.length) return;
  const last = p.keys.at(-1).t;
  if (last > (p.dur ?? 8000)) p.dur = last + 500;
}

// ---- camaras colocadas (p.kind === 'camera') ----
// Miran a -Z local, como las camaras de three.js y las tomas del editor; p.fov = FOV horizontal (grados)
export const isCam = p => p?.kind === 'camera';
export const camProps = proj => (proj?.props || []).filter(isCam);
export function camPose(p, t) {
  const P = propPose(p, t);
  return { p: P.pos, q: P.q, fov: Math.min(150, Math.max(5, p.fov ?? 60)) };
}

// ---- en el juego ----
// Objetos de malla: "real" = modelo de verdad del motor (se convierte a .mdl/.tex y va en el pak de la cancion; se
// mueve con su animacion); "overlay" = triangulos que re-wor dibuja encima de la imagen (quietos, no tapan el traste).
export const MESH_KINDS = new Set(['box', 'sphere', 'cylinder', 'plane', 'screen', 'glb']);
export const inGameMode = p => (MESH_KINDS.has(p.kind) ? p.ingame || 'real' : null);   // por defecto, modelo real del motor
export const inGameReal = p => inGameMode(p) === 'real';

// movimiento para el juego: muestras [ms de la cancion, pos, quat] a `fps` por segundo durante [t0, t1]; quita las
// repetidas (tramos quietos) dejando sus extremos. fix: giro que se aplica despues (p. ej. el haz de los focos).
export function sampleMotion(p, t0, t1, fps = 15, fix = null) {
  if (!isAnimated(p)) return [];
  const out = [], step = 1000 / fps;
  const times = [];
  for (let t = t0; t < t1; t += step) times.push(Math.round(t));
  times.push(Math.round(t1));
  // las claves exactas (y el instante antes de un salto) para no suavizar los cortes
  for (const k of p.keys) {
    const t = propStart(p) + k.t;
    if (t > t0 && t < t1) { times.push(t); if (k.ease === 'step') { const n = p.keys[p.keys.indexOf(k) + 1]; if (n) times.push(propStart(p) + n.t - 1); } }
  }
  const uniq = [...new Set(times)].filter(t => t >= t0 && t <= t1).sort((a, b) => a - b);
  for (const t of uniq) {
    const P = propPose(p, t), q = fix ? P.q.clone().multiply(fix) : P.q;
    out.push([t, P.pos.toArray(), [q.x, q.y, q.z, q.w]]);
  }
  const same = (a, b) => a[1].every((v, i) => Math.abs(v - b[1][i]) < 1e-4) && a[2].every((v, i) => Math.abs(v - b[2][i]) < 1e-5);
  return out.filter((s, i) => i === 0 || i === out.length - 1 || !(same(s, out[i - 1]) && same(s, out[i + 1])));
}
