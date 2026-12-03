// Limpieza de una toma ya grabada. En vivo solo se puede filtrar hacia atras (One Euro: algo de temblor o algo de
// retraso); con la toma entera se filtra hacia los dos lados y el resultado no se retrasa nada:
//  1) picos: un valor que se sale de sus dos vecinos (un fotograma mal detectado) se cambia por la mediana de 5
//  2) suavizado gaussiano centrado (en ms, no en fotogramas: vale con muestras irregulares), con una anchura por
//     canal: parpados y mandibula casi nada (un parpadeo dura ~100 ms), cejas y cabeza mas
//  3) huecos (valores nulos) se respetan: ni se rellenan ni se usan
// Cuerpo: puntos x,y,z con un filtro adaptativo (ver cleanBody), visibilidad 80 ms, dedos 40 ms; la presencia de las
// manos y el micro no se tocan.
// strength (0..2) escala todas las anchuras; 0 = la toma tal cual.
import { FACE_KEYS, HAND_OFF, LM_COUNT, MIC_OFF, ROOT_OFF } from './channels.js';

const FACE_SIGMA = name => (name === 'yaw' || name === 'pitch' || name === 'roll' ? 45
  : /^g\.lid/.test(name) ? 10 : /^g\.eye/.test(name) ? 20 : /^g\.jaw/.test(name) ? 14 : /^g\.(brow|cheek)/.test(name) ? 30 : /^g\./.test(name) ? 16
  : /^eyeBlink/.test(name) ? 10 : /^jaw/.test(name) ? 14 : /^eyeLook/.test(name) ? 22
  : /^(brow|cheek|nose)/.test(name) ? 40 : 18);
export const FACE_SIGMAS = FACE_KEYS.map(FACE_SIGMA);

export function bodySigmas(len) {
  const s = new Array(len).fill(0);
  for (let i = 0; i < LM_COUNT; i++) { s[i * 4] = s[i * 4 + 1] = s[i * 4 + 2] = 35; s[i * 4 + 3] = 80; }
  for (const o of [HAND_OFF.L, HAND_OFF.R]) for (let i = 1; i <= 63 && o + i < len; i++) s[o + i] = 40;
  for (let i = MIC_OFF; i < len; i++) s[i] = 0;
  for (let i = ROOT_OFF; i < Math.min(len, ROOT_OFF + 3); i++) s[i] = 60;
  return s;
}

const med5 = a => a.slice().sort((x, y) => x - y)[2];

// frames: [{t, [key]: array}] ordenados por t. Devuelve un array nuevo (no toca el original).
export function cleanFrames(frames, key, sigmas, strength = 1) {
  const n = frames.length;
  if (n < 3 || strength <= 0) return frames;
  const T = frames.map(f => f.t), len = frames[0][key].length;
  const out = frames.map(f => ({ ...f, [key]: f[key].slice() }));
  for (let c = 0; c < len; c++) {
    const sg = (sigmas[c] || 0) * strength; if (!sg) continue;
    const x = frames.map(f => f[key][c]);
    // 1) picos
    const d = x.slice();
    for (let i = 2; i < n - 2; i++) {
      const w = [x[i - 2], x[i - 1], x[i], x[i + 1], x[i + 2]];
      if (w.some(v => typeof v !== 'number')) continue;
      const lo = Math.min(x[i - 1], x[i + 1]), hi = Math.max(x[i - 1], x[i + 1]), span = Math.max(hi - lo, 1e-6);
      if (x[i] < lo - 1.5 * span || x[i] > hi + 1.5 * span) d[i] = med5(w);
    }
    // 2) gaussiana centrada en el tiempo
    const R = sg * 2.5, k2 = 1 / (2 * sg * sg);
    let j0 = 0;
    for (let i = 0; i < n; i++) {
      if (typeof d[i] !== 'number') continue;
      while (T[j0] < T[i] - R) j0++;
      let s = 0, w = 0;
      for (let j = j0; j < n && T[j] <= T[i] + R; j++) {
        if (typeof d[j] !== 'number') continue;
        const dt = T[j] - T[i], g = Math.exp(-dt * dt * k2);
        s += d[j] * g; w += g;
      }
      out[i][key][c] = +(s / w).toFixed(4);
    }
  }
  return out;
}

