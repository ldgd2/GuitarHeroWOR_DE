// Captura con el movil: estado en vivo, calibracion y grabacion por tramos.
// Modos de la app: 'body' (cuerpo entero, sin cara), 'head' (cabeza y rostro), 'face' (solo rostro, mas detalle).
// Camara del PC, ademas: 'full' (cuerpo, manos y rostro a la vez: graba las dos tomas en una pasada).
//   movil -> editor  {type:'cap', mode, ok, bs:{blendshape: 0..1}, q:[x,y,z,w] (cabeza), lm:[x,y,z,v]*33 (cuerpo)}
//                    {type:'capmode', mode|null}  {type:'caprec', on}  {type:'capneutral'}
//   editor -> movil  dentro de 'state': capRec
// Proyecto: P.capture = {face: {frames:[{t, v:[FACE_KEYS]}], neutral, cfg}, body: {frames:[{t, p:[x,y,z,vis]*33}], neutral, cfg}}
// (las tomas de cuerpo antiguas guardan [x,y,z]*33; el rig acepta las dos)
// GRABAR: la cancion suena desde el cursor; cada ~16.7 ms de cancion (60/s) se guarda un fotograma. Al parar, la toma
// se limpia (clean.js: picos fuera y suavizado centrado, sin retraso). Una toma nueva solo sustituye el tramo que cubre
// (se puede rehacer una frase sin perder el resto).
import * as THREE from 'three';
import { changed, emit, pushUndo, S } from '../core/state.js';
import { setPlaying } from '../ui/playback.js';
import { onFrame } from '../viewport/scene.js';
import { BLEND, BODY_FULL, FACE_INDEX, FACE_KEYS, GEO_FIRST, HAND_OFF, legacyFrame, LM_COUNT, MIC_OFF, MIC_POSE_OFF, ROOT_OFF } from './channels.js';
import { fuseFace, measureGeo, sideWeights } from './faceGeo.js';
import { fuseQuats } from './headTrack.js';
import { bodyNeutral } from '../rig/bodyRig.js';
import { cleanBody, cleanFace } from './clean.js';
import { trackValue } from '../camera/fxkeys.js';
import { clearStream, delayOf, lerpArray, lerpObject, liveStream, pushSample, sampleAt } from './live.js';

// muestras en vivo interpoladas (ver live.js): CAP.live y CAP.liveBody se recalculan en cada fotograma
const FACE_LIVE = liveStream(lerpObject), BODY_LIVE = liveStream(lerpArray);

export const FACE_CFG = { role: 'vocalist', jaw: 1, jawMax: 20, soft: 0.6, sym: 0.4, mouth: 1, brow: 1, eyes: 1, lids: 1, head: 0.8,
  swapLR: false, mirrorHead: true, invPitch: false, exportHead: true, clean: 1, recenter: true, expr: 0 };
export const BODY_CFG = { role: 'vocalist', head: true, ground: true, swapLR: false, fingers: true, mic: 'auto', micGyro: 0.85, clean: 1, clav: 1 };
const STEP = 1000 / 60;   // ms de cancion entre fotogramas grabados

export const CAP = { mode: null, ok: false, live: null, liveBody: null, raw: null, q: null, rec: null, take: null, lastT: -1, notify: null,
  src: null, rate: 0 };   // src: 'phone' | 'pc'; rate: muestras por segundo que llegan
const kindOf = mode => (mode === 'body' || mode === 'full' ? 'body' : mode ? 'face' : null);
const hasFace = () => CAP.mode && CAP.mode !== 'body';   // el modo trae rostro
export const capKind = () => kindOf(CAP.mode);

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export function capDoc(kind) {
  if (!S.proj) return null;
  const P = S.proj, C = (P.capture ||= {});
  if (!C.face) {
    C.face = { roles: {}, neutral: null, cfg: { ...FACE_CFG } };
    if (P.face?.frames?.length) {   // tomas de la version anterior
      C.face.frames = P.face.frames.map(f => ({ t: f.t, v: legacyFrame(f.v) }));
      if (P.face.cfg?.role) C.face.cfg.role = P.face.cfg.role;
    }
    delete P.face;
  }
  C.body ||= { roles: {}, neutral: null, cfg: { ...BODY_CFG } };
  for (const k of ['face', 'body']) migrateRoles(C[k]);
  return kind ? C[kind] : C;
}
// Cada musico tiene su ranura: capture[kind].roles[role] = {frames, takes}. Se graba en la del musico elegido
// (cfg.role) y cada una suena en su musico; cambiar de musico ya no mueve lo grabado. El reposo calibrado es de la
// persona (comun a todas). Proyectos de antes (frames/takes sueltos): pasan a la ranura del musico con el que se grabaron.
function migrateRoles(d) {
  if (!d) return;
  d.roles ||= {};
  if (Array.isArray(d.frames)) {
    const r = d.cfg?.role || 'vocalist';
    if (d.frames.length && !d.roles[r]?.frames?.length) d.roles[r] = { frames: d.frames, takes: d.takes };
    delete d.frames; delete d.takes;
  }
}
export const capRole = kind => capCfg(kind).role;
const EMPTY_SLOT = { frames: [] };
// ranura de un musico (create: crearla si no existe; si no, una vacia de solo lectura)
export function roleDoc(kind, role = capRole(kind), create = false) {
  const d = S.proj?.capture?.[kind]; if (!d) return create ? capDoc(kind) && roleDoc(kind, role, true) : EMPTY_SLOT;
  migrateRoles(d);
  if (create) return (d.roles[role] ||= { frames: [] });
  return d.roles[role] || EMPTY_SLOT;
}
// musicos con algo grabado
export const capRoles = kind => Object.entries(S.proj?.capture?.[kind]?.roles || {}).filter(([, x]) => x?.frames?.length).map(([r]) => r);
export const hasCapture = (P = S.proj) => ['face', 'body'].some(k => Object.values(P?.capture?.[k]?.roles || {}).some(x => x?.frames?.length)
  || P?.capture?.[k]?.frames?.length);
