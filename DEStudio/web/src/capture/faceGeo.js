// Rostro por geometria: cada hueso de la cara de WoR sigue a SUS puntos de la malla de MediaPipe (478 puntos, con
// iris), en milimetros, en vez de salir de una mezcla de 52 gestos. Lo mide la camara del PC (el telefono solo manda
// gestos: con el, la cara sigue saliendo de la tabla de gestos de faceRig.js).
//  1) Puntos en pixeles (x*W, y*H, z*W). Se alinean con la cara en reposo (calibracion) usando solo puntos que no se
//     mueven al gesticular (rabillos de los ojos, puente de la nariz, frente, sienes): giro + escala + posicion por el
//     metodo de Horn. Lo que queda es el gesto, sin el movimiento de la cabeza.
//  2) Se pasa al marco de la cabeza en reposo (+X izquierda del cantante, +Y arriba, +Z delante) y a mm con la
//     distancia entre los rabillos exteriores de los ojos (~95 mm en un adulto).
//  3) Mandibula: angulo de apertura y de lado alrededor de una bisagra estimada; a los labios de abajo se les quita lo
//     que ya mueve la mandibula (en el rig cuelgan de ella con estos mismos pesos).
//  4) Ojos: el iris respecto al centro del ojo -> giro (globo de ~12 mm de radio).
//  5) Parpados: el borde de arriba y el de abajo respecto a los rabillos -> giro de cada parpado sobre el globo
//     (bajar el de arriba / subir el de abajo cierra). Mandibula adelante / atras: lo que avanza la barbilla aparte
//     del giro.
// La lengua no se puede medir: MediaPipe no la ve (ni en la malla ni en los gestos); sigue a la mandibula.
// Canales: 'g.<hueso>.x|y|z' (mm), 'g.eyeL.p|y', 'g.eyeR.p|y' (grados), 'g.jaw.o|s' (grados), 'g.jaw.f' (mm),
// 'g.lidUpL|R.r', 'g.lidLoL|R.r' (grados; + cierra el de arriba, - cierra el de abajo, como en el rig). Izquierda/derecha =
// las del cantante.
import * as THREE from 'three';

