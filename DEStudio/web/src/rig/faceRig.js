// Blendshapes de la captura -> rig facial de los personajes de WoR.
// El rig (igual en los 17 modelos de la banda; nombres de las QBKeys del juego) son 30 huesos hijos de b006 Bone_Head:
// mandibula, ojos, parpados, cejas, mejillas, labios, nariz y lengua. Las animaciones faciales del juego los
// mueven asi (medido en 41 animaciones de 3 canciones, percentil 95): labio inferior ~35 mm (va con la mandibula,
// pero cuelga de la cabeza), comisuras ~17 mm, cejas ~12 mm, mejillas ~12 mm, mandibula ~23 grados, parpados ~38
// grados, ojos ~23 grados. Las magnitudes de abajo estan en ese rango.
// Todo se calcula en el marco de la cabeza EN LA POSE DE ENLACE (+X izquierda del personaje, +Y arriba, +Z delante)
// y se pasa al espacio local de cada hueso: el resultado no depende de la animacion del cuerpo, y es exactamente lo
// que se exporta al .ska facial.
import * as THREE from 'three';
import { GEO_BONES, GEO_ROT, GEO_JAW_ROT, GEO_TOTAL } from '../capture/faceGeo.js';

export const FB = {
  neck: 5, head: 6, jaw: 63, eyeL: 64, eyeR: 65, lidUpL: 66, lidUpR: 67, mouthL: 68, mouthR: 69, lipLoMid: 70,
  lipUpMid: 71, browL: 72, browR: 73, browMid: 74, browMidL: 75, browMidR: 76, cheekL: 77, cheekR: 78, cheekUpL: 79,
  cheekUpR: 80, lidLoL: 81, lidLoR: 82, lipLoCornerL: 83, lipLoCornerR: 84, lipLoL: 85, lipLoR: 86,
  lipUpCornerL: 87, lipUpCornerR: 88, lipUpL: 89, lipUpR: 90, nostrils: 91, tongue: 92,
};
export const FACE_BONES = Array.from({ length: 30 }, (_, i) => 63 + i);

// huesos que arrastra la mandibula (peso 1 = entero)
const JAW_FOLLOW = [[FB.lipLoMid, 1], [FB.lipLoL, 1], [FB.lipLoR, 1], [FB.lipLoCornerL, 0.85], [FB.lipLoCornerR, 0.85],
  [FB.mouthL, 0.5], [FB.mouthR, 0.5], [FB.tongue, 0.8]];