export const capCfg = kind => ({ ...(kind === 'body' ? BODY_CFG : FACE_CFG), ...(S.proj?.capture?.[kind]?.cfg || {}) });
export function setCapCfg(kind, k, v) { const d = capDoc(kind); d.cfg = { ...capCfg(kind), [k]: v }; changed(); }

let uiAt = 0;
const ui = () => { const now = performance.now(); if (now - uiAt > 66) { uiAt = now; emit('capture'); } };

// ---- cara: reposo calibrado ----
const _q = new THREE.Quaternion(), _n = new THREE.Quaternion(), _e = new THREE.Euler();
// lo de una camara: malla (solo con su reposo calibrado) + gestos sobre su reposo
function camValues(bs, gp, nbs, ngeo) {
  const o = {};
  const geo = gp && ngeo ? measureGeo(gp, ngeo) : null;
  if (geo) Object.assign(o, geo);
  for (const k of BLEND) {
    const x = +bs?.[k] || 0, b = nbs?.[k] || 0;
    o[k] = clamp((x - b) / Math.max(0.2, 1 - b), 0, 1);       // lo que sobra sobre tu cara en reposo
  }
  return o;
}
// Cara sin ninguna camara que la vea (mirando abajo, de espaldas): se mantiene el ultimo gesto y vuelve poco a poco al
// reposo (~0,4 s), mientras la cabeza sigue moviendose (headTrack.js)
const HEAD_KEYS = new Set(['yaw', 'pitch', 'roll']);
function lostFace() {
  const L = CAP.lastFace; if (!L) return {};
  const f = Math.exp(-(performance.now() - CAP.faceAt) / 400), o = {};
  for (const k in L) if (!HEAD_KEYS.has(k)) o[k] = typeof L[k] === 'number' ? +(L[k] * f).toFixed(3) : L[k];
  return o;
}
// ex: camaras extra [{id, gp, bs, q, qw}]; cada una con su propio reposo (neutral.ex[id]). La cara se mezcla por lado
// (la camara que ve de frente cada lado pesa mas); la cabeza, por lo de frente que la ve cada camara. Una camara sin
// cara en este momento no cuenta para la cara (no tira de ella hacia el reposo).
const ONE = { L: 1, R: 1, C: 1 };
function faceValues(bs, q, gp, ex, qw = 1) {
  const n = capDoc('face')?.neutral, list = [];
  if (bs) list.push({ v: camValues(bs, gp, n?.bs, n?.geo), w: (n?.geo && sideWeights(gp)) || ONE });
  for (const e of ex || []) {
    const nx = n?.ex?.[e?.id];
    if (e?.bs && nx) list.push({ v: camValues(e.bs, e.gp, nx.bs, nx.geo), w: (nx.geo && e.gp && sideWeights(e.gp)) || ONE });
  }
  let o;
  if (list.length) { o = list.length === 1 ? list[0].v : (fuseFace(list) || list[0].v); CAP.lastFace = o; CAP.faceAt = performance.now(); }
  else o = lostFace();
  if (CAP.mode === 'head') {
    const qs = [];
    if (q) qs.push({ d: _q.fromArray(q).premultiply(_n.fromArray(n?.q || [0, 0, 0, 1]).invert()).toArray(), w: qw });
    for (const e of ex || []) {
      const nq = n?.ex?.[e?.id]?.q;
      if (e?.q && nq) qs.push({ d: _q.fromArray(e.q).premultiply(_n.fromArray(nq).invert()).toArray(), w: e.qw || 0.01 });
    }
    const d = fuseQuats(qs);
    if (!d) return o;
    _q.fromArray(d);
    _e.setFromQuaternion(_q, 'YXZ');
    o.yaw = clamp(THREE.MathUtils.radToDeg(_e.y), -70, 70);
    o.pitch = clamp(THREE.MathUtils.radToDeg(_e.x), -60, 60);
    o.roll = clamp(THREE.MathUtils.radToDeg(_e.z), -60, 60);
  }
  return o;
}