export const cleanFace = (frames, strength) => cleanFrames(frames, 'v', FACE_SIGMAS, strength);

// ---- cuerpo: filtro adaptativo en los dos sentidos ----
// Una gaussiana fija o deja temblor (estrecha) o se come los golpes rapidos (ancha). El filtro One Euro corta mas
// cuanto mas lento va el punto: quieto = muy suave, rapido (rasgueo, baqueta) = casi tal cual. Pasado hacia delante
// y hacia atras y promediado, no retrasa nada. Por zona: [corte en reposo (Hz), cuanto se abre con la velocidad].
// La profundidad (z) de MediaPipe tiembla mas que x / y: se suaviza mas.
const EURO = i => (i <= 10 ? [1.0, 8]                  // cabeza (nariz, ojos, orejas, boca)
  : i === 11 || i === 12 || i === 23 || i === 24 ? [0.8, 6]     // hombros y caderas (torso)
  : i === 13 || i === 14 ? [1.0, 25]                    // codos
  : i <= 22 ? [1.0, 40]                                 // munecas y manos (rasgueo, baquetas: se abre mucho)
  : i <= 28 ? [0.8, 12]                                 // rodillas y tobillos
  : [0.7, 15]);                                         // talones y puntas de los pies (patadas al bombo)
// (medido con un rasgueo de 4 Hz y 12 cm y temblor de 8 mm: muneca quieta 2,3 -> 1,4 mm de error, rasgueo 13 -> 5 mm;
// con la gaussiana de antes el rasgueo perdia amplitud y el reposo temblaba mas)
const alpha = (cut, dt) => { const r = 2 * Math.PI * cut * dt; return r / (r + 1); };
function euroPass(x, T, idx, minCut, beta) {
  const out = x.slice();
  let px = null, pdx = 0, pt = 0;
  for (const i of idx) {
    const v = x[i]; if (typeof v !== 'number') { px = null; continue; }
    if (px === null) { px = v; pdx = 0; pt = T[i]; out[i] = v; continue; }
    const dt = Math.max(1e-3, Math.abs(T[i] - pt) / 1000); pt = T[i];
    pdx += alpha(1, dt) * ((v - px) / dt - pdx);
    px += alpha(minCut + beta * Math.abs(pdx), dt) * (v - px);
    out[i] = px;
  }
  return out;
}
export function euroZeroPhase(x, T, minCut, beta) {
  const n = x.length, fw = [...Array(n).keys()];
  const a = euroPass(x, T, fw, minCut, beta), b = euroPass(x, T, fw.slice().reverse(), minCut, beta);
  return x.map((v, i) => (typeof v === 'number' ? (a[i] + b[i]) / 2 : v));
}
export function cleanBody(frames, strength = 1) {
  if (!frames.length || strength <= 0) return frames;
  const len = frames[0].p.length, sig = bodySigmas(len);
  // picos y canales que no son puntos del cuerpo (visibilidad, dedos, desplazamiento): como antes
  const out = cleanFrames(frames, 'p', sig.map((s, c) => (c < LM_COUNT * 4 && c % 4 !== 3 ? 0 : s)), strength);
  const T = out.map(f => f.t);
  for (let i = 0; i < LM_COUNT; i++) {
    const [mc, beta] = EURO(i);
    for (let ax = 0; ax < 3; ax++) {
      const c = i * 4 + ax;
      // picos fuera primero (un fotograma mal detectado), luego el filtro
      const raw = frames.map(f => f.p[c]), x = despike(raw);
      const y = euroZeroPhase(x, T, (ax === 2 ? mc * 0.6 : mc) / strength, beta);
      for (let k = 0; k < out.length; k++) if (typeof y[k] === 'number') out[k].p[c] = +y[k].toFixed(4);
    }
  }
  return out;
}
function despike(x) {
  const d = x.slice(), n = x.length;
  for (let i = 2; i < n - 2; i++) {
    const w = [x[i - 2], x[i - 1], x[i], x[i + 1], x[i + 2]];
    if (w.some(v => typeof v !== 'number')) continue;
    const lo = Math.min(x[i - 1], x[i + 1]), hi = Math.max(x[i - 1], x[i + 1]), span = Math.max(hi - lo, 1e-6);
    if (x[i] < lo - 1.5 * span || x[i] > hi + 1.5 * span) d[i] = med5(w);
  }
  return d;
}