export const EYE_SPAN_MM = 95;
// [hueso (nombre de FB en faceRig.js), puntos de MediaPipe que lo mueven]
export const GEO_BONES = [
  ['mouthL', [291]], ['mouthR', [61]],
  ['lipUpCornerL', [409, 270]], ['lipUpCornerR', [185, 40]],
  ['lipLoCornerL', [375, 321]], ['lipLoCornerR', [146, 91]],
  ['lipUpMid', [0, 11]], ['lipLoMid', [17, 16]],
  ['lipUpL', [267, 269]], ['lipUpR', [37, 39]],
  ['lipLoL', [314, 315]], ['lipLoR', [84, 85]],
  ['browL', [334, 293, 300]], ['browR', [105, 63, 70]],
  ['browMidL', [336, 296]], ['browMidR', [107, 66]], ['browMid', [9, 8]],
  ['cheekL', [425, 411, 427]], ['cheekR', [205, 187, 207]],
  ['cheekUpL', [330, 349]], ['cheekUpR', [101, 120]],
  ['nostrils', [358, 129, 2]],
];
// los que arrastra la mandibula (mismos pesos que JAW_FOLLOW en faceRig.js)
// giro que reciben de la mandibula (en el juego el labio de abajo gira con ella; las comisuras de la boca no)
export const GEO_JAW_ROT = { lipLoMid: 1, lipLoL: 1, lipLoR: 1, lipLoCornerL: 0.85, lipLoCornerR: 0.85 };
export const GEO_JAW_W = { lipLoMid: 1, lipLoL: 1, lipLoR: 1, lipLoCornerL: 0.85, lipLoCornerR: 0.85, mouthL: 0.5, mouthR: 0.5 };
const STABLE = [33, 133, 362, 263, 168, 6, 197, 195, 10, 151, 9, 108, 337, 234, 454, 127, 356, 21, 251];
const EYES = { L: { iris: 473, a: 362, b: 263, up: 386, lo: 374 }, R: { iris: 468, a: 133, b: 33, up: 159, lo: 145 } };
const CHIN = 152;
export const GEO_KEYS = [
  ...GEO_BONES.flatMap(([b]) => ['x', 'y', 'z'].map(a => `g.${b}.${a}`)),
  'g.eyeL.p', 'g.eyeL.y', 'g.eyeR.p', 'g.eyeR.y', 'g.jaw.o', 'g.jaw.s', 'g.jaw.f',
  'g.lidUpL.r', 'g.lidUpR.r', 'g.lidLoL.r', 'g.lidLoR.r',
];
// Giro de cada hueso (el juego tambien los gira: labios ~35-50 grados, cejas y mejillas ~15-20, percentil 95 de 109
// animaciones faciales; comisuras y nariz casi nada). Se mide con un parche de la malla alrededor del hueso (borde
// exterior + interior de los labios, ceja de arriba + de abajo, mejilla en abanico): giro del parche entre el reposo y
// ahora, por Horn. Canal 'g.<hueso>.rx|ry|rz' = vector de giro en grados (eje * angulo), marco de la cabeza.
export const GEO_ROT = [
  ['lipUpMid', [0, 13, 37, 267, 82, 312, 11, 12]], ['lipLoMid', [17, 14, 84, 314, 87, 317, 16, 15]],
  ['lipUpL', [267, 269, 312, 311, 0, 270]], ['lipUpR', [37, 39, 82, 81, 0, 40]],
  ['lipLoL', [314, 405, 317, 402, 321, 17]], ['lipLoR', [84, 181, 87, 178, 91, 17]],
  ['lipUpCornerL', [409, 270, 415, 310, 291, 269]], ['lipUpCornerR', [185, 40, 191, 80, 61, 39]],
  ['lipLoCornerL', [375, 321, 324, 318, 291, 405]], ['lipLoCornerR', [146, 91, 95, 88, 61, 181]],
  ['browL', [334, 293, 300, 283, 282, 276]], ['browR', [105, 63, 70, 53, 52, 46]],
  ['browMidL', [336, 296, 285, 295, 334, 282]], ['browMidR', [107, 66, 55, 65, 105, 52]],
  ['cheekL', [425, 411, 427, 426, 436, 280, 352]], ['cheekR', [205, 187, 207, 206, 216, 50, 123]],
  ['cheekUpL', [330, 349, 347, 348, 266, 280]], ['cheekUpR', [101, 120, 118, 119, 36, 50]],
];
export const GEO_ROT_KEYS = GEO_ROT.flatMap(([b]) => ['rx', 'ry', 'rz'].map(a => `g.${b}.${a}`));
GEO_KEYS.push(...GEO_ROT_KEYS);   // detras: las tomas y calibraciones de antes siguen valiendo
// Labio de abajo y comisuras: desplazamiento TOTAL (con lo que hace la mandibula). El rig lo usa tal cual en vez de
// girarlos alrededor de una bisagra estimada: la boca se abre con la forma de la tuya, no con la de un modelo.
export const GEO_TOTAL = Object.keys(GEO_JAW_W);
export const GEO_TOTAL_KEYS = GEO_TOTAL.flatMap(b => ['tx', 'ty', 'tz'].map(a => `g.${b}.${a}`));
GEO_KEYS.push(...GEO_TOTAL_KEYS);
// todos los puntos que se guardan en la calibracion (indices en este orden; los de los parches van al final, asi una
// calibracion anterior, mas corta, sigue sirviendo para lo demas)
const GEO_POINTS_V1 = [...new Set([...STABLE, ...GEO_BONES.flatMap(b => b[1]), CHIN,
  ...Object.values(EYES).flatMap(e => [e.iris, e.a, e.b, e.up, e.lo])])];
export const GEO_POINTS = [...new Set([...GEO_POINTS_V1, ...GEO_ROT.flatMap(b => b[1])])];
export const GEO_V1_COUNT = GEO_POINTS_V1.length;
const V1_LEN = GEO_V1_COUNT * 3;
const SLOT = new Map(GEO_POINTS.map((p, i) => [p, i]));