export function calibrateNeutral() {
  if (!S.proj) return false;
  let ok = false;
  if (capKind() === 'body' && CAP.liveBody) { capDoc('body').neutral = bodyNeutral(CAP.liveBody); ok = true; }
  if (hasFace() && CAP.raw) {   // en modo completo se calibran las dos cosas a la vez
    const ex = {};
    for (const e of CAP.ex || []) if (e?.bs) ex[e.id] = { bs: { ...e.bs }, geo: e.gp ? e.gp.slice() : null, q: e.q ? e.q.slice() : null };
    capDoc('face').neutral = { bs: { ...CAP.raw }, q: CAP.q ? CAP.q.slice() : [0, 0, 0, 1], geo: CAP.gp ? CAP.gp.slice() : null, ex };
    ok = true;
  }
  if (!ok) return false;
  changed(); emit('capture');
  return true;
}

// ---- cuerpo + manos + micro en un solo vector (ver channels.js) ----
const lastHand = { L: null, R: null };
export const MIC = { L: 0, R: 0, holder: null, cand: null, candT: 0, relT: 0, at: 0 };
// Microfono fisico del telefono (modo Microfono en la app movil): calibrado en el piso y seguido por giroscopio
export const PHONE_MIC = {
  on: false, cal: false, calProg: 0, held: false, hand: 'auto',
  w: 0, h: 0, tilt: 0, q: [0, 0, 0, 1], at: 0, frameAt: 0,
};
export function onMicMsg(m) {
  if (!m || typeof m.type !== 'string') return;
  if (m.type === 'micmode') {
    PHONE_MIC.on = !!m.on;
    if (!PHONE_MIC.on) {
      PHONE_MIC.cal = false; PHONE_MIC.calProg = 0; PHONE_MIC.held = false; PHONE_MIC.w = 0; PHONE_MIC.h = 0;
    }
    emit('capture'); emit('inspector');
    return;
  }
  if (m.type === 'miccal') {
    PHONE_MIC.on = true;
    PHONE_MIC.cal = m.state === 'done';
    PHONE_MIC.calProg = typeof m.prog === 'number' ? clamp(m.prog, 0, 1) : (PHONE_MIC.cal ? 1 : 0);
    if (!PHONE_MIC.cal) { PHONE_MIC.held = false; PHONE_MIC.h = 0; }
    emit('capture'); emit('inspector');
    return;
  }
  if (m.type === 'micstate') {
    PHONE_MIC.on = !!m.on;
    PHONE_MIC.cal = !!m.cal;
    PHONE_MIC.held = !!m.held;
    if (m.hand) PHONE_MIC.hand = m.hand;
    if (typeof m.h === 'number') PHONE_MIC.h = m.h;
    emit('capture'); emit('inspector');
    return;
  }
  if (m.type === 'micrec') {
    if (m.on) startRec(); else stopRec();
    return;
  }
  if (m.type !== 'mic') return;
  PHONE_MIC.on = true;
  if (typeof m.cal === 'boolean') PHONE_MIC.cal = m.cal;
  if (typeof m.held === 'boolean') PHONE_MIC.held = m.held;
  if (m.hand === 'auto' || m.hand === 'L' || m.hand === 'R') PHONE_MIC.hand = m.hand;
  if (typeof m.h === 'number') PHONE_MIC.h = m.h;
  if (typeof m.tilt === 'number') PHONE_MIC.tilt = m.tilt;
  if (Array.isArray(m.q) && m.q.length === 4) {
    let [qx, qy, qz, qw] = m.q;
    const len = Math.hypot(qx, qy, qz, qw);
    if (len > 1e-6) {
      qx /= len; qy /= len; qz /= len; qw /= len;
      const pq = PHONE_MIC.q;
      if (qx * pq[0] + qy * pq[1] + qz * pq[2] + qw * pq[3] < 0) { qx = -qx; qy = -qy; qz = -qz; qw = -qw; }
      PHONE_MIC.q = [qx, qy, qz, qw];
    }
  }
  PHONE_MIC.at = performance.now();
  ui();
}
// mano abierta ~1.9, puno ~1.1: distancia muneca-punta / muneca-nudillo de indice, corazon, anular y menique
function handOpen(h) {
  const d = (i, j) => Math.hypot(h[i * 3] - h[j * 3], h[i * 3 + 1] - h[j * 3 + 1], h[i * 3 + 2] - h[j * 3 + 2]);
  let r = 0; for (const [mcp, tip] of [[5, 8], [9, 12], [13, 16], [17, 20]]) r += d(0, tip) / Math.max(1e-3, d(0, mcp));
  return r / 4;
}
// Micro en la mano: si el telefono esta conectado en modo Microfono y calibrado en el piso, manda el telefono
// (alzarlo = en la mano, apoyarlo en el piso = en el pie); si no, deteccion por manos junto a la boca.
function detectMic(lm, hands, now) {
  const dt = MIC.at ? Math.min(0.2, (now - MIC.at) / 1000) : 0.033; MIC.at = now;
  const P = i => [lm[i * 4], lm[i * 4 + 1], lm[i * 4 + 2]], nose = P(0);
  const st = {};
  for (const [side, wi] of [['L', 15], ['R', 16]]) {
    const w = P(wi), r = hands[side] ? handOpen(hands[side]) : null;
    st[side] = { d: Math.hypot(w[0] - nose[0], w[1] - nose[1], w[2] - nose[2]), has: r !== null, closed: r !== null && r < 1.45, open: r !== null && r > 1.7 };
  }
  const mode = capCfg('body').mic || 'auto';
  const usePhone = PHONE_MIC.on && PHONE_MIC.cal && (mode === 'phone' || mode === 'auto');
  if (usePhone) {
    if (!PHONE_MIC.held) {
      MIC.holder = null;
    } else if (PHONE_MIC.hand === 'L' || PHONE_MIC.hand === 'R') {
      MIC.holder = PHONE_MIC.hand;
    } else {
      // Auto: elige la mano mas cerca de la boca (con histeresis para no saltar entre manos)
      if (!MIC.holder) {
        MIC.holder = st.L.d + 0.08 < st.R.d ? 'L' : 'R';
      } else {
        const other = MIC.holder === 'R' ? 'L' : 'R';
        if (st[other].d + 0.16 < st[MIC.holder].d) MIC.holder = other;
      }
    }
    const k = 1 - Math.exp(-dt / 0.09);
    for (const sd of ['L', 'R']) MIC[sd] += ((MIC.holder === sd ? 1 : 0) - MIC[sd]) * k;
    return;
  }
  if (mode === 'phone') {
    MIC.holder = null;
    const k = 1 - Math.exp(-dt / 0.12);
    for (const sd of ['L', 'R']) MIC[sd] += (0 - MIC[sd]) * k;
    return;
  }
  if (!MIC.holder) {
    const cand = ['R', 'L'].find(sd => (st[sd].has ? st[sd].closed && st[sd].d < 0.4 : st[sd].d < 0.22)) || null;
    if (cand && cand === MIC.cand) { if (now - MIC.candT > (st[cand].has ? 250 : 400)) { MIC.holder = cand; MIC.relT = 0; } }
    else { MIC.cand = cand; MIC.candT = now; }
  } else {
    const x = st[MIC.holder], rel = x.has ? x.open : x.d > 0.7;
    if (!rel) MIC.relT = 0;
    else if (!MIC.relT) MIC.relT = now;
    else if (now - MIC.relT > (x.has ? 300 : 1500)) { MIC.holder = null; MIC.cand = null; MIC.relT = 0; }
  }
  const k = 1 - Math.exp(-dt / 0.12);
  for (const sd of ['L', 'R']) MIC[sd] += ((MIC.holder === sd ? 1 : 0) - MIC[sd]) * k;
}
function composeBody(m, now = performance.now()) {
  const st = m.lm.length >= LM_COUNT * 4 ? 4 : 3, out = new Array(BODY_FULL).fill(0);
  for (let i = 0; i < LM_COUNT; i++) {
    out[i * 4] = m.lm[i * st]; out[i * 4 + 1] = m.lm[i * st + 1]; out[i * 4 + 2] = m.lm[i * st + 2]; out[i * 4 + 3] = st === 4 ? m.lm[i * st + 3] : 1;
  }
  const hands = { L: null, R: null };
  for (const side of ['L', 'R']) {
    const h = m.hands?.[side], o = HAND_OFF[side];
    if (Array.isArray(h) && h.length >= 63) { lastHand[side] = h; hands[side] = h; out[o] = 1; }
    const src = hands[side] || lastHand[side];          // sin mano: la ultima conocida con presencia 0 (interpola sin saltos)
    if (src) for (let i = 0; i < 63; i++) out[o + 1 + i] = src[i];
  }
  detectMic(out, hands, now);
  out[MIC_OFF] = MIC.L; out[MIC_OFF + 1] = MIC.R;
  if (Array.isArray(m.root) && m.root[2] > 0) for (let i = 0; i < 3; i++) out[ROOT_OFF + i] = m.root[i];
  const mode = capCfg('body').mic || 'auto';
  if (PHONE_MIC.on && PHONE_MIC.cal && (mode === 'phone' || mode === 'auto')) {
    out[MIC_POSE_OFF] = Math.max(MIC.L, MIC.R);
    for (let i = 0; i < 4; i++) out[MIC_POSE_OFF + 1 + i] = PHONE_MIC.q[i];
  } else {
    out[MIC_POSE_OFF] = 0;
    out[MIC_POSE_OFF + 4] = 1;
  }
  return out;
}

