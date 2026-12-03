// Seguimiento de la cabeza de UNA camara que no se pierde cuando la cara deja de verse (mirar abajo, de perfil, de
// espaldas a esa camara).
//  * Con la cara a la vista: giro de la cabeza de la matriz de la cara de MediaPipe (cara canonica -> camara).
//  * Sin cara: la cabeza sale de los puntos del modelo de cuerpo (orejas, ojos, nariz, boca), que MediaPipe sigue
//    viendo de perfil o mirando abajo. Ese giro se ANCLA al ultimo momento en que se vio la cara: q = (giro de la
//    cabeza del cuerpo desde el ancla) * q_cara_en_el_ancla. Al volver la cara no hay salto.
//  * Los ejes del modelo de cuerpo y los de la matriz de la cara no son iguales (y hacia abajo / arriba, z hacia la
//    camara / al fondo). En vez de suponerlos, se eligen solos: mientras se ven las dos cosas se compara cuanto ha
//    girado la cabeza segun cada una y gana la conversion de ejes que mas coincide.
// Todo en cuaterniones [x, y, z, w] en el marco de la camara.
import * as THREE from 'three';

// conversiones de ejes candidatas (conjugar por una diagonal de +-1; S y -S dan lo mismo)
export const AXES = [[1, 1, 1], [1, 1, -1], [1, -1, 1], [-1, 1, 1]];
const _m = new THREE.Matrix4(), _q = new THREE.Quaternion();

// matriz 4x4 por columnas -> cuaternion (sin escala) y lo de frente que esta la cara a la camara (0..1)
export function faceMatQuat(m) {
  const col = c => { const x = m[c * 4], y = m[c * 4 + 1], z = m[c * 4 + 2], s = Math.hypot(x, y, z) || 1; return [x / s, y / s, z / s]; };
  const [a, d, g] = col(0), [b, e, h] = col(1), [c, f, k] = col(2);
  _m.set(a, b, c, 0, d, e, f, 0, g, h, k, 0, 0, 0, 0, 1);
  _q.setFromRotationMatrix(_m);
  return { q: [_q.x, _q.y, _q.z, _q.w], front: Math.abs(k) };
}

// puntos del cuerpo (world landmarks, metros) -> cuaternion de una base de la cabeza (en los ejes del cuerpo) o null
// 0 nariz, 2/5 ojos, 7/8 orejas, 9/10 boca
export function poseHeadQuat(w) {
  if (!w || w.length < 11) return null;
  const P = i => new THREE.Vector3(w[i].x, w[i].y, w[i].z);
  const vis = i => w[i].visibility ?? 1;
  if (Math.min(vis(0), Math.max(vis(7), vis(8))) < 0.2) return null;
  const X = P(7).sub(P(8));                                  // de oreja a oreja
  if (X.lengthSq() < 1e-6) return null;
  X.normalize();
  const eyes = P(2).add(P(5)).multiplyScalar(0.5), mouth = P(9).add(P(10)).multiplyScalar(0.5);
  const U = eyes.sub(mouth);                                 // de la boca a los ojos
  U.addScaledVector(X, -U.dot(X));
  if (U.lengthSq() < 1e-8) return null;
  U.normalize();
  const Z = new THREE.Vector3().crossVectors(X, U);
  _m.makeBasis(X, U, Z);
  _q.setFromRotationMatrix(_m);
  return [_q.x, _q.y, _q.z, _q.w];
}

const Q = a => new THREE.Quaternion(a[0], a[1], a[2], a[3]);
const conj = (q, s) => {   // S q S para una diagonal S de +-1: el eje cambia como un vector axial
  const det = s[0] * s[1] * s[2];
  return new THREE.Quaternion(q.x * s[0] * det, q.y * s[1] * det, q.z * s[2] * det, q.w);
};
const ang = (a, b) => 2 * Math.acos(Math.min(1, Math.abs(a.dot(b))));

export class HeadTracker {
  constructor() { this.reset(); }
  reset() {
    this.aF = null; this.aP = null;          // ancla: cara y cuerpo vistos a la vez (lo mas reciente)
    this.rF = null; this.rP = null;          // referencia para elegir los ejes (se renueva cada ~5 grados)
    this.last = null; this.lostAt = -1;
    this.score = AXES.map(() => 0);
    this.axes = 3;                           // por defecto: y y z al reves (cuerpo: y abajo; cara: y arriba)
  }
  // faceQ: cuaternion de la cara o null; front: 0..1; poseQ: base de la cabeza del cuerpo o null; ts en ms
  // -> {q, w, src} (w = confianza para mezclar camaras) o null
  update(ts, faceQ, front, poseQ) {
    if (faceQ) {
      const f = Q(faceQ);
      if (this.last && f.dot(this.last) < 0) f.set(-f.x, -f.y, -f.z, -f.w);
      if (poseQ) {
        const p = Q(poseQ);
        this.aF = f.clone(); this.aP = p.clone();
        if (!this.rF) { this.rF = f.clone(); this.rP = p.clone(); }
        const df = f.clone().multiply(this.rF.clone().invert()), dp = p.clone().multiply(this.rP.clone().invert());
        if (2 * Math.acos(Math.min(1, Math.abs(df.w))) > 0.09) {   // la cabeza giro ~5 grados: se compara
          AXES.forEach((s, i) => { this.score[i] = this.score[i] * 0.97 + ang(df, conj(dp, s)); });
          let best = 0; this.score.forEach((v, i) => { if (v < this.score[best]) best = i; });
          if (this.score[best] < this.score[this.axes] * 0.8) this.axes = best;
          this.rF = f.clone(); this.rP = p.clone();
        }
      }
      this.last = f; this.lostAt = -1;
      return { q: [f.x, f.y, f.z, f.w], w: 0.15 + front * front, src: 'face' };
    }
    // sin cara: del cuerpo, desde el ancla
    if (poseQ && this.aF && this.aP) {
      const q = conj(Q(poseQ).multiply(this.aP.clone().invert()), AXES[this.axes]).multiply(this.aF);
      if (this.last && q.dot(this.last) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
      this.last = q;
      if (this.lostAt < 0) this.lostAt = ts;
      return { q: [q.x, q.y, q.z, q.w], w: 0.08, src: 'pose' };
    }
    // nada: se mantiene un momento lo ultimo
    if (this.last) {
      if (this.lostAt < 0) this.lostAt = ts;
      if (ts - this.lostAt < 1500) return { q: [this.last.x, this.last.y, this.last.z, this.last.w], w: 0.01, src: 'hold' };
    }
    return null;
  }
}

// mezcla de giros de varias camaras: [{d: [x,y,z,w], w}] -> cuaternion (media ponderada con signo alineado)
export function fuseQuats(list) {
  const ok = list.filter(x => x && x.d && x.w > 0);
  if (!ok.length) return null;
  const r = Q(ok[0].d); let sw = 0; const acc = [0, 0, 0, 0];
  for (const x of ok) {
    const q = Q(x.d); if (q.dot(r) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
    acc[0] += q.x * x.w; acc[1] += q.y * x.w; acc[2] += q.z * x.w; acc[3] += q.w * x.w; sw += x.w;
  }
  const n = Math.hypot(...acc) || 1;
  return acc.map(v => v / n);
}