// ---- tabla de gestos: [canal, hueso, 't' (mm) | 'r' (grados), x, y, z, grupo de intensidad] ----
const T = [];
const add = (ch, bones, kind, x, y, z, g) => { for (const b of [].concat(bones)) T.push([ch, b, kind, x, y, z, g]); };
const LIP_UP = [FB.lipUpMid, FB.lipUpL, FB.lipUpR], LIP_LO = [FB.lipLoMid, FB.lipLoL, FB.lipLoR];
for (const [S, s, B] of [
  ['Left', 1, { mouth: FB.mouthL, upC: FB.lipUpCornerL, loC: FB.lipLoCornerL, up: FB.lipUpL, lo: FB.lipLoL, cheek: FB.cheekL,
    cheekUp: FB.cheekUpL, lidUp: FB.lidUpL, lidLo: FB.lidLoL, brow: FB.browL, browMid: FB.browMidL, eye: FB.eyeL }],
  ['Right', -1, { mouth: FB.mouthR, upC: FB.lipUpCornerR, loC: FB.lipLoCornerR, up: FB.lipUpR, lo: FB.lipLoR, cheek: FB.cheekR,
    cheekUp: FB.cheekUpR, lidUp: FB.lidUpR, lidLo: FB.lidLoR, brow: FB.browR, browMid: FB.browMidR, eye: FB.eyeR }],
]) {
  const corners = [B.mouth, B.upC, B.loC];
  add('mouthSmile' + S, corners, 't', s * 11, 9, -4, 'mouth');
  add('mouthSmile' + S, [B.up, B.lo], 't', s * 3, 2.5, -1, 'mouth');
  add('mouthSmile' + S, B.cheekUp, 't', s * 2, 7, 2, 'mouth');
  add('mouthSmile' + S, B.cheek, 't', s * 3, 5, 2, 'mouth');
  add('mouthSmile' + S, B.lidLo, 'r', -8, 0, 0, 'eyes');
  add('mouthFrown' + S, corners, 't', s * 2, -9, 0, 'mouth');
  add('mouthFrown' + S, B.lo, 't', 0, -2, 0, 'mouth');
  add('mouthDimple' + S, corners, 't', s * 5, 0, -5, 'mouth');
  add('mouthStretch' + S, corners, 't', s * 12, -4, -2, 'mouth');
  add('mouthStretch' + S, B.lo, 't', s * 3, -3, 0, 'mouth');
  add('mouthStretch' + S, B.up, 't', s * 2, 0, 0, 'mouth');
  add('mouthPress' + S, B.up, 't', 0, -2, -1, 'mouth');
  add('mouthPress' + S, B.lo, 't', 0, 3, -1, 'mouth');
  add('mouthPress' + S, [B.upC, B.loC], 't', 0, 0, -2, 'mouth');
  add('mouthLowerDown' + S, B.lo, 't', 0, -10, 1, 'mouth');
  add('mouthLowerDown' + S, B.loC, 't', 0, -6, 0, 'mouth');
  add('mouthLowerDown' + S, FB.lipLoMid, 't', 0, -5, 0, 'mouth');
  add('mouthUpperUp' + S, B.up, 't', 0, 8, 1, 'mouth');
  add('mouthUpperUp' + S, B.upC, 't', 0, 5, 0, 'mouth');
  add('mouthUpperUp' + S, FB.lipUpMid, 't', 0, 4, 0, 'mouth');
  add('cheekSquint' + S, B.cheekUp, 't', 0, 6, 1, 'mouth');
  add('cheekSquint' + S, B.lidLo, 'r', -10, 0, 0, 'eyes');
  add('noseSneer' + S, FB.nostrils, 't', 0, 3, 0, 'mouth');
  add('noseSneer' + S, B.cheekUp, 't', 0, 4, 0, 'mouth');
  add('noseSneer' + S, B.upC, 't', 0, 3, 0, 'mouth');
  add('noseSneer' + S, B.browMid, 't', -s * 2, -4, 0, 'brow');
  add('browDown' + S, [B.brow, B.browMid], 't', -s * 3, -8, 1, 'brow');
  add('browDown' + S, FB.browMid, 't', 0, -4, 0, 'brow');
  add('browOuterUp' + S, B.brow, 't', 0, 13, 0, 'brow');
  add('browOuterUp' + S, B.browMid, 't', 0, 5, 0, 'brow');
  add('eyeBlink' + S, B.lidUp, 'r', 42, 0, 0, 'lids');
  add('eyeBlink' + S, B.lidLo, 'r', -8, 0, 0, 'lids');
  add('eyeSquint' + S, B.lidUp, 'r', 10, 0, 0, 'lids');
  add('eyeSquint' + S, B.lidLo, 'r', -15, 0, 0, 'lids');
  add('eyeWide' + S, B.lidUp, 'r', -14, 0, 0, 'lids');
  add('eyeLookUp' + S, B.eye, 'r', -20, 0, 0, 'eyes');
  add('eyeLookUp' + S, B.lidUp, 'r', -8, 0, 0, 'eyes');
  add('eyeLookDown' + S, B.eye, 'r', 20, 0, 0, 'eyes');
  add('eyeLookDown' + S, B.lidUp, 'r', 12, 0, 0, 'eyes');
  add('eyeLookOut' + S, B.eye, 'r', 0, s * 25, 0, 'eyes');
  add('eyeLookIn' + S, B.eye, 'r', 0, -s * 25, 0, 'eyes');
}
add('browInnerUp', FB.browMid, 't', 0, 13, 0, 'brow');
add('browInnerUp', [FB.browMidL, FB.browMidR], 't', 0, 11, 0, 'brow');
add('browInnerUp', [FB.browL, FB.browR], 't', 0, 3, 0, 'brow');
add('cheekPuff', FB.cheekL, 't', 10, 0, 3, 'mouth');
add('cheekPuff', FB.cheekR, 't', -10, 0, 3, 'mouth');
add('cheekPuff', FB.cheekUpL, 't', 5, 0, 2, 'mouth');
add('cheekPuff', FB.cheekUpR, 't', -5, 0, 2, 'mouth');
add('mouthFunnel', LIP_UP, 't', 0, 3, 7, 'mouth');
add('mouthFunnel', LIP_LO, 't', 0, -3, 7, 'mouth');
add('mouthFunnel', [FB.mouthL, FB.lipUpCornerL, FB.lipLoCornerL], 't', -5, 0, 3, 'mouth');
add('mouthFunnel', [FB.mouthR, FB.lipUpCornerR, FB.lipLoCornerR], 't', 5, 0, 3, 'mouth');
add('mouthPucker', [FB.mouthL, FB.lipUpCornerL, FB.lipLoCornerL], 't', -10, 0, 4, 'mouth');
add('mouthPucker', [FB.mouthR, FB.lipUpCornerR, FB.lipLoCornerR], 't', 10, 0, 4, 'mouth');
add('mouthPucker', [...LIP_UP, ...LIP_LO], 't', 0, 0, 8, 'mouth');
const MOUTH_ALL = [FB.mouthL, FB.mouthR, ...LIP_UP, ...LIP_LO, FB.lipUpCornerL, FB.lipUpCornerR, FB.lipLoCornerL, FB.lipLoCornerR];
add('mouthLeft', MOUTH_ALL, 't', 9, 0, 0, 'mouth');
add('mouthRight', MOUTH_ALL, 't', -9, 0, 0, 'mouth');
add('mouthRollLower', LIP_LO, 't', 0, 3, -6, 'mouth');
add('mouthRollUpper', LIP_UP, 't', 0, -3, -6, 'mouth');
add('mouthShrugLower', LIP_LO, 't', 0, 5, 2, 'mouth');
add('mouthShrugUpper', LIP_UP, 't', 0, 4, 1, 'mouth');
add('mouthClose', [...LIP_LO, FB.lipLoCornerL, FB.lipLoCornerR], 't', 0, 10, 0, 'mouth');
add('jawForward', [FB.jaw, ...JAW_FOLLOW.map(f => f[0])], 't', 0, 0, 7, 'mouth');
export const FACE_TABLE = T;