export function onCapMsg(m) {
  // con la camara del PC encendida manda ella: lo que llegue del telefono se ignora
  if (CAP.pcOn && m.src !== 'pc') return;
  if (m.type === 'capmode') {
    CAP.mode = m.mode || null; CAP.ok = false;
    clearStream(FACE_LIVE); clearStream(BODY_LIVE); CAP.live = CAP.liveBody = null;
    lastHand.L = lastHand.R = null; Object.assign(MIC, { L: 0, R: 0, holder: null, cand: null, candT: 0, relT: 0, at: 0 });
    if (!CAP.mode && CAP.rec) stopRec();
    emit('capture'); return;
  }
  if (m.type === 'capneutral') { calibrateNeutral(); return; }
  if (m.type === 'caprec') { if (m.on) startRec(); else stopRec(); return; }
  if (m.type !== 'cap') return;
  if (m.mode && m.mode !== CAP.mode) CAP.mode = m.mode;
  if (m.src) CAP.src = m.src;
  if (!m.ok) { if (CAP.ok) { CAP.ok = false; emit('capture'); } return; }
  if (CAP.mode === 'body' || CAP.mode === 'full') {
    if (!Array.isArray(m.lm) || m.lm.length < LM_COUNT * 3) return;
    const full = composeBody(m);
    pushSample(BODY_LIVE, full);
    CAP.liveBody ||= full;
    if (CAP.mode === 'full' && m.bs) { CAP.raw = m.bs; CAP.q = null; CAP.gp = m.gp || null; CAP.ex = m.ex || null; pushSample(FACE_LIVE, faceValues(m.bs, null, m.gp, m.ex)); CAP.live ||= FACE_LIVE.buf.at(-1).v; }
  } else {
    if (!m.bs && !m.lost && !m.ex?.some(e => e?.bs)) return;
    if (m.bs) { CAP.raw = m.bs; CAP.q = m.q || null; CAP.gp = m.gp || null; }
    CAP.ex = m.ex || null;
    pushSample(FACE_LIVE, faceValues(m.bs, m.q, m.gp, m.ex, m.qw ?? 1));
    CAP.live ||= FACE_LIVE.buf.at(-1).v;
  }
  CAP.rate = 1000 / (kindOf(CAP.mode) === 'body' ? BODY_LIVE : FACE_LIVE).dt;
  CAP.ok = true;
  ui();
}