// lms: puntos normalizados de MediaPipe -> [x,y,z]*GEO_POINTS en pixeles; null si faltan (sin iris: modelo viejo)
export function geoPoints(lms, W, H) {
  if (!lms || lms.length < 478) return null;
  const o = new Array(GEO_POINTS.length * 3);
  GEO_POINTS.forEach((p, i) => { const q = lms[p]; o[i * 3] = q.x * W; o[i * 3 + 1] = q.y * H; o[i * 3 + 2] = (q.z || 0) * W; });
  return o;
}
const V = (arr, p, out = new THREE.Vector3()) => { const i = SLOT.get(p) * 3; return out.set(arr[i], arr[i + 1], arr[i + 2]); };

// Horn: cuaternion que lleva los puntos a (centrados) sobre los b (centrados); autovector mayor por potencias
function hornQuat(A, B) {
  let Sxx = 0, Sxy = 0, Sxz = 0, Syx = 0, Syy = 0, Syz = 0, Szx = 0, Szy = 0, Szz = 0, c = 0;
  for (let i = 0; i < A.length; i++) {
    const a = A[i], b = B[i];
    Sxx += a.x * b.x; Sxy += a.x * b.y; Sxz += a.x * b.z; Syx += a.y * b.x; Syy += a.y * b.y; Syz += a.y * b.z;
    Szx += a.z * b.x; Szy += a.z * b.y; Szz += a.z * b.z; c += a.length() * b.length();
  }
  const N = [
    [Sxx + Syy + Szz + c, Syz - Szy, Szx - Sxz, Sxy - Syx],
    [Syz - Szy, Sxx - Syy - Szz + c, Sxy + Syx, Szx + Sxz],
    [Szx - Sxz, Sxy + Syx, -Sxx + Syy - Szz + c, Syz + Szy],
    [Sxy - Syx, Szx + Sxz, Syz + Szy, -Sxx - Syy + Szz + c],
  ];
  let v = [1, 0, 0, 0];
  for (let it = 0; it < 60; it++) {
    const w = N.map(r => r[0] * v[0] + r[1] * v[1] + r[2] * v[2] + r[3] * v[3]);
    const n = Math.hypot(...w) || 1; v = w.map(x => x / n);
  }
  return new THREE.Quaternion(v[1], v[2], v[3], v[0]).normalize();
}

// marco de la cabeza en reposo a partir de los puntos de la calibracion: columnas X (izq.), Y (arriba), Z (delante)
function restBasis(N) {
  const X = V(N, 263).sub(V(N, 33)).normalize();
  const Y = V(N, 10).sub(V(N, CHIN));                               // de la barbilla a la frente = arriba
  Y.addScaledVector(X, -Y.dot(X)).normalize();
  const Z = new THREE.Vector3().crossVectors(X, Y);                  // (imagen: x derecha, y abajo, z al fondo) -> hacia la camara
  return { X, Y, Z };
}

