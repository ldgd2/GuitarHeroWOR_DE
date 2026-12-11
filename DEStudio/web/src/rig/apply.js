// Vista previa de la captura en el visor (band.js llama a esto despues de posar cada musico) y horneado de la
// captura a claves por hueso para el .ska. Las dos cosas usan las mismas funciones del rig: lo que ves es lo que
// se exporta.
import { bodyAt, bodyNow, bodyWeights, CAP, capCfg, capKind, faceAt, faceNow, PHONE_MIC } from '../capture/capture.js';
import * as THREE from 'three';
import { applyBodyRig, BODY_BONES, BODY_KEYED, IK_T, placeIkTargets } from './bodyRig.js';
import { applyFaceRig, applyHeadRig, FACE_BONES, FB } from './faceRig.js';
import { HAND_BONES } from './handRig.js';
import { applyPhoneMicPreview, MIC_BONES } from './micRig.js';
import { HAND_OFF } from '../capture/channels.js';
import { S } from '../core/state.js';

// partes del cuerpo (para la intensidad por canal de las tomas)
const PART = new Map();
for (const i of [0, 1, 2, 3, 4, 7, 11]) PART.set(i, 'torso');
for (const i of [5, 6]) PART.set(i, 'head');
for (const i of [8, 9, 10, 12, 13, 14, 21, 22, 23, 24, 126, 127, ...MIC_BONES]) PART.set(i, 'arms');
for (const i of HAND_BONES) PART.set(i, 'hands');
for (const i of [15, 16, 17, 18, 19, 20, 25, 26, 93, 94]) PART.set(i, 'legs');
const _q = new THREE.Quaternion(), _p = new THREE.Vector3();
const snap = (c, list) => list.map(i => (c.bones[i] ? [i, c.bones[i].quaternion.clone(), c.bones[i].position.clone()] : null)).filter(Boolean);
// vuelve hacia la pose de antes (la animacion) segun la intensidad de cada parte
function blendBack(c, pre, w) {
  for (const [i, q, p] of pre) {
    const k = w[PART.get(i) || 'torso'] ?? 1; if (k >= 0.999) continue;
    const b = c.bones[i];
    _q.copy(b.quaternion); b.quaternion.copy(q).slerp(_q, Math.max(0, k));
    _p.copy(b.position); b.position.copy(p).lerp(_p, Math.max(0, k));
  }
  c.root.updateMatrixWorld(true);
}
const resetBones = (c, list) => { for (const i of list) { const b = c.bones[i]; if (b) { b.quaternion.copy(c.bindQ[i]); b.position.copy(c.bindP[i]); } } };

// at: instante concreto (ms) en vez del cursor / lo de en vivo; only: 'body' | 'face' para aplicar solo una parte
export function applyCapture(role, c, at = null, only = null) {
  if (!S.proj || !c?.bones) return;
  // cada musico con lo suyo (su ranura); lo en vivo, en el musico elegido para grabar
  const bc = { ...capCfg('body'), role };
  if (only !== 'face') {
    const lm = at === null ? bodyNow(role) : bodyAt(at, role);
    if (lm) {
      const live = at === null && capKind() === 'body' && CAP.ok && CAP.liveBody === lm;
      const w = live ? null : bodyWeights(at ?? S.t, role), pre = w ? snap(c, [...BODY_BONES, ...HAND_BONES, ...MIC_BONES]) : null;
      resetBones(c, BODY_BONES);
      applyBodyRig(c, lm, bc, S.proj.capture?.body?.neutral);
      if (w) blendBack(c, pre, w);
    } else if (at === null && role === 'vocalist' && PHONE_MIC.on && PHONE_MIC.cal && !S.playing) {
      applyPhoneMicPreview(c, PHONE_MIC, bc);
    }
  }
  const fc = { ...capCfg('face'), role };
  if (only !== 'body') {
    const v = at === null ? faceNow(role) : faceAt(at, role);
    if (v) {
      applyHeadRig(c, v, fc);
      applyFaceRig(c, v, fc);
    }
  }
}

// ---- horneado: n fotogramas a 30/s desde t0 (ms) -> {hueso: {q: [...], p: [...]}} en espacio local ----
function read(c, bones, out, withPos) {
  for (const i of bones) {
    const b = c.bones[i]; if (!b) continue;
    const o = (out[i] ||= { q: [], p: withPos.has(i) ? [] : null });
    o.q.push(+b.quaternion.x.toFixed(6), +b.quaternion.y.toFixed(6), +b.quaternion.z.toFixed(6), +b.quaternion.w.toFixed(6));
    if (o.p) { const bp = c.bindP[i]; o.p.push(+(b.position.x - bp.x).toFixed(6), +(b.position.y - bp.y).toFixed(6), +(b.position.z - bp.z).toFixed(6)); }
  }
}
const ALL = c => c.bones.map((b, i) => i).filter(i => c.bones[i]);
const ZERO_FACE = {};

export function bakeFace(c, t0, n, cfg, withHead) {
  resetBones(c, ALL(c));                         // todo en la pose de enlace: las claves no dependen del cuerpo
  c.root.updateMatrixWorld(true);
  const bones = withHead ? [FB.neck, FB.head, ...FACE_BONES] : FACE_BONES, out = {};
  const pos = new Set(FACE_BONES);
  for (let i = 0; i < n; i++) {
    const v = faceAt(t0 + i * 1000 / 30, cfg.role) || ZERO_FACE;
    resetBones(c, bones);
    c.root.updateMatrixWorld(true);
    if (withHead) applyHeadRig(c, v, cfg);
    applyFaceRig(c, v, cfg);
    read(c, bones, out, pos);
  }
  return out;
}

export function bakeBody(c, t0, n, cfg, neutral) {
  resetBones(c, ALL(c));
  c.root.updateMatrixWorld(true);
  // dedos si el tramo trae manos; pie y micro si es el cantante (con posicion: el pie se coloca y el micro viaja)
  let withHands = false;
  for (let i = 0; i < n && !withHands; i += 10) { const lm = bodyAt(t0 + i * 1000 / 30, cfg.role); withHands = !!lm && lm.length > HAND_OFF.R && (lm[HAND_OFF.L] > 0.3 || lm[HAND_OFF.R] > 0.3); }
  const withMic = cfg.role === 'vocalist' && cfg.mic !== 'none' && !!c.bones[125];
  const keyed = [...BODY_KEYED.filter(i => cfg.head !== false || (i !== 5 && i !== 6)), ...(withHands && cfg.fingers !== false ? HAND_BONES : []), ...(withMic ? MIC_BONES : [])], out = {};
  const pos = new Set([1, ...IK_T, ...MIC_BONES]);
  const reset = [...BODY_BONES, ...IK_T, ...HAND_BONES, ...(withMic ? MIC_BONES : [])];
  let last = null;
  for (let i = 0; i < n; i++) {
    const lm = bodyAt(t0 + i * 1000 / 30, cfg.role) || last; if (!lm) continue;
    last = lm;
    resetBones(c, reset);
    c.root.updateMatrixWorld(true);
    applyBodyRig(c, lm, cfg, neutral);
    placeIkTargets(c);
    read(c, keyed, out, pos);
  }
  return out;
}