// ---- grabacion ----
export function startRec() {
  const kind = capKind();
  if (!S.proj || CAP.rec || !kind) return;
  capDoc(); pushUndo();
  CAP.rec = kind; CAP.take = []; CAP.takeFace = CAP.mode === 'full' ? [] : null; CAP.lastT = -1;
  CAP.recRole = { face: capRole('face'), body: capRole('body') };   // la toma va a la ranura de ese musico
  setPlaying(true);
  emit('capture'); CAP.notify?.();
}

export function stopRec() {
  const kind = CAP.rec; if (!kind) return;
  CAP.rec = null;
  const take = CAP.take || [], takeFace = CAP.takeFace; CAP.take = CAP.takeFace = null;
  setPlaying(false);
  const merge = (k, tk) => {
    if (tk.length < 2) return false;
    const role = CAP.recRole?.[k] || capRole(k), d = roleDoc(k, role, true), t0 = tk[0].t, t1 = tk.at(-1).t, st = capCfg(k).clean ?? 1;
    tk = k === 'body' ? cleanBody(tk, st) : cleanFace(tk, st);
    carveTakes(k, t0, t1, role);
    d.frames = d.frames.filter(f => f.t < t0 || f.t > t1).concat(tk).sort((a, b) => a.t - b.t);
    const docs = takeDocs(k, role);
    docs.push({ id: Math.max(0, ...docs.map(x => x.id)) + 1, a: t0, b: t1, off: 0 });
    return true;
  };
  if (S.proj) {
    const a = merge(kind, take), b = takeFace ? merge('face', takeFace) : false;
    if (a || b) changed();
  }
  emit('capture'); CAP.notify?.();
}

onFrame(() => {
  // valor en vivo de este fotograma (interpolado entre las muestras que rodean "ahora - retraso")
  const now = performance.now();
  const pmDt = PHONE_MIC.frameAt ? Math.min(0.1, (now - PHONE_MIC.frameAt) / 1000) : 0.016;
  PHONE_MIC.frameAt = now;
  const pmTarget = PHONE_MIC.on && PHONE_MIC.cal && PHONE_MIC.held ? 1 : 0;
  PHONE_MIC.w += (pmTarget - PHONE_MIC.w) * (1 - Math.exp(-pmDt / 0.09));
  if (PHONE_MIC.w < 0.001 && !pmTarget) PHONE_MIC.w = 0;
  if (CAP.ok) {
    const f = sampleAt(FACE_LIVE, now), b = sampleAt(BODY_LIVE, now);
    if (f) CAP.live = f;
    if (b) CAP.liveBody = b;
  }
  if (!CAP.rec) return;
  if (!S.playing) { stopRec(); return; }      // pausa desde el PC = fin de la toma
  // lo que se ve ahora ocurrio hace "retraso" ms: se graba en ese instante de la cancion. Se rellenan TODOS los huecos
  // de 33 ms desde el ultimo fotograma (preguntando al flujo interpolado por cada instante), asi la toma sale a 30/s
  // aunque el editor pinte a menos (escenario pesado, PC ocupado)
  if (!CAP.ok) return;
  const stream = CAP.rec === 'body' ? BODY_LIVE : FACE_LIVE;
  const tNow = S.t - delayOf(stream);
  let t = CAP.lastT < 0 || tNow - CAP.lastT > 400 ? tNow : CAP.lastT + STEP;
  for (; t <= tNow; t += STEP) {
    const v = sampleAt(stream, now - (tNow - t)); if (!v) continue;
    if (CAP.takeFace) {   // modo completo: el rostro en el mismo instante (su flujo lleva su propio retraso)
      const fv = sampleAt(FACE_LIVE, now - (tNow - t) + (delayOf(FACE_LIVE) - delayOf(stream)));
      if (fv) CAP.takeFace.push({ t: Math.round(t), v: FACE_KEYS.map(k => (typeof fv[k] === 'number' ? +fv[k].toFixed(3) : null)) });
    }
    if (CAP.rec === 'body') {
      // x, y, z y visibilidad (el rig deja en reposo lo que no se ve: piernas fuera de cuadro, etc.)
      const st = v.length >= LM_COUNT * 4 ? 4 : 3, p = [];
      for (let i = 0; i < LM_COUNT; i++) p.push(+v[i * st].toFixed(3), +v[i * st + 1].toFixed(3), +v[i * st + 2].toFixed(3), st === 4 ? +v[i * st + 3].toFixed(2) : 1);
      for (let i = LM_COUNT * 4; i < v.length; i++) p.push(+v[i].toFixed(3));     // manos y micro
      CAP.take.push({ t: Math.round(t), p });
    } else {
      CAP.take.push({ t: Math.round(t), v: FACE_KEYS.map(k => (typeof v[k] === 'number' ? +v[k].toFixed(3) : null)) });
    }
    CAP.lastT = t;
  }
  if (CAP.take.length % 10 === 0) emit('capture');
});