// cur, neu: salidas de geoPoints (ahora y en reposo). Devuelve {canal: valor} o null.
export function measureGeo(cur, neu) {
  if (!cur || !neu) return null;
  let rotOk = true;
  if (cur.length !== neu.length) {      // calibracion de antes (sin los puntos de los parches): todo menos los giros
    if (neu.length !== V1_LEN || cur.length < V1_LEN) return null;
    cur = cur.slice(0, V1_LEN); rotOk = false;
  }
  const A = STABLE.map(p => V(cur, p)), B = STABLE.map(p => V(neu, p));
  const ca = A.reduce((s, v) => s.add(v), new THREE.Vector3()).divideScalar(A.length);
  const cb = B.reduce((s, v) => s.add(v), new THREE.Vector3()).divideScalar(B.length);
  let sa = 0, sb = 0;
  A.forEach(v => { v.sub(ca); sa += v.lengthSq(); }); B.forEach(v => { v.sub(cb); sb += v.lengthSq(); });
  if (sa < 1e-9 || sb < 1e-9) return null;
  const s = Math.sqrt(sb / sa), q = hornQuat(A, B);
  const align = p => V(cur, p).sub(ca).applyQuaternion(q).multiplyScalar(s).add(cb);     // al marco del reposo
  const { X, Y, Z } = restBasis(neu);
  const mm = EYE_SPAN_MM / Math.max(1e-6, V(neu, 263).distanceTo(V(neu, 33)));
  const toHead = d => [d.dot(X) * mm, d.dot(Y) * mm, d.dot(Z) * mm];
  const mean = (pts, f) => pts.reduce((acc, p) => acc.add(f(p)), new THREE.Vector3()).divideScalar(pts.length);
  const o = {};
  // mandibula: la barbilla gira alrededor de una bisagra ~70 mm por encima y ~85 mm por detras de ella
  const chinN = toHead(V(neu, CHIN)), chinC = toHead(align(CHIN));
  const piv = [chinN[0], chinN[1] + 70, chinN[2] - 85];
  const ang = (p) => Math.atan2(-(p[1] - piv[1]), p[2] - piv[2]);           // giro hacia abajo y delante
  const open = THREE.MathUtils.radToDeg(ang(chinC) - ang(chinN));
  const side = THREE.MathUtils.radToDeg(Math.atan2(chinC[0] - chinN[0], 100));
  o['g.jaw.o'] = +Math.max(0, open).toFixed(2); o['g.jaw.s'] = +side.toFixed(2);
  const jawRot = new THREE.Quaternion().setFromEuler(new THREE.Euler(THREE.MathUtils.degToRad(Math.max(0, open)), THREE.MathUtils.degToRad(side), 0, 'YXZ'));
  {   // adelanto de la mandibula: donde esta la barbilla menos donde la dejaria solo el giro
    const pv = new THREE.Vector3(...piv), rot = new THREE.Vector3(...chinN).sub(pv).applyQuaternion(jawRot).add(pv);
    o['g.jaw.f'] = +(chinC[2] - rot.z).toFixed(2);
  }
  const pivV = new THREE.Vector3(...piv), ID = new THREE.Quaternion();
  for (const [bone, pts] of GEO_BONES) {
    const n = mean(pts, p => V(neu, p)), c = mean(pts, align);
    const d = toHead(c.sub(n));
    const w = GEO_JAW_W[bone];
    if (w) { o[`g.${bone}.tx`] = +d[0].toFixed(2); o[`g.${bone}.ty`] = +d[1].toFixed(2); o[`g.${bone}.tz`] = +d[2].toFixed(2); }
    if (w) {   // lo que ya hace la mandibula no se cuenta dos veces
      const n0 = new THREE.Vector3(...toHead(mean(pts, p => V(neu, p))));
      const moved = n0.clone().sub(pivV).applyQuaternion(new THREE.Quaternion().copy(ID).slerp(jawRot, w)).add(pivV).sub(n0);
      d[0] -= moved.x; d[1] -= moved.y; d[2] -= moved.z + o['g.jaw.f'] * w;   // y el adelanto
    }
    o[`g.${bone}.x`] = +d[0].toFixed(2); o[`g.${bone}.y`] = +d[1].toFixed(2); o[`g.${bone}.z`] = +d[2].toFixed(2);
  }
  // giro de cada parche: Horn entre el parche en reposo y ahora (los dos centrados, en mm del marco de la cabeza); a
  // los que arrastra la mandibula se les quita su parte del giro de ella (en el rig giran con ella)
  if (rotOk) for (const [bone, pts] of GEO_ROT) {
    const R = pts.map(p => new THREE.Vector3(...toHead(V(neu, p)))), C = pts.map(p => new THREE.Vector3(...toHead(align(p))));
    const cr = R.reduce((a, v) => a.add(v), new THREE.Vector3()).divideScalar(R.length);
    const cc = C.reduce((a, v) => a.add(v), new THREE.Vector3()).divideScalar(C.length);
    R.forEach(v => v.sub(cr)); C.forEach(v => v.sub(cc));
    const qr = hornQuat(R, C), w = GEO_JAW_ROT[bone];
    if (w) qr.multiply(new THREE.Quaternion().copy(ID).slerp(jawRot, w).invert());
    if (qr.w < 0) qr.set(-qr.x, -qr.y, -qr.z, -qr.w);
    const ang = 2 * Math.acos(Math.min(1, qr.w)), sn = Math.sqrt(Math.max(0, 1 - qr.w * qr.w)), k = sn > 1e-6 ? THREE.MathUtils.radToDeg(ang) / sn : 0;
    o[`g.${bone}.rx`] = +(qr.x * k).toFixed(2); o[`g.${bone}.ry`] = +(qr.y * k).toFixed(2); o[`g.${bone}.rz`] = +(qr.z * k).toFixed(2);
  }
  // ojos: iris respecto al centro de los rabillos (y de los parpados en vertical), comparado con el reposo
  for (const [S, e] of Object.entries(EYES)) {
    const ctr = (P) => {
      const a = toHead(P(e.a)), b = toHead(P(e.b)), i = toHead(P(e.iris));
      return [i[0] - (a[0] + b[0]) / 2, i[1] - (a[1] + b[1]) / 2];
    };
    const cn = ctr(p => V(neu, p)), cc = ctr(align);
    const lim = x => Math.max(-0.95, Math.min(0.95, x));
    o[`g.eye${S}.y`] = +THREE.MathUtils.radToDeg(Math.asin(lim((cc[0] - cn[0]) / 12))).toFixed(2);
    o[`g.eye${S}.p`] = +THREE.MathUtils.radToDeg(Math.asin(lim((cc[1] - cn[1]) / 12))).toFixed(2);
    // parpados: altura del borde respecto a los rabillos, comparada con el reposo
    const lidY = (P, i) => { const a = toHead(P(e.a)), b = toHead(P(e.b)); return toHead(P(i))[1] - (a[1] + b[1]) / 2; };
    const du = lidY(align, e.up) - lidY(p => V(neu, p), e.up), dl = lidY(align, e.lo) - lidY(p => V(neu, p), e.lo);
    o[`g.lidUp${S}.r`] = +THREE.MathUtils.radToDeg(Math.asin(lim(-du / 12))).toFixed(2);
    o[`g.lidLo${S}.r`] = +THREE.MathUtils.radToDeg(-Math.asin(lim(dl / 12))).toFixed(2);
  }
  return o;
}