const D = THREE.MathUtils.degToRad;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// ---- contencion: que se vea la expresion sin deformar la cara ----
// MediaPipe dispara a la vez varios canales para un solo gesto (al sonreir: sonrisa + estirar + hoyuelo + labio arriba
// y abajo) y sumarlos tal cual llevaba las comisuras a ~30 mm. Tres pasos:
//  1) curva por canal: zona muerta pequena (quita el temblor de la cara en reposo) y compresion de los valores altos
//     (lo pequeno se ve igual; lo grande se queda en ~70 %)
//  2) canales que se pisan: lo que ya hace la sonrisa o la mandibula no se suma otra vez
//  3) tope suave por hueso con las amplitudes medidas en las caras del juego (percentil 95)
const PAIRS = ['mouthSmile', 'mouthFrown', 'mouthDimple', 'mouthStretch', 'mouthPress', 'mouthLowerDown', 'mouthUpperUp', 'cheekSquint', 'noseSneer'];
export function shapeFace(v, cfg = {}) {
  const k = clamp(cfg.soft ?? 0.6, 0, 1), sym = clamp(cfg.sym ?? 0.4, 0, 1), dz = 0.04 + 0.06 * k, o = {};
  const curve = x => { x = clamp((x - dz) / (1 - dz), 0, 1); return x * (1 - 0.4 * k * x); };
  for (const key in v) o[key] = typeof v[key] === 'number' && !(key === 'yaw' || key === 'pitch' || key === 'roll') ? curve(v[key]) : v[key];
  // boca simetrica en parte (la deteccion de un lado suele bailar mas que la del otro y tuerce la boca)
  for (const P of PAIRS) {
    const l = o[P + 'Left'] || 0, r = o[P + 'Right'] || 0, m = (l + r) / 2;
    o[P + 'Left'] = l + (m - l) * sym; o[P + 'Right'] = r + (m - r) * sym;
  }
  const g = n => o[n] || 0;
  for (const S of ['Left', 'Right']) {
    const sm = g('mouthSmile' + S);
    o['mouthStretch' + S] = g('mouthStretch' + S) * (1 - 0.8 * sm);       // sonreir ya estira
    o['mouthDimple' + S] = g('mouthDimple' + S) * (1 - 0.7 * sm);
    o['mouthUpperUp' + S] = g('mouthUpperUp' + S) * (1 - 0.6 * sm);
    o['cheekSquint' + S] = g('cheekSquint' + S) * (1 - 0.5 * sm);
    o['mouthLowerDown' + S] = g('mouthLowerDown' + S) * (1 - 0.85 * clamp(g('jawOpen') * 1.5, 0, 1)) * (1 - 0.5 * sm);  // la mandibula ya baja el labio
    o['mouthFrown' + S] = g('mouthFrown' + S) * (1 - sm);                 // no a la vez que la sonrisa
  }
  o.mouthClose = g('mouthClose') * (1 - clamp(g('jawOpen') * 2, 0, 1));
  o.mouthPucker = g('mouthPucker') * (1 - 0.5 * g('mouthFunnel'));
  return o;
}
// tope por hueso (mm) y para los giros (grados)
const LIM_T = new Map([
  // cerca del percentil 95 de las caras del juego (comisuras ~24 mm, cejas ~18, mejillas ~16, labio de arriba ~12)
  ...[FB.mouthL, FB.mouthR, FB.lipUpCornerL, FB.lipUpCornerR, FB.lipLoCornerL, FB.lipLoCornerR].map(b => [b, 20]),
  ...[FB.lipUpMid, FB.lipUpL, FB.lipUpR].map(b => [b, 11]), ...[FB.lipLoMid, FB.lipLoL, FB.lipLoR].map(b => [b, 14]),
  ...[FB.cheekL, FB.cheekR, FB.cheekUpL, FB.cheekUpR].map(b => [b, 14]),
  ...[FB.browL, FB.browR, FB.browMid, FB.browMidL, FB.browMidR].map(b => [b, 16]), [FB.nostrils, 6], [FB.jaw, 6], [FB.tongue, 6],
]);
const LIM_R = new Map([[FB.lidUpL, 40], [FB.lidUpR, 40], [FB.lidLoL, 14], [FB.lidLoR, 14], [FB.eyeL, 22], [FB.eyeR, 22]]);
// tope del giro medido de cada parche (grados; por debajo del percentil 95 del juego, que incluye la mandibula)
const LIM_TOTAL = 45;   // labio de abajo con la boca abierta (el juego llega a ~47 mm)
const NONE = new Set();
const LIM_G = name => (/^brow/.test(name) ? 16 : /^cheek/.test(name) ? 13 : /Corner/.test(name) ? 26 : 24);
const softLen = (a, L) => { const n = Math.hypot(a[0], a[1], a[2]); if (n < 1e-6) return; const f = L * Math.tanh(n / L) / n; a[0] *= f; a[1] *= f; a[2] *= f; };