// ---- tomas = capas de la linea de tiempo ----
// Los fotogramas se guardan a la hora en que se grabaron; cada toma es un tramo de ellos con identidad:
//   capture[kind].takes = [{id, a, b (ms grabados), off (se reproduce en a+off), w: {canal: 0..1}, keys: {canal: [{t, v, ease}]}}]
// Mover una toma cambia off; recortarla, a y b; los canales son la intensidad de la toma entera y de cada parte
// (cara: boca, ojos, cejas, cabeza; cuerpo: torso, cabeza, brazos, manos, piernas), con claves como los efectos.
export const CAP_CHANNELS = {
  face: [['all', 'Rostro (todo)'], ['mouth', 'Boca, mandibula y mejillas'], ['eyes', 'Ojos y parpados'], ['brows', 'Cejas'], ['head', 'Cabeza (giro)']],
  body: [['all', 'Cuerpo (todo)'], ['torso', 'Torso y hombros'], ['head', 'Cuello y cabeza'], ['arms', 'Brazos'], ['hands', 'Manos y dedos'], ['legs', 'Piernas y cadera']],
};
function gapTakes(f) {
  const out = [];
  for (let i = 0; i < (f?.length || 0); i++) {
    if (!out.length || f[i].t - f[i - 1].t > 400) out.push({ a: f[i].t, b: f[i].t });
    else out.at(-1).b = f[i].t;
  }
  return out;
}
export function takeDocs(kind, role = capRole(kind)) {
  const d = roleDoc(kind, role); if (d === EMPTY_SLOT) return [];
  if (!Array.isArray(d.takes)) d.takes = gapTakes(d.frames).map((r, i) => ({ id: i + 1, a: r.a, b: r.b, off: 0 }));
  return d.takes;
}
export const takeOf = (kind, id, role = capRole(kind)) => takeDocs(kind, role).find(x => x.id === id);
// grabar encima de [t0, t1] (ms grabados): las tomas que lo pisan se recortan, se parten o desaparecen
function carveTakes(kind, t0, t1, role) {
  const d = roleDoc(kind, role); if (d === EMPTY_SLOT) return;
  const docs = takeDocs(kind, role), out = [];
  let next = Math.max(0, ...docs.map(x => x.id)) + 1;
  for (const tk of docs) {
    if (tk.b < t0 || tk.a > t1) { out.push(tk); continue; }
    if (tk.a < t0) out.push({ ...tk, b: t0 - 1 });
    if (tk.b > t1) out.push({ ...JSON.parse(JSON.stringify(tk)), id: tk.a < t0 ? next++ : tk.id, a: t1 + 1 });
  }
  d.takes = out;
}
const lowerIdx = (f, t) => { let lo = 0, hi = f.length; while (lo < hi) { const m = (lo + hi) >> 1; if (f[m].t < t) lo = m + 1; else hi = m; } return lo; };
// tramos que suenan (en ms de la cancion), con los indices de sus fotogramas
export function takes(kind, role = capRole(kind)) {
  const f = roleDoc(kind, role).frames || [], out = [];
  for (const tk of takeDocs(kind, role)) {
    const i0 = lowerIdx(f, tk.a), i1 = lowerIdx(f, tk.b + 1) - 1;
    if (i1 <= i0) continue;
    const a = f[i0].t, b = f[i1].t;
    out.push({ id: tk.id, t0: a + (tk.off || 0), t1: b + (tk.off || 0), i0, i1, take: tk });
  }
  return out.sort((x, y) => x.t0 - y.t0);
}
export function deleteTake(kind, id, role = capRole(kind)) {
  const tk = takeOf(kind, id, role); if (!tk) return;
  pushUndo();
  const d = roleDoc(kind, role);
  d.frames = d.frames.filter(f => f.t < tk.a || f.t > tk.b);
  d.takes = takeDocs(kind, role).filter(x => x.id !== id);
  changed(); emit('capture');
}
// ---- copiar / pegar / dividir tomas ----
// Una toma es una ventana [a, b] sobre los fotogramas grabados de SU musico, que suena desplazada `off` ms. Pegar copia
// esos fotogramas detras de todo lo grabado del musico destino (sin pisar nada) y ajusta `off` para que suene en `at`.
// Si se solapa con otra toma, manda la de id mas alto (la pegada), como al grabar encima.
export function copyTakeClip(kind, id, role = capRole(kind)) {
  const tk = takeOf(kind, id, role); if (!tk) return null;
  const f = roleDoc(kind, role).frames, i0 = lowerIdx(f, tk.a), i1 = lowerIdx(f, tk.b + 1);
  if (i1 <= i0) return null;
  const take = JSON.parse(JSON.stringify(tk));
  take.b = Math.min(take.b, f[i1 - 1].t);   // solo hasta donde hay grabado
  return { kind, role, take, frames: JSON.parse(JSON.stringify(f.slice(i0, i1))) };
}
// sin pushUndo/changed: los pone quien llama. Devuelve el id nuevo
export function pasteTakeClip(clip, role, at) {
  const kind = clip.kind, d = roleDoc(kind, role, true), docs = takeDocs(kind, role);
  const last = Math.max(0, d.frames.at(-1)?.t ?? 0, ...docs.map(x => x.b));
  const base = Math.ceil((last + 2000) / 1000) * 1000, shift = base - clip.take.a;
  for (const fr of clip.frames) d.frames.push({ ...JSON.parse(JSON.stringify(fr)), t: fr.t + shift });
  const id = Math.max(0, ...docs.map(x => x.id)) + 1;
  docs.push({ ...JSON.parse(JSON.stringify(clip.take)), id, a: clip.take.a + shift, b: clip.take.b + shift, off: Math.round(at - clip.take.a - shift), mute: false });
  emit('capture');
  return id;
}
// parte una toma en el instante t de la cancion: dos tomas que siguen sonando igual. Devuelve el id de la segunda
export function splitTake(kind, id, t, role = capRole(kind)) {
  const tk = takeOf(kind, id, role), seen = takes(kind, role).find(x => x.id === id); if (!tk || !seen) return 0;
  if (t <= seen.t0 + 30 || t >= seen.t1 - 30) return 0;   // dentro de lo grabado
  const r = Math.round(t - (tk.off || 0));
  const docs = takeDocs(kind, role), nid = Math.max(0, ...docs.map(x => x.id)) + 1, cut = r - tk.a;
  const two = { ...JSON.parse(JSON.stringify(tk)), id: nid, a: r };
  if (two.keys) for (const ch in two.keys) {
    two.keys[ch] = two.keys[ch].map(k => ({ ...k, t: k.t - cut })).filter((k, i, A) => k.t >= 0 || A[i + 1]?.t > 0);
  }
  tk.b = r - 1;
  docs.push(two);
  emit('capture');
  return nid;
}
// vuelve a limpiar una toma ya grabada (mas suave: strength > 1)
export function resmoothTake(kind, id, role = capRole(kind), strength = 1) {
  const tk = takeOf(kind, id, role); if (!tk) return 0;
  const d = roleDoc(kind, role), i0 = lowerIdx(d.frames, tk.a), i1 = lowerIdx(d.frames, tk.b + 1);
  if (i1 - i0 < 3) return 0;
  pushUndo();
  const seg = d.frames.slice(i0, i1), done = kind === 'body' ? cleanBody(seg, strength) : cleanFace(seg, strength);
  d.frames.splice(i0, i1 - i0, ...done);
  changed(); emit('capture');
  return done.length;
}
// intensidad de un canal de la toma en rt (ms desde que empieza a sonar)
export function takeChan(tk, ch, rt) {
  const v = trackValue(tk.keys?.[ch], rt);
  return v === undefined ? (tk.w?.[ch] ?? 1) : v;
}