// ---- varias camaras ----
// Cuanto ve bien una camara cada lado de la cara, sin saber donde esta: el ancho en la imagen de cada ojo (rabillo a
// rabillo). La camara que esta a tu izquierda ve tu ojo izquierdo ancho y el derecho escorzado. Peso = (ancho de ese
// lado / ancho de cara de frente)^2 x tamano de la cara en pixeles (mas pixeles, mas precision).
export function sideWeights(gp) {
  if (!gp) return null;
  const w2 = (a, b) => { const i = SLOT.get(a) * 3, j = SLOT.get(b) * 3; return Math.hypot(gp[i] - gp[j], gp[i + 1] - gp[j + 1]); };
  const L = w2(362, 263), R = w2(33, 133), span = w2(33, 263) || 1;
  const fL = (2 * L) / (L + R || 1), fR = (2 * R) / (L + R || 1), px = span / 100;
  return { L: fL * fL * px, R: fR * fR * px, C: Math.min(fL, fR) ** 2 * px };
}
// lado de cada canal: 'L' / 'R' (del cantante) o 'C' (centro)
const sideOf = k => {
  const b = k.split('.')[1] || k;
  if (/(L|Left)$/.test(b)) return 'L';
  if (/(R|Right)$/.test(b)) return 'R';
  return 'C';
};
const SIDE = new Map();
export const keySide = k => { let s = SIDE.get(k); if (!s) SIDE.set(k, s = sideOf(k)); return s; };
// list: [{v: {canal: valor}, w: sideWeights}] -> media ponderada por canal (cada canal con el peso de su lado)
export function fuseFace(list) {
  const ok = list.filter(x => x && x.v && x.w);
  if (!ok.length) return null;
  if (ok.length === 1) return ok[0].v;
  const o = {}, keys = new Set(ok.flatMap(x => Object.keys(x.v)));
  for (const k of keys) {
    const sd = keySide(k);
    let sw = 0, sv = 0;
    for (const x of ok) { const val = x.v[k]; if (typeof val !== 'number') continue; const w = x.w[sd] + 1e-6; sw += w; sv += val * w; }
    if (sw > 0) o[k] = +(sv / sw).toFixed(3);
  }
  return o;
}