// En la pose de enlace: orientacion de la cabeza respecto al personaje y escala (constantes del modelo)
export function prepareFace(c) {
  const head = c.bones[FB.head]; if (!head || !c.root) return;
  c.root.updateMatrixWorld(true);
  const rq = c.root.getWorldQuaternion(new THREE.Quaternion()), hq = head.getWorldQuaternion(new THREE.Quaternion());
  const rs = c.root.getWorldScale(new THREE.Vector3()), hs = head.getWorldScale(new THREE.Vector3());
  c.faceH = rq.clone().invert().multiply(hq);           // cabeza en el marco del personaje
  c.faceHi = c.faceH.clone().invert();
  c.faceS = new THREE.Vector3(hs.x / rs.x, hs.y / rs.y, hs.z / rs.z);
}

// ---- compensacion de la piel ----
// La piel no sigue al hueso entero: cerca de cada hueso de la cara, los vertices llevan solo un 25-55 % de su peso
// (medido en los modelos de la banda), el resto es de los huesos vecinos y de la cabeza. Si el hueso se mueve lo que
// se movio tu piel, la del personaje se mueve la mitad o menos: por eso se veia neutral. Para cada personaje se
// calcula cuanto tiene que moverse cada hueso para que la piel cercana se mueva LO MISMO que la tuya (minimos
// cuadrados sobre sus pesos, contando a los vecinos que tambien se mueven). No exagera: copia el movimiento de la piel.
// El labio de abajo y sus comisuras no (los mueve tambien la mandibula girando; van con su posicion medida).
const COMP_SKIP = new Set(['lipLoMid', 'lipLoL', 'lipLoR', 'lipLoCornerL', 'lipLoCornerR']);
const COMP_NEAR = 12;        // vertices por hueso (los mas cercanos con peso de ese hueso)
function solveSym(M, n) {    // inversa de una matriz simetrica definida positiva (Gauss-Jordan)
  const A = M.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
  for (let i = 0; i < n; i++) {
    let p = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
    [A[i], A[p]] = [A[p], A[i]];
    const d = A[i][i] || 1e-9; for (let j = 0; j < 2 * n; j++) A[i][j] /= d;
    for (let r = 0; r < n; r++) if (r !== i) { const f = A[r][i]; if (f) for (let j = 0; j < 2 * n; j++) A[r][j] -= f * A[i][j]; }
  }
  return A.map(r => r.slice(n));
}
export function skinComp(c) {
  if (c.skinG !== undefined) return c.skinG;
  c.skinG = null;
  const names = GEO.map(g => g[0]), col = new Map(names.map((nm, i) => [c.bones[FB[nm]], i]));
  const C = names.map((nm, i) => (COMP_SKIP.has(nm) ? -1 : i)).filter(i => i >= 0);
  const rows = [];              // [hueso objetivo, pesos por columna]
  const v = new THREE.Vector3(), bp = new THREE.Vector3();
  c.root?.traverse(o => {
    if (!o.isSkinnedMesh || !o.geometry?.attributes?.skinIndex) return;
    const g = o.geometry, pos = g.attributes.position, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, bones = o.skeleton.bones;
    const jcol = bones.map(b => (col.has(b) ? col.get(b) : -1));
    if (!jcol.some(x => x >= 0)) return;
    for (const ci of C) {
      const j = bones.indexOf(c.bones[FB[names[ci]]]); if (j < 0) continue;
      bp.setFromMatrixPosition(o.skeleton.boneInverses[j].clone().invert());
      const cand = [];
      for (let k = 0; k < pos.count; k++) {
        let mine = 0; for (let a = 0; a < 4; a++) if (si.getComponent(k, a) === j) mine += sw.getComponent(k, a);
        if (mine < 0.05) continue;
        v.fromBufferAttribute(pos, k).applyMatrix4(o.bindMatrix);
        cand.push([v.distanceTo(bp), k]);
      }
      cand.sort((x, y) => x[0] - y[0]);
      for (const [, k] of cand.slice(0, COMP_NEAR)) {
        const w = new Array(names.length).fill(0);
        for (let a = 0; a < 4; a++) { const cc = jcol[si.getComponent(k, a)]; if (cc >= 0) w[cc] += sw.getComponent(k, a); }
        rows.push([ci, w]);
      }
    }
  });
  if (rows.length < C.length) return null;
  // d_C = P (A - W_O) m ;  P = (W_C' W_C + l I)^-1 W_C'
  const nC = C.length, idx = new Map(C.map((ci, i) => [ci, i]));
  const WtW = Array.from({ length: nC }, () => new Array(nC).fill(0));
  for (const [, w] of rows) for (let i = 0; i < nC; i++) { const wi = w[C[i]]; if (wi) for (let j = 0; j < nC; j++) WtW[i][j] += wi * w[C[j]]; }
  const tr = WtW.reduce((s, r, i) => s + r[i], 0) / nC;
  for (let i = 0; i < nC; i++) WtW[i][i] += 0.01 * tr;
  const inv = solveSym(WtW, nC);
  const R = Array.from({ length: nC }, () => new Array(names.length).fill(0));   // W_C' (A - W_O)
  for (const [tgt, w] of rows) for (let i = 0; i < nC; i++) {
    const wi = w[C[i]]; if (!wi) continue;
    R[i][tgt] += wi;
    for (let o = 0; o < names.length; o++) if (!idx.has(o) && w[o]) R[i][o] -= wi * w[o];
  }
  const G = Array.from({ length: names.length }, (_, r) => { const e = new Array(names.length).fill(0); e[r] = 1; return e; });
  for (let i = 0; i < nC; i++) {
    const row = new Array(names.length).fill(0);
    for (let k = 0; k < nC; k++) { const f = inv[i][k]; if (f) for (let o = 0; o < names.length; o++) row[o] += f * R[k][o]; }
    // tope: ningun hueso mas de 3,5 veces lo medido (zonas casi sin peso)
    const sc = Math.min(1, 3.5 / Math.max(1e-6, row[C[i]]));
    G[C[i]] = row.map(x => x * sc);
  }
  c.skinG = { G, names };
  return c.skinG;
}