// valor grabado en t (interpolado; nada fuera de los tramos)
function bracket(f, t) {
  if (!f?.length || t < f[0].t || t > f.at(-1).t) return null;
  let lo = 0, hi = f.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (f[m].t <= t) lo = m; else hi = m; }
  const a = f[lo], b = f[hi];
  if (b.t - a.t > 400) return null;
  return [a, b, b.t === a.t ? 0 : (t - a.t) / (b.t - a.t)];
}
// toma que suena en t (si se pisan, la de id mas alto) y el instante grabado que toca
function playing(kind, t, role) {
  let best = null;
  for (const tk of takeDocs(kind, role)) {
    const st = tk.a + (tk.off || 0), en = tk.b + (tk.off || 0);
    if (!tk.mute && t >= st && t <= en && (!best || tk.id > best.id)) best = tk;
  }
  return best ? { tk: best, src: t - (best.off || 0), rt: t - best.a - (best.off || 0) } : null;
}
const FACE_GROUP = key => (key === 'yaw' || key === 'pitch' || key === 'roll' ? 'head'
  : /^(eye|g\.eye|g\.lid)/.test(key) ? 'eyes' : /^(brow|g\.brow)/.test(key) ? 'brows' : 'mouth');
const FACE_GROUPS = FACE_KEYS.map(FACE_GROUP);
// Reposo real de la toma: la mediana de cada canal de la malla en todo lo grabado (la cara que mas pones). La calibracion
// se hace una vez y la cabeza, la luz o la postura cambian al cantar: en la toma de prueba las cejas quedaban 1-2 mm
// una arriba y otra abajo todo el rato, y los ojos 7 grados hacia abajo (mirando la pantalla). Se resta para que solo
// cuente el gesto. Sin la mandibula ni el labio de abajo (al cantar estan abiertos la mayor parte del tiempo).
const RECENTER = FACE_KEYS.map((k, i) => i >= GEO_FIRST && /^g\./.test(k) && !/^g\.(jaw|lipLo)/.test(k));
const medCache = new WeakMap();
function geoMedian(frames) {
  const hit = medCache.get(frames);
  if (hit && hit.n === frames.length) return hit.med;
  const med = FACE_KEYS.map(() => 0), step = Math.max(1, Math.floor(frames.length / 4000));
  FACE_KEYS.forEach((_, i) => {
    if (!RECENTER[i]) return;
    const a = [];
    for (let j = 0; j < frames.length; j += step) { const x = frames[j].v[i]; if (typeof x === 'number') a.push(x); }
    if (a.length > 30) { a.sort((x, y) => x - y); med[i] = a[a.length >> 1]; }
  });
  medCache.set(frames, { n: frames.length, med });
  return med;
}
export function faceAt(t, role = capRole('face')) {
  const pl = playing('face', t, role); if (!pl) return null;
  const frames = roleDoc('face', role).frames;
  const br = bracket(frames, pl.src); if (!br) return null;
  const [a, b, k] = br, o = {}, tk = pl.tk;
  const med = (S.proj?.capture?.face?.cfg?.recenter ?? true) ? geoMedian(frames) : null;
  const all = takeChan(tk, 'all', pl.rt), gw = {};
  for (const [ch] of CAP_CHANNELS.face) if (ch !== 'all') gw[ch] = all * takeChan(tk, ch, pl.rt);
  FACE_KEYS.forEach((key, i) => {
    const x = a.v[i], y = b.v[i];
    o[key] = x === null || x === undefined ? (FACE_INDEX[key] >= BLEND.length ? null : 0) : (x + ((y ?? x) - x) * k - (med ? med[i] : 0)) * gw[FACE_GROUPS[i]];
  });
  return o;
}
export function bodyAt(t, role = capRole('body')) {
  const pl = playing('body', t, role); if (!pl) return null;
  const br = bracket(roleDoc('body', role).frames, pl.src); if (!br) return null;
  const [a, b, k] = br;
  if (a.p.length !== b.p.length) return k < 0.5 ? a.p : b.p;   // toma antigua (x,y,z) junto a una nueva (con visibilidad)
  const out = a.p.map((x, i) => x + (b.p[i] - x) * k);
  if (out.length >= MIC_POSE_OFF + 5) {
    // interpolacion por camino corto para el cuaternion del microfono
    const o = MIC_POSE_OFF + 1;
    let dot = 0;
    for (let i = 0; i < 4; i++) dot += a.p[o + i] * b.p[o + i];
    const s = dot < 0 ? -1 : 1;
    let n = 0;
    for (let i = 0; i < 4; i++) {
      out[o + i] = a.p[o + i] + (s * b.p[o + i] - a.p[o + i]) * k;
      n += out[o + i] * out[o + i];
    }
    if (n > 1e-8) {
      n = Math.sqrt(n);
      for (let i = 0; i < 4; i++) out[o + i] /= n;
    }
  }
  return out;
}
// intensidades del cuerpo en t ({canal: 0..1}; null = todo a 1)
export function bodyWeights(t, role = capRole('body')) {
  const pl = playing('body', t, role); if (!pl) return null;
  const tk = pl.tk; if (!tk.keys && !tk.w) return null;
  const all = takeChan(tk, 'all', pl.rt), o = {};
  for (const [ch] of CAP_CHANNELS.body) if (ch !== 'all') o[ch] = all * takeChan(tk, ch, pl.rt);
  return o;
}

// lo que se ve ahora: en vivo si el movil esta en ese modo (o grabando), si no lo grabado
// lo en vivo solo se ve en el musico elegido para grabar; los demas reproducen lo suyo
export function faceNow(role = capRole('face')) {
  if (role === capRole('face') && hasFace() && CAP.ok && CAP.live && (CAP.rec || !S.playing)) return CAP.live;
  return faceAt(S.t, role);
}
export function bodyNow(role = capRole('body')) {
  if (role === capRole('body') && capKind() === 'body' && CAP.ok && CAP.liveBody && (CAP.rec || !S.playing)) return CAP.liveBody;
  return bodyAt(S.t, role);
}
