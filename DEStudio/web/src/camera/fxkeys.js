// Claves (nodos) de los efectos de imagen: cada efecto puede animar su intensidad y cualquiera de sus ajustes
// numericos con su propia curva, independiente de las demas (como los canales de un programa de video).
//   e.keys = { <canal>: [{t: ms desde el inicio del efecto, v: valor, ease?: 'smooth' | 'linear' | 'step'}] }
//   canal 'amount' = intensidad; el resto, el nombre del ajuste (contrast, stops...). ease = curva hasta la siguiente.
// Lo usan la vista previa (viewport/fx.js), el editor (ui/camera/FxPanel.jsx) y la exportacion (camera/edfx.js:
// lineas "fk <canal> <ms> <curva> <valor>", que re-wor interpola igual en el juego, ver re-wor/src/de/edfx.cpp).
import { COMMON_PARAMS, EFFECTS, fxDefaults } from './presets.js';

export const FX_EASES = [['smooth', 'Suave'], ['linear', 'Lineal'], ['step', 'Salto']];
export const EASE_CODE = { smooth: 0, linear: 1, step: 2 };

// canales animables: [nombre, etiqueta, min, max, paso]
export function fxChannels(e) {
  if (e.chans) return e.chans;
  const out = [['amount', 'Intensidad', 0, 1, 0.01]];
  for (const [k, p] of Object.entries(EFFECTS[e.type]?.params || {}))
    if (!p.color && !p.options && typeof p.def === 'number') out.push([k, p.label, p.min, p.max, p.step]);
  return out;
}
export const chanSpec = (e, ch) => fxChannels(e).find(c => c[0] === ch);
export const hasKeys = e => Object.values(e.keys || {}).some(k => k?.length);

// valor de una pista de claves en rt (ms desde el inicio del efecto)
export function trackValue(K, rt) {
  if (!K?.length) return undefined;
  if (K.length === 1 || rt <= K[0].t) return K[0].v;
  const L = K[K.length - 1];
  if (rt >= L.t) return L.v;
  let i = 1; while (i < K.length - 1 && K[i].t < rt) i++;
  const a = K[i - 1], b = K[i], f0 = (rt - a.t) / Math.max(1e-6, b.t - a.t), ease = a.ease || 'smooth';
  const f = ease === 'step' ? (f0 >= 1 ? 1 : 0) : ease === 'linear' ? f0 : f0 * f0 * (3 - 2 * f0);
  return a.v + (b.v - a.v) * f;
}

// valor base de un canal (sin claves): la intensidad del efecto o su ajuste
export const baseValue = (e, ch) => (e.base ? e.base(ch) : ch === 'amount' ? e.amount ?? 1 : { ...fxDefaults(e.type), ...(e.params || {}) }[ch]);

// intensidad y ajustes del efecto en t (ms de la cancion)
export function fxAt(e, t) {
  const params = { ...fxDefaults(e.type), ...(e.params || {}) };
  let amount = e.amount ?? 1;
  for (const [ch, K] of Object.entries(e.keys || {})) {
    const v = trackValue(K, t - e.t);
    if (v === undefined) continue;
    if (ch === 'amount') amount = v; else params[ch] = v;
  }
  return { amount, params };
}

// pone (o corrige, si hay una a menos de 1 fotograma) la clave del canal en rt
export function setChanKey(e, ch, rt, v) {
  const spec = chanSpec(e, ch);
  if (spec) v = Math.min(spec[3], Math.max(spec[2], v));
  const K = ((e.keys ||= {})[ch] ||= []);
  const t = Math.max(0, Math.min(e.dur, Math.round(rt)));
  const j = K.findIndex(k => Math.abs(k.t - t) < 17);
  const k = { t, v: +(+v).toFixed(4) };
  if (j >= 0) K[j] = { ...K[j], ...k }; else K.push(k);
  K.sort((a, b) => a.t - b.t);
  return k;
}
export function dropChanKey(e, ch, i) {
  const K = e.keys?.[ch]; if (!K) return;
  K.splice(i, 1);
  if (!K.length) delete e.keys[ch];
  if (e.keys && !Object.keys(e.keys).length) delete e.keys;
}

// fundido cruzado entre dos efectos que se solapan: A baja de su intensidad a 0 y B sube de 0 a la suya en el solape
export function crossfade(a, b) {
  const t0 = Math.max(a.t, b.t), t1 = Math.min(a.t + a.dur, b.t + b.dur);
  if (t1 - t0 < 50) return false;
  const [A, B] = a.t <= b.t ? [a, b] : [b, a];
  const va = trackValue(A.keys?.amount, t0 - A.t) ?? A.amount ?? 1, vb = trackValue(B.keys?.amount, t1 - B.t) ?? B.amount ?? 1;
  setChanKey(A, 'amount', t0 - A.t, va); setChanKey(A, 'amount', t1 - A.t, 0);
  setChanKey(B, 'amount', t0 - B.t, 0); setChanKey(B, 'amount', t1 - B.t, vb);
  return true;
}

// lineas "fk" del .edfx para un efecto (los ajustes que el juego no conoce no se mandan)
export function fkLines(e, n3) {
  const out = [], known = { ...(EFFECTS[e.type]?.params || {}), ...COMMON_PARAMS };
  for (const [ch, K] of Object.entries(e.keys || {})) {
    if (!K?.length || (ch !== 'amount' && !(ch in known))) continue;
    for (const k of K) out.push(`fk ${ch} ${Math.round(k.t)} ${EASE_CODE[k.ease || 'smooth']} ${n3(k.v)}`);
  }
  return out;
}