// ---- malla (camara del PC): cada hueso con su desplazamiento medido, en mm en el marco de la cabeza ----
const GEO = GEO_BONES.map(([name]) => [name, FB[name], /^brow/.test(name) ? 'brow' : 'mouth']);
const GEO_SET = new Set(GEO.map(g => g[1]));
const EYE_SET = new Set([FB.eyeL, FB.eyeR]), LID_SET = new Set([FB.lidUpL, FB.lidUpR, FB.lidLoL, FB.lidLoR]);
const swapName = n => (/L$/.test(n) ? n.slice(0, -1) + 'R' : /R$/.test(n) ? n.slice(0, -1) + 'L' : n);
const GEO_PAIRS = GEO.filter(g => /L$/.test(g[0])).map(g => [g[0], swapName(g[0])]);
const dead = (x, d) => (Math.abs(x) <= d ? 0 : x - Math.sign(x) * d);
// lee la malla (con izquierda/derecha cambiadas si hace falta); null si el fotograma no la trae
// Expresividad (opcional, 0 por defecto = tus milimetros tal cual): una cara real se mueve menos que las del juego
// (cejas ~3 mm frente a ~18, comisuras ~6 frente a ~24). Factor por zona x cfg.expr para quien quiera esa escala.
// Por defecto no se exagera nada: si quieres mas gesto, lo haces tu con la cara.
const EXPR = name => (/^brow/.test(name) ? 5 : /^cheek/.test(name) ? 3.5 : /^mouth|Corner/.test(name) ? 3
  : /^lipUp/.test(name) ? 2.5 : /^lipLo/.test(name) ? 1.5 : 2);
function geoOf(v, cfg) {
  if (typeof v['g.mouthL.x'] !== 'number') return null;
  const sw = cfg.swapLR, o = {}, gain = cfg.geoGain ?? 1, ex = cfg.expr ?? 0, dz = 0.35 * (cfg.soft ?? 0.6);
  o.total = new Set();
  const full = (cfg.geo ?? 1) >= 0.999;
  for (const [name] of GEO) {
    const src = sw ? swapName(name) : name, sx = sw ? -1 : 1, k = gain * (1 + (EXPR(name) - 1) * ex);
    // labio de abajo y comisuras: el desplazamiento total medido (con la mandibula) si la toma lo trae
    const t = full && typeof v[`g.${src}.tx`] === 'number' && TOTAL_SET.has(name) ? 't' : '';
    if (t) o.total.add(name);
    o[name] = [dead(sx * (v[`g.${src}.${t}x`] || 0), dz) * k, dead(v[`g.${src}.${t}y`] || 0, dz) * k, dead(v[`g.${src}.${t}z`] || 0, dz) * k];
  }
  // simetria de la malla: 0 por defecto (lo que hace cada lado de tu boca, tal cual)
  const sym = clamp(cfg.geoSym ?? 0, 0, 1);
  for (const [l, r] of GEO_PAIRS) {
    const L = o[l], R = o[r]; if (!L || !R) continue;
    const m = [(L[0] - R[0]) / 2, (L[1] + R[1]) / 2, (L[2] + R[2]) / 2];
    o[l] = [L[0] + (m[0] - L[0]) * sym, L[1] + (m[1] - L[1]) * sym, L[2] + (m[2] - L[2]) * sym];
    o[r] = [R[0] + (-m[0] - R[0]) * sym, R[1] + (m[1] - R[1]) * sym, R[2] + (m[2] - R[2]) * sym];
  }
  const eye = s => [v[`g.eye${s}.p`] || 0, (sw ? -1 : 1) * (v[`g.eye${s}.y`] || 0)];
  o.eyeL = eye(sw ? 'R' : 'L'); o.eyeR = eye(sw ? 'L' : 'R');
  o.jawO = v['g.jaw.o'] || 0; o.jawS = (sw ? -1 : 1) * (v['g.jaw.s'] || 0); o.jawF = v['g.jaw.f'] || 0;
  // giros de los parches (vector de giro en grados); en espejo: (x, -y, -z) y lados cambiados
  if (typeof v['g.lipUpMid.rx'] === 'number') {
    const gr = cfg.geoRot ?? 1, dr = 1.2 * (cfg.soft ?? 0.6);
    o.rot = {};
    for (const [name] of GEO_ROT) {
      const src = sw ? swapName(name) : name, sx = sw ? -1 : 1;
      const r = [v[`g.${src}.rx`] || 0, sx * (v[`g.${src}.ry`] || 0), sx * (v[`g.${src}.rz`] || 0)];
      const n = Math.hypot(r[0], r[1], r[2]), f = n > dr ? (n - dr) / n * gr : 0;   // zona muerta sobre el angulo
      o.rot[name] = [r[0] * f, r[1] * f, r[2] * f];
    }
  }
  o.lids = typeof v['g.lidUpL.r'] === 'number' ? Object.fromEntries(['UpL', 'UpR', 'LoL', 'LoR'].map(k => {
    const src = sw ? k.slice(0, 2) + (k[2] === 'L' ? 'R' : 'L') : k;
    return [k, v[`g.lid${src}.r`] || 0];
  })) : null;
  return o;
}

const acc = new Map(), rot = new Map();
const TOTAL_SET = new Set(GEO_TOTAL);
const JAW_ROT = new Map(Object.entries(GEO_JAW_ROT).map(([n, k]) => [FB[n], k]));
const v3 = new THREE.Vector3(), qa = new THREE.Quaternion(), qb = new THREE.Quaternion(), eu = new THREE.Euler(),
  piv = new THREE.Vector3(), qj = new THREE.Quaternion(), qk = new THREE.Quaternion(), ID = new THREE.Quaternion();

// char -> local de la cabeza
const toHeadVec = (c, x, y, z) => v3.set(x, y, z).applyQuaternion(c.faceHi).divide(c.faceS);
const toHeadQuat = (c, qChar, out) => out.copy(c.faceHi).multiply(qChar).multiply(qb.copy(c.faceH));

// v: valores por nombre (FACE_KEYS), cfg: intensidades. Mueve los 30 huesos de la cara desde su pose actual.
export function applyFaceRig(c, v, cfg) {
  if (!c.faceH) prepareFace(c);
  if (!c.faceH) return;
  const B = c.bones, g = { mouth: cfg.mouth ?? 1, brow: cfg.brow ?? 1, eyes: cfg.eyes ?? 1, lids: cfg.lids ?? 1 };
  const sw = cfg.swapLR, sv = shapeFace(v, cfg), soft = (cfg.soft ?? 0.6) > 0;
  const val = k => {
    if (sw) k = k.endsWith('Left') ? k.slice(0, -4) + 'Right' : k.endsWith('Right') ? k.slice(0, -5) + 'Left' : k;
    const x = sv[k]; return typeof x === 'number' ? x : 0;
  };
  acc.clear(); rot.clear();
  const geo = (cfg.geo ?? 1) > 0 ? geoOf(v, cfg) : null, gm = geo ? clamp(cfg.geo ?? 1, 0, 1) : 0;
  // huesos con desplazamiento total medido (solo si la malla manda del todo; mezclada, se queda el modelo de bisagra)
  const totalB = gm >= 0.999 && geo.total.size ? new Set([...geo.total].map(n => FB[n])) : NONE;
  for (const [ch, b, kind, x, y, z, grp] of FACE_TABLE) {
    let w = val(ch) * g[grp]; if (!w) continue;
    if (gm && ((kind === 't' && GEO_SET.has(b)) || (kind === 'r' && EYE_SET.has(b) && ch.startsWith('eyeLook'))
      || (kind === 'r' && LID_SET.has(b) && geo.lids) || ch === 'jawForward')) w *= 1 - gm;   // lo pone la malla
    if (!w) continue;
    const m = kind === 't' ? acc : rot;
    const a = m.get(b) || [0, 0, 0]; a[0] += x * w; a[1] += y * w; a[2] += z * w; m.set(b, a);
  }
  // mandibula: abrir (eje lateral) y de lado; el labio inferior, las comisuras y la lengua giran con ella
  const jb = B[FB.jaw];
  // apertura: curva suave hasta el maximo (sin pasarse aunque se suba "Mandibula")
  const jo = val('jawOpen') * (cfg.jaw ?? 1), jm = cfg.jawMax ?? 20;
  let open = (soft ? Math.tanh(jo * 1.3) / Math.tanh(1.3) : clamp(jo, 0, 1.15)) * jm, side = (val('jawLeft') - val('jawRight')) * 8;
  if (gm) {   // con la malla: el angulo medido (mismo tope suave)
    const jg = Math.max(0, geo.jawO - 0.6) * (cfg.jaw ?? 1), og = soft ? jm * 1.15 * Math.tanh(jg / (jm * 1.15)) : Math.min(jg, jm * 1.15);
    open += (og - open) * gm; side += (clamp(geo.jawS, -10, 10) - side) * gm;
  }
  if (gm) {
    // compensacion de la piel (por defecto entera; 0 = el hueso se mueve lo medido)
    const kc = clamp(cfg.skin ?? 1, 0, 1), sc = kc > 0 ? skinComp(c) : null;
    if (sc) {
      const m = sc.names.map(nm => geo[nm] || [0, 0, 0]);
      const out = sc.G.map(row => [0, 1, 2].map(ax => row.reduce((s2, f, o) => s2 + f * m[o][ax], 0)));
      sc.names.forEach((nm, i) => { if (geo[nm]) geo[nm] = [0, 1, 2].map(ax => m[i][ax] + (out[i][ax] - m[i][ax]) * kc); });
    }
    for (const [name, b, grp] of GEO) {
      const d = geo[name]; if (!d || !B[b]) continue;
      const a = acc.get(b) || [0, 0, 0], k = gm * g[grp];
      a[0] += d[0] * k; a[1] += d[1] * k; a[2] += d[2] * k; acc.set(b, a);
    }
    for (const [s, b] of [['eyeL', FB.eyeL], ['eyeR', FB.eyeR]]) {
      const [p, y] = geo[s], a = rot.get(b) || [0, 0, 0], k = gm * g.eyes;
      a[0] += -p * k; a[1] += y * k; rot.set(b, a);
    }
    // parpados medidos; un parpadeo que la malla no llega a cerrar del todo lo completa el gesto (mas fiable cerrado)
    if (geo.lids) {
      const bl = { L: val('eyeBlinkLeft'), R: val('eyeBlinkRight') };
      for (const [k, b] of [['UpL', FB.lidUpL], ['UpR', FB.lidUpR], ['LoL', FB.lidLoL], ['LoR', FB.lidLoR]]) {
        let r = geo.lids[k] * (cfg.lidGain ?? 1.15);
        if (k.startsWith('Up')) r = Math.max(r, bl[k[2]] * 42); else r = Math.min(r, -bl[k[2]] * 8);
        const a = rot.get(b) || [0, 0, 0]; a[0] += r * gm * g.lids; rot.set(b, a);
      }
    }
    // mandibula adelante / atras (la arrastran labio de abajo, comisuras y lengua)
    const jf = clamp(geo.jawF, -6, 9) * gm * g.mouth;
    if (Math.abs(jf) > 0.3) for (const [b, k] of [[FB.jaw, 1], ...JAW_FOLLOW]) { if (!B[b] || totalB.has(b)) continue; const a = acc.get(b) || [0, 0, 0]; a[2] += jf * k; acc.set(b, a); }
  }
  if (jb && (open > 0.05 || Math.abs(side) > 0.05)) {
    toHeadQuat(c, qa.setFromEuler(eu.set(D(open), D(side), 0, 'YXZ')), qj);
    piv.copy(jb.position);
    jb.quaternion.premultiply(qj);
    for (const [i, k] of JAW_FOLLOW) {
      const b = B[i]; if (!b) continue;
      qk.copy(ID).slerp(qj, k);
      if (!totalB.has(i)) b.position.sub(piv).applyQuaternion(qk).add(piv);   // con total medido ya va en su sitio
      const kr = JAW_ROT.get(i);   // y giran con ella (como en el juego), no solo se desplazan
      if (kr) b.quaternion.premultiply(qk.copy(ID).slerp(qj, kr));
    }
  }
  if (soft) {
    for (const [b, a] of acc) if (LIM_T.has(b)) softLen(a, totalB.has(b) ? LIM_TOTAL : LIM_T.get(b));
    for (const [b, a] of rot) if (LIM_R.has(b)) { const L = LIM_R.get(b); for (let i = 0; i < 3; i++) a[i] = L * Math.tanh(a[i] / L); }
  }
  for (const [b, a] of acc) { const bone = B[b]; if (bone) bone.position.add(toHeadVec(c, a[0] / 1000, a[1] / 1000, a[2] / 1000)); }
  // giro medido de cada parche de la malla (labios, cejas, mejillas)
  if (gm && geo.rot) for (const [name, r] of Object.entries(geo.rot)) {
    const bone = B[FB[name]]; if (!bone) continue;
    const grp = /^brow/.test(name) ? 'brow' : 'mouth', k = gm * g[grp];
    let n = Math.hypot(r[0], r[1], r[2]) * k; if (n < 1e-3) continue;
    if (soft) { const L = LIM_G(name); n = L * Math.tanh(n / L); }
    v3.set(r[0], r[1], r[2]).normalize();
    toHeadQuat(c, qa.setFromAxisAngle(v3, D(n)), qj);
    bone.quaternion.premultiply(qj);
  }
  for (const [b, a] of rot) {
    const bone = B[b]; if (!bone) continue;
    toHeadQuat(c, qa.setFromEuler(eu.set(D(a[0]), D(a[1]), D(a[2]), 'YXZ')), qj);
    bone.quaternion.premultiply(qj);
  }
}

// Cabeza y cuello (40 / 60 %) en el marco del personaje
const pw = new THREE.Quaternion(), rq = new THREE.Quaternion(), dq = new THREE.Quaternion(), tq = new THREE.Quaternion();
export function rotateInChar(bone, root, qChar) {
  if (!bone?.parent) return;
  root.getWorldQuaternion(rq);
  bone.parent.getWorldQuaternion(pw);
  dq.copy(rq).multiply(qChar).multiply(tq.copy(rq).invert());
  dq.premultiply(tq.copy(pw).invert()).multiply(pw);
  bone.quaternion.premultiply(dq);
  bone.updateMatrixWorld(true);
}
export function applyHeadRig(c, v, cfg) {
  if (typeof v.yaw !== 'number') return;
  const k = cfg.head ?? 0.8, m = cfg.mirrorHead === false ? 1 : -1;
  const yaw = D(v.yaw) * k * m, pitch = D(v.pitch) * k * (cfg.invPitch ? -1 : 1), roll = D(v.roll) * k * m;
  c.root.updateMatrixWorld(true);
  rotateInChar(c.bones[FB.neck], c.root, qa.setFromEuler(eu.set(pitch * 0.4, yaw * 0.4, roll * 0.4, 'YXZ')));
  rotateInChar(c.bones[FB.head], c.root, qa.setFromEuler(eu.set(pitch * 0.6, yaw * 0.6, roll * 0.6, 'YXZ')));
}
